"""Yedekleme testleri: şifreleme, PostgreSQL yedeği (pg_dump), dış kopya, saklama, prova ve sağlık.

pg_dump / pg_restore gerektiren testler bu araçlar PATH üzerinde yoksa atlanır. Bunlar CI ve Docker test
imajında bulunur; Windows ana makinede genellikle yoktur.
"""
import base64
import json
import os
import shutil
from datetime import datetime, timedelta

import pytest

from core import backup as backup_mod
from core import config as app_config
from core import crypto as crypto_mod
from core.clock import utcnow
from tests.support import *  # noqa: F401,F403
from tests.support import _count_notlar, _make_source_db, client, login_as, main, pg_rows, pg_run, scratch_database

needs_pg_tools = pytest.mark.skipif(
    shutil.which("pg_dump") is None or shutil.which("pg_restore") is None,
    reason="pg_dump/pg_restore PATH üzerinde yok (CI ve Docker test imajında çalışır)",
)
UNREACHABLE_URL = "postgresql://kullanici:parola@127.0.0.1:1/ecofleet_test"


def test_crypto_roundtrip_detects_tampering_and_wrong_key(monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(os.urandom(32)).decode())
    blob = crypto_mod.encrypt_bytes(b"gizli veri")
    assert b"gizli" not in blob
    assert crypto_mod.decrypt_bytes(blob) == b"gizli veri"
    tampered = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(ValueError):
        crypto_mod.decrypt_bytes(tampered)
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(os.urandom(32)).decode())
    with pytest.raises(ValueError):
        crypto_mod.decrypt_bytes(blob)


def test_missing_or_invalid_backup_key_refuses_before_dumping(monkeypatch, tmp_path):
    backups = tmp_path / "yedek"
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", "")
    with pytest.raises(RuntimeError):
        backup_mod.write_backup(UNREACHABLE_URL, str(backups))
    assert not backups.exists()  # anahtar kontrolü dökümden önce yapılır; hiçbir dosya yazılmaz
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(b"kisa").decode())
    with pytest.raises(RuntimeError):
        backup_mod.write_backup(UNREACHABLE_URL, str(backups))
    assert not backups.exists()


@needs_pg_tools
def test_full_postgres_backup_is_encrypted_consistent_and_manifested(tmp_path, scratch_url):
    _make_source_db(scratch_url, rows=3)
    backups = tmp_path / "yedek"
    manifest = backup_mod.write_backup(scratch_url, str(backups))
    assert manifest["engine"] == "postgres"
    assert manifest["counts"]["notlar"] == 3
    assert manifest["offsite"]["status"] == "disabled"
    encrypted = backups / manifest["file"]
    assert encrypted.name.endswith(".dump.enc") and encrypted.exists()
    assert crypto_mod.sha256_hex(encrypted.read_bytes()) == manifest["sha256"]
    raw = crypto_mod.decrypt_bytes(encrypted.read_bytes())
    assert raw[:5] == b"PGDMP"  # pg_dump özel biçim başlığı
    assert [p.name for p in backups.iterdir() if p.name.endswith(".dump")] == []  # düz metin döküm yazılmadı
    assert backup_mod.backup_status(str(backups), "", utcnow())["status"] == "ok"


@needs_pg_tools
def test_restored_backup_contains_the_same_rows(tmp_path, scratch_url):
    _make_source_db(scratch_url, rows=4)
    backups = tmp_path / "yedek"
    backup_mod.write_backup(scratch_url, str(backups))
    with scratch_database("geri") as drill:
        report = backup_mod.run_restore_drill(str(backups), drill)
        assert report["ok"] is True, report
        assert report["rows"] == 4
        assert _count_notlar(drill) == 4


@needs_pg_tools
def test_offsite_copy_is_written_and_verified(tmp_path, scratch_url):
    _make_source_db(scratch_url)
    backups, offsite = tmp_path / "yedek", tmp_path / "dis"
    manifest = backup_mod.write_backup(scratch_url, str(backups), str(offsite))
    assert manifest["offsite"]["status"] == "ok"
    assert (offsite / manifest["file"]).read_bytes() == (backups / manifest["file"]).read_bytes()
    assert backup_mod.backup_status(str(backups), str(offsite), utcnow())["status"] == "ok"


@needs_pg_tools
def test_failed_offsite_copy_is_reported_as_warning(tmp_path, scratch_url):
    _make_source_db(scratch_url)
    backups = tmp_path / "yedek"
    not_a_directory = tmp_path / "dosya"
    not_a_directory.write_text("bu bir dizin değil", encoding="utf-8")
    manifest = backup_mod.write_backup(scratch_url, str(backups), str(not_a_directory))
    assert manifest["offsite"]["status"] == "failed"
    status = backup_mod.backup_status(str(backups), str(not_a_directory), utcnow())
    assert status["status"] == "warning"
    assert any("Dış kopya" in reason for reason in status["reasons"])


def test_retention_keeps_daily_weekly_and_monthly_points_and_prunes_the_rest(tmp_path):
    now = datetime(2026, 6, 30, 12, 0, 0)
    backups = tmp_path / "saklama"
    backups.mkdir()
    created = []
    for days_back in range(0, 400):
        for hour in (2, 10):
            moment = (now - timedelta(days=days_back)).replace(hour=hour, minute=0, second=0, microsecond=0)
            if moment > now:
                continue
            stamp = moment.strftime(backup_mod.STAMP_FORMAT)
            name = f"{backup_mod.FULL_PREFIX}{stamp}{backup_mod.DUMP_SUFFIX}"
            (backups / name).write_bytes(b"x")
            (backups / f"{backup_mod.FULL_PREFIX}{stamp}{backup_mod.MANIFEST_SUFFIX}").write_text(
                json.dumps({"file": name, "created_at": moment.isoformat()}), encoding="utf-8")
            created.append(moment)

    backup_mod.apply_retention(backups, now)
    remaining = [
        datetime.fromisoformat(json.loads(path.read_text(encoding="utf-8"))["created_at"])
        for path in backups.glob(f"*{backup_mod.MANIFEST_SUFFIX}")
    ]
    for days_back in range(7):
        day = (now - timedelta(days=days_back)).date()
        assert any(t.date() == day for t in remaining), day
    for weeks_back in range(4):
        key = (now - timedelta(weeks=weeks_back)).isocalendar()[:2]
        assert any(t.isocalendar()[:2] == key for t in remaining)
    for months_back in range(6):
        year, month = backup_mod._shift_month(now.year, now.month, -months_back)
        assert any((t.year, t.month) == (year, month) for t in remaining)
    assert len(remaining) < len(created)
    assert max(remaining) == max(created)
    assert min(remaining) >= datetime(2026, 1, 1)  # 6 aylık politika


@needs_pg_tools
def test_restore_drill_refuses_a_non_empty_target(tmp_path, scratch_url):
    _make_source_db(scratch_url)
    backups = tmp_path / "yedek"
    backup_mod.write_backup(scratch_url, str(backups))
    with scratch_database("dolu") as drill:
        pg_run(drill, "CREATE TABLE baska (id INTEGER)")
        report = backup_mod.run_restore_drill(str(backups), drill)
        assert report["ok"] is False
        assert "boş değil" in report["reason"]
        assert pg_rows(drill, "SELECT COUNT(*) FROM pg_tables WHERE schemaname = 'public'") == [(1,)]  # hedef değişmedi


@needs_pg_tools
def test_restore_drill_fails_for_tampered_backups(tmp_path, scratch_url):
    _make_source_db(scratch_url)
    backups = tmp_path / "yedek"
    manifest = backup_mod.write_backup(scratch_url, str(backups))
    encrypted = backups / manifest["file"]
    original = encrypted.read_bytes()
    encrypted.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    with scratch_database("prova") as drill:
        assert backup_mod.run_restore_drill(str(backups), drill)["ok"] is False  # manifest özeti uyuşmaz
        # Saldırgan manifest özetini de güncellese bile şifreleme etiketi değişikliği yakalar
        real_manifest = next(backups.glob(f"*{backup_mod.MANIFEST_SUFFIX}"))
        data = json.loads(real_manifest.read_text(encoding="utf-8"))
        data["sha256"] = crypto_mod.sha256_hex(encrypted.read_bytes())
        real_manifest.write_text(json.dumps(data), encoding="utf-8")
        result = backup_mod.run_restore_drill(str(backups), drill)
        assert result["ok"] is False and "bütünlük" in result["reason"]
        assert pg_rows(drill, "SELECT COUNT(*) FROM pg_tables WHERE schemaname = 'public'") == [(0,)]


@needs_pg_tools
def test_restore_drill_does_not_touch_the_source_database(tmp_path, scratch_url):
    _make_source_db(scratch_url, rows=2)
    backups = tmp_path / "yedek"
    backup_mod.write_backup(scratch_url, str(backups))
    with scratch_database("prova") as drill:
        assert backup_mod.run_restore_drill(str(backups), drill)["ok"] is True
    assert _count_notlar(scratch_url) == 2


@needs_pg_tools
def test_health_endpoint_reports_backup_state(monkeypatch, tmp_path, scratch_url):
    backups = str(tmp_path / "yedek")
    monkeypatch.setattr(main, "BACKUP_DIR", backups)
    monkeypatch.setattr(main, "OFFSITE_DIR", "")
    _make_source_db(scratch_url)
    first = client.get("/health").json()
    assert first["backup"]["status"] == "critical"
    assert str(tmp_path) not in json.dumps(first)  # yanıt dosya yolu içermez

    backup_mod.write_backup(scratch_url, backups)
    healthy = client.get("/health").json()
    assert healthy["status"] == "ok"
    assert str(tmp_path) not in json.dumps(healthy)

    status_path = os.path.join(backups, backup_mod.STATUS_FILE)
    with open(status_path, encoding="utf-8") as handle:
        data = json.load(handle)
    data["created_at"] = (utcnow() - timedelta(hours=30)).isoformat()
    with open(status_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)
    assert client.get("/health").json()["status"] == "warning"


@needs_pg_tools
def test_admin_backup_endpoint_writes_an_encrypted_backup_and_returns_only_the_name(tmp_path):
    _, headers_a = login_as("admin_a")
    response = client.post("/api/admin/backup-database", headers=headers_a)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file"].endswith(".dump.enc")
    assert "/" not in body["file"] and "\\" not in body["file"]
    written = list((tmp_path / "yedekler").glob("*.enc"))
    assert [p.name for p in written] == [body["file"]]


def test_pg_tool_major_version_is_parsed_from_both_formats():
    assert backup_mod.major_version_from_text("pg_dump (PostgreSQL) 17.12 (Debian 17.12-0+deb13u1)") == 17
    assert backup_mod.major_version_from_text("170002") == 17  # server_version_num biçimi
    assert backup_mod.major_version_from_text("160011") == 16

