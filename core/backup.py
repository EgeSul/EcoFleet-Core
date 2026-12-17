"""Yedekleme: şifreli PostgreSQL yedeği, dış kopya, saklama politikası ve geri yükleme provası.

Tutarlılık: döküm ve satır sayıları aynı PostgreSQL anlık görüntüsünden alınır (pg_export_snapshot).
Böylece manifestteki sayılar yedekteki verinin tam karşılığıdır.

Tüm yedek dosyaları AES-GCM ile şifrelenir (core/crypto.py). Her yedeğin yanındaki manifest sır içermez.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from core import config as app_config
from core.clock import utcnow
from core.crypto import decrypt_bytes, encrypt_bytes, require_backup_key, sha256_hex

FULL_PREFIX = "ecofleet-full-"
DUMP_SUFFIX = ".dump.enc"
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


# ---------------------------------------------------------------- PostgreSQL araçları
def _connection_args(url) -> Tuple[List[str], Dict[str, str]]:
    """Parolayı komut satırında değil ortam değişkeninde taşır (süreç listesinde görünmez)."""
    args = ["-h", url.host or "localhost", "-p", str(url.port or 5432)]
    if url.username:
        args += ["-U", url.username]
    env = dict(os.environ)
    if url.password:
        env["PGPASSWORD"] = url.password
    return args, env


def major_version_from_text(text: str) -> int:
    """'pg_dump (PostgreSQL) 17.12 (...)' ya da 'server_version_num' çıktısından majör sürümü çıkarır."""
    match = re.search(r"(\d+)(?:\.\d+)?", text)
    if not match:
        raise RuntimeError("PostgreSQL sürümü okunamadı.")
    value = int(match.group(1))
    return value // 10000 if value > 1000 else value  # 170002 (server_version_num) -> 17


def _client_major(name: str) -> int:
    try:
        result = subprocess.run([name, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise RuntimeError(f"{name} bulunamadı: PostgreSQL istemci araçlarını kurun (Docker imajında postgresql-client vardır).") from exc
    return major_version_from_text(result.stdout)


def _assert_same_major(client_name: str, server_version_num: int) -> None:
    """Farklı majör sürümde dökümün geri yüklenmesi bozulur (ör. 17 istemcinin ayarları 16 sunucuda tanınmaz)."""
    client = _client_major(client_name)
    server = server_version_num // 10000
    if client != server:
        raise RuntimeError(f"{client_name} sürümü ({client}) sunucu sürümüyle ({server}) eşleşmiyor; yedek/prova yapılmadı.")


def _run_pg_tool(command, env, name):
    """pg_dump / pg_restore çalıştırır. Araç yoksa ya da hata verirse anlaşılır bir RuntimeError fırlatır."""
    try:
        result = subprocess.run(command, env=env, capture_output=True)
    except FileNotFoundError as exc:
        raise RuntimeError(f"{name} bulunamadı: PostgreSQL istemci araçlarını kurun (Docker imajında postgresql-client vardır).") from exc
    if result.returncode != 0:
        raise RuntimeError(f"{name} başarısız: " + result.stderr.decode("utf-8", "replace")[:300])
    return result


def _dump_with_counts(database_url: str) -> Tuple[bytes, Dict[str, int]]:
    """Tek bir anlık görüntüden hem döküm hem satır sayıları alınır."""
    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Yedekleme yalnızca PostgreSQL için desteklenir.")
    engine = create_engine(database_url)
    try:
        with engine.connect() as connection:
            connection.execution_options(isolation_level="REPEATABLE READ")
            with connection.begin():
                _assert_same_major("pg_dump", int(connection.execute(text("SHOW server_version_num")).scalar() or 0))
                snapshot = connection.execute(text("SELECT pg_export_snapshot()")).scalar()
                counts: Dict[str, int] = {}
                for table in inspect(connection).get_table_names():
                    counts[table] = int(connection.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar() or 0)
                args, env = _connection_args(url)
                command = ["pg_dump", "--format=custom", "--no-owner", "--no-privileges",
                           f"--snapshot={snapshot}", *args, url.database or ""]
                result = _run_pg_tool(command, env, "pg_dump")
                return result.stdout, counts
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
    require_backup_key()  # anahtar yoksa döküm bile alınmaz
    now = now or utcnow()
    stamp = now.strftime(STAMP_FORMAT)

    raw, counts = _dump_with_counts(database_url)
    encrypted = encrypt_bytes(raw)
    digest = sha256_hex(encrypted)
    name = f"{FULL_PREFIX}{stamp}{DUMP_SUFFIX}"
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
        "engine": "postgres",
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
def _public_table_count(connection) -> int:
    return int(connection.execute(text("SELECT COUNT(*) FROM pg_tables WHERE schemaname = 'public'")).scalar() or 0)


def run_restore_drill(backup_dir: str, drill_url: str = "") -> Dict[str, Any]:
    """En son yedeği BOŞ bir prova veritabanına geri yükler ve satır sayılarını manifestle karşılaştırır.

    Üretim veritabanına hiçbir zaman dokunmaz. Prova veritabanı boş değilse işlem reddedilir; böylece
    yanlış bir URL'nin üretim veritabanını ezmesi engellenir.
    """
    directory = Path(backup_dir)
    manifests = sorted(directory.glob(f"{FULL_PREFIX}*{MANIFEST_SUFFIX}"))
    if not manifests:
        return {"ok": False, "reason": "Yedek bulunamadı."}
    manifest = json.loads(manifests[-1].read_text(encoding="utf-8"))
    report: Dict[str, Any] = {"file": manifest["file"], "ok": False}

    if manifest.get("engine") != "postgres":
        report["reason"] = "Bu yedek eski (SQLite) dönemine ait; scripts/migrate_sqlite_to_postgres.py ile taşınmalı."
        return report

    encrypted = (directory / manifest["file"]).read_bytes()
    if sha256_hex(encrypted) != manifest["sha256"]:
        report["reason"] = "Manifest özeti ile dosya uyuşmuyor."
        return report
    try:
        raw = decrypt_bytes(encrypted)
    except ValueError as exc:
        report["reason"] = str(exc)
        return report

    if not drill_url:
        report["reason"] = "Prova için ECOFLEET_DRILL_DATABASE_URL (boş bir PostgreSQL veritabanı) gerekir."
        return report
    drill = make_url(drill_url)
    if drill.get_backend_name() != "postgresql":
        report["reason"] = "Prova veritabanı PostgreSQL olmalı."
        return report

    engine = create_engine(drill_url)
    try:
        with engine.connect() as connection:
            _assert_same_major("pg_restore", int(connection.execute(text("SHOW server_version_num")).scalar() or 0))
            if _public_table_count(connection):
                report["reason"] = "Prova veritabanı boş değil; üretim verisinin üzerine yazmamak için reddedildi."
                return report

        workdir = tempfile.mkdtemp(prefix="ecofleet-drill-")
        try:
            dump_path = os.path.join(workdir, "dump.bin")
            with open(dump_path, "wb") as handle:
                handle.write(raw)
            args, env = _connection_args(drill)
            command = ["pg_restore", "--no-owner", "--no-privileges", "--exit-on-error", *args,
                       "-d", drill.database or "", dump_path]
            try:
                _run_pg_tool(command, env, "pg_restore")
            except RuntimeError as exc:
                report["reason"] = str(exc)
                return report
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

        restored: Dict[str, Optional[int]] = {}
        with engine.connect() as connection:
            existing = set(inspect(connection).get_table_names())
            for table in manifest["counts"]:
                if table in existing:
                    restored[table] = int(connection.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar() or 0)
                else:
                    restored[table] = None
        mismatched = {t: (expected, restored.get(t)) for t, expected in manifest["counts"].items()
                      if restored.get(t) != expected}
        if mismatched:
            report["reason"] = f"Satır sayıları manifest ile uyuşmuyor: {mismatched}"
            return report
        report.update({"ok": True, "engine": "postgres", "tables": len(manifest["counts"]),
                       "rows": sum(manifest["counts"].values())})
        return report
    finally:
        engine.dispose()
