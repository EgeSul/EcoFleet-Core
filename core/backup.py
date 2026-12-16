"""Yedekleme: şifreli tam veritabanı yedeği, dış kopya, saklama politikası, geri yükleme provası.

Tüm yedek dosyaları AES-GCM ile şifrelenir (core/crypto.py). Her yedeğin yanında düz metin bir
manifest bulunur: sha256, satır sayıları ve dış kopya durumu. Manifest sır içermez.
"""
from core.clock import utcnow
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from core import config as app_config
from core.crypto import decrypt_bytes, encrypt_bytes, sha256_hex

FULL_PREFIX = "ecofleet-full-"
SQLITE_SUFFIX = ".db.enc"
POSTGRES_SUFFIX = ".dump.enc"
MANIFEST_SUFFIX = ".manifest.json"
STATUS_FILE = "last_backup.json"
STAMP_FORMAT = "%Y%m%d-%H%M%S-%f"

DAILY_KEEP = 7
WEEKLY_KEEP = 4
MONTHLY_KEEP = 6


# ---------------------------------------------------------------- dosya yardımcıları
def _atomic_write(path: Path, data: bytes) -> None:
    """Yarım yazılmış dosya bırakmamak için geçici dosyaya yazıp yerine taşır."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def write_encrypted_json(path: Path, payload: Any) -> None:
    raw = json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    _atomic_write(Path(path), encrypt_bytes(raw))


def read_encrypted_json(path: Path) -> Any:
    return json.loads(decrypt_bytes(Path(path).read_bytes()).decode("utf-8"))


# ---------------------------------------------------------------- dökümler
def _count_sqlite_tables(path: str) -> Dict[str, int]:
    connection = sqlite3.connect(path)
    try:
        names = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in names}
    finally:
        connection.close()


def _dump_sqlite(database_path: str) -> Tuple[bytes, Dict[str, int]]:
    """Tutarlı SQLite kopyası: yedek API'si, canlı yazmalarla çakışmadan. Düz metin kopya yalnızca geçici dizinde yaşar."""
    workdir = tempfile.mkdtemp(prefix="ecofleet-backup-")
    target = os.path.join(workdir, "snapshot.db")
    try:
        source = sqlite3.connect(database_path)
        destination = sqlite3.connect(target)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
        counts = _count_sqlite_tables(target)
        with open(target, "rb") as handle:
            return handle.read(), counts
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _dump_postgres(url) -> bytes:
    """pg_dump ile özel biçimde döküm. Parola komut satırında değil, ortam değişkeninde taşınır."""
    env = dict(os.environ)
    if url.password:
        env["PGPASSWORD"] = url.password
    command = ["pg_dump", "--format=custom", "--no-owner", "--no-privileges",
               "-h", url.host or "localhost", "-p", str(url.port or 5432)]
    if url.username:
        command += ["-U", url.username]
    command.append(url.database or "")
    result = subprocess.run(command, env=env, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError("pg_dump başarısız: " + result.stderr.decode("utf-8", "replace")[:300])
    return result.stdout


def count_rows(database_url: str) -> Dict[str, int]:
    """PostgreSQL için satır sayıları (döküm sonrası yaklaşık; SQLite'ta döküm anındaki kopyadan alınır)."""
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            return {
                name: int(connection.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar() or 0)
                for name in inspect(engine).get_table_names()
            }
    finally:
        engine.dispose()


# ---------------------------------------------------------------- yazma ve dış kopya
def _write_status(directory: Path, manifest: Dict[str, Any]) -> None:
    status = {
        "created_at": manifest["created_at"],
        "file": manifest["file"],
        "sha256": manifest["sha256"],
        "offsite": manifest["offsite"],
    }
    _atomic_write(directory / STATUS_FILE, json.dumps(status, ensure_ascii=False, indent=2).encode("utf-8"))


def write_backup(database_url: str, backup_dir: str, offsite_dir: str = "", now: Optional[datetime] = None) -> Dict[str, Any]:
    """Şifreli tam yedek yazar, dış kopyaya kopyalar ve doğrular, saklama politikasını uygular."""
    now = now or utcnow()
    url = make_url(database_url)
    stamp = now.strftime(STAMP_FORMAT)

    if url.get_backend_name() == "sqlite":
        raw, counts = _dump_sqlite(str(url.database))
        suffix = SQLITE_SUFFIX
    else:
        raw = _dump_postgres(url)
        counts = count_rows(database_url)
        suffix = POSTGRES_SUFFIX

    encrypted = encrypt_bytes(raw)
    digest = sha256_hex(encrypted)
    name = f"{FULL_PREFIX}{stamp}{suffix}"
    manifest_name = f"{FULL_PREFIX}{stamp}{MANIFEST_SUFFIX}"

    directory = Path(backup_dir)
    directory.mkdir(parents=True, exist_ok=True)
    _atomic_write(directory / name, encrypted)

    offsite_status: Dict[str, Any] = {"status": "disabled"}
    if offsite_dir:
        try:
            target = Path(offsite_dir)
            target.mkdir(parents=True, exist_ok=True)
            _atomic_write(target / name, encrypted)
            if sha256_hex((target / name).read_bytes()) != digest:
                raise OSError("dış kopya doğrulanamadı")
            offsite_status = {"status": "ok", "sha256": digest}
        except OSError as exc:
            offsite_status = {"status": "failed", "error": exc.__class__.__name__}

    manifest = {
        "file": name,
        "created_at": now.isoformat(),
        "engine": url.get_backend_name(),
        "sha256": digest,
        "size": len(encrypted),
        "counts": counts,
        "offsite": offsite_status,
    }
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    _atomic_write(directory / manifest_name, manifest_bytes)
    if offsite_dir and offsite_status["status"] == "ok":
        _atomic_write(Path(offsite_dir) / manifest_name, manifest_bytes)

    _write_status(directory, manifest)
    apply_retention(directory, now)
    if offsite_dir and offsite_status["status"] == "ok":
        apply_retention(Path(offsite_dir), now)
    return manifest


# ---------------------------------------------------------------- saklama politikası
def _shift_month(year: int, month: int, delta: int) -> Tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, total % 12 + 1


def select_keep(times: List[datetime], now: datetime) -> Set[datetime]:
    """Günlük 7, haftalık 4, aylık 6: her dönem için en yeni yedek korunur. En yeni yedek her zaman korunur."""
    if not times:
        return set()
    ordered = sorted(times, reverse=True)
    keep = {ordered[0]}
    for days_back in range(DAILY_KEEP):
        day = (now - timedelta(days=days_back)).date()
        same = [t for t in ordered if t.date() == day]
        if same:
            keep.add(same[0])
    for weeks_back in range(WEEKLY_KEEP):
        key = (now - timedelta(weeks=weeks_back)).isocalendar()[:2]
        same = [t for t in ordered if t.isocalendar()[:2] == key]
        if same:
            keep.add(same[0])
    for months_back in range(MONTHLY_KEEP):
        year, month = _shift_month(now.year, now.month, -months_back)
        same = [t for t in ordered if (t.year, t.month) == (year, month)]
        if same:
            keep.add(same[0])
    return keep


def apply_retention(directory: Path, now: datetime) -> List[str]:
    entries = []
    for manifest_path in Path(directory).glob(f"{FULL_PREFIX}*{MANIFEST_SUFFIX}"):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries.append((datetime.fromisoformat(data["created_at"]), data["file"], manifest_path))
        except (OSError, ValueError, KeyError):
            continue
    keep = select_keep([created for created, _f, _p in entries], now)
    deleted = []
    for created, file_name, manifest_path in entries:
        if created in keep:
            continue
        for path in (Path(directory) / file_name, manifest_path):
            try:
                path.unlink()
            except FileNotFoundError:
                pass
        deleted.append(file_name)
    return deleted


# ---------------------------------------------------------------- durum (sağlık ucu için)
def backup_status(backup_dir: str, offsite_dir: str, now: datetime) -> Dict[str, Any]:
    path = Path(backup_dir) / STATUS_FILE
    if not path.exists():
        return {"status": "critical", "reasons": ["Henüz yedek alınmadı."]}
    data = json.loads(path.read_text(encoding="utf-8"))
    created = datetime.fromisoformat(data["created_at"])
    age_hours = (now - created).total_seconds() / 3600
    reasons = []
    if age_hours > app_config.BACKUP_MAX_AGE_HOURS:
        reasons.append("Son yedek beklenenden eski.")
    if offsite_dir and data.get("offsite", {}).get("status") != "ok":
        reasons.append("Dış kopya başarısız veya yok.")
    return {
        "status": "ok" if not reasons else "warning",
        "last_backup_at": created.isoformat(),
        "age_hours": round(age_hours, 1),
        "reasons": reasons,
    }


# ---------------------------------------------------------------- geri yükleme provası
def run_restore_drill(backup_dir: str, drill_url: str = "") -> Dict[str, Any]:
    """En son yedeği geçici bir yere açar ve doğrular. Üretim veritabanına dokunmaz."""
    directory = Path(backup_dir)
    manifests = sorted(directory.glob(f"{FULL_PREFIX}*{MANIFEST_SUFFIX}"))
    if not manifests:
        return {"ok": False, "reason": "Yedek bulunamadı."}
    manifest = json.loads(manifests[-1].read_text(encoding="utf-8"))
    report: Dict[str, Any] = {"file": manifest["file"], "ok": False}

    encrypted_path = directory / manifest["file"]
    encrypted = encrypted_path.read_bytes()
    if sha256_hex(encrypted) != manifest["sha256"]:
        report["reason"] = "Manifest özeti ile dosya uyuşmuyor."
        return report
    try:
        raw = decrypt_bytes(encrypted)
    except ValueError as exc:
        report["reason"] = str(exc)
        return report

    if manifest["engine"] == "sqlite":
        workdir = tempfile.mkdtemp(prefix="ecofleet-drill-")
        try:
            restored = os.path.join(workdir, "drill.db")
            with open(restored, "wb") as handle:
                handle.write(raw)
            connection = sqlite3.connect(restored)
            try:
                integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                connection.close()
            if integrity != "ok":
                report["reason"] = f"Bütünlük denetimi başarısız: {integrity}"
                return report
            counts = _count_sqlite_tables(restored)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        if counts != manifest["counts"]:
            report["reason"] = "Satır sayıları manifest ile uyuşmuyor."
            return report
        report.update({"ok": True, "tables": len(counts), "rows": sum(counts.values())})
        return report

    if not drill_url:
        report["reason"] = "PostgreSQL provası için ECOFLEET_DRILL_DATABASE_URL (boş bir veritabanı) gerekir."
        return report
    workdir = tempfile.mkdtemp(prefix="ecofleet-drill-")
    try:
        dump_path = os.path.join(workdir, "dump.bin")
        with open(dump_path, "wb") as handle:
            handle.write(raw)
        url = make_url(drill_url)
        env = dict(os.environ)
        if url.password:
            env["PGPASSWORD"] = url.password
        command = ["pg_restore", "--no-owner", "--no-privileges", "-h", url.host or "localhost",
                   "-p", str(url.port or 5432)]
        if url.username:
            command += ["-U", url.username]
        command += ["-d", url.database or "", dump_path]
        result = subprocess.run(command, env=env, capture_output=True)
        if result.returncode != 0:
            report["reason"] = "pg_restore başarısız: " + result.stderr.decode("utf-8", "replace")[:300]
            return report
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    report.update({"ok": True, "engine": "postgres"})
    return report
