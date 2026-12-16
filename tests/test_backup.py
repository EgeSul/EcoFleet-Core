"""Test modülü (otomatik bölünmüş): test_backup."""
from core.clock import utcnow
from pathlib import Path
from tests.support import *  # noqa: F401,F403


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


def test_missing_or_invalid_backup_key_refuses_to_write(monkeypatch, tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", "")
    with pytest.raises(RuntimeError):
        crypto_mod.encrypt_bytes(b"x")
    with pytest.raises(RuntimeError):
        backup_mod.write_backup(url, str(tmp_path / "yedek"))
    # Anahtar yokken düz metin yedek de yazılmamış olmalı
    assert not (tmp_path / "yedek").exists() or not any((tmp_path / "yedek").iterdir())
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(b"kisa").decode())
    with pytest.raises(RuntimeError):
        crypto_mod.encrypt_bytes(b"x")


def test_full_sqlite_backup_is_encrypted_consistent_and_manifested(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db", rows=3)
    backups = tmp_path / "yedek"
    manifest = backup_mod.write_backup(url, str(backups))
    assert manifest["counts"] == {"notlar": 3}
    assert manifest["offsite"]["status"] == "disabled"
    encrypted = backups / manifest["file"]
    assert encrypted.name.endswith(".db.enc") and encrypted.exists()
    assert crypto_mod.sha256_hex(encrypted.read_bytes()) == manifest["sha256"]
    # Şifresi çözülen yedek açılabilir ve veri tam
    restored = tmp_path / "acik.db"
    restored.write_bytes(crypto_mod.decrypt_bytes(encrypted.read_bytes()))
    assert _count_notlar(restored) == 3
    # Düz metin kopya kalıcı olarak yazılmadı
    assert not [p for p in backups.iterdir() if p.name.endswith(".db") or "snapshot" in p.name]
    status = backup_mod.backup_status(str(backups), "", utcnow())
    assert status["status"] == "ok"


def test_offsite_copy_is_written_and_verified(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    backups, offsite = tmp_path / "yedek", tmp_path / "dis"
    manifest = backup_mod.write_backup(url, str(backups), str(offsite))
    assert manifest["offsite"]["status"] == "ok"
    assert (offsite / manifest["file"]).read_bytes() == (backups / manifest["file"]).read_bytes()
    assert backup_mod.backup_status(str(backups), str(offsite), utcnow())["status"] == "ok"


def test_failed_offsite_copy_is_reported_as_warning(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    backups = tmp_path / "yedek"
    not_a_directory = tmp_path / "dosya"
    not_a_directory.write_text("bu bir dizin değil")
    manifest = backup_mod.write_backup(url, str(backups), str(not_a_directory))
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
            name = f"{backup_mod.FULL_PREFIX}{stamp}.db.enc"
            (backups / name).write_bytes(b"x")
            (backups / f"{backup_mod.FULL_PREFIX}{stamp}{backup_mod.MANIFEST_SUFFIX}").write_text(
                json.dumps({"file": name, "created_at": moment.isoformat()}), encoding="utf-8")
            created.append(moment)

    backup_mod.apply_retention(backups, now)
    remaining = []
    for manifest_path in backups.glob(f"*{backup_mod.MANIFEST_SUFFIX}"):
        remaining.append(datetime.fromisoformat(json.loads(manifest_path.read_text(encoding="utf-8"))["created_at"]))

    # Son 7 günün her birinde en az bir yedek kalır
    for days_back in range(7):
        day = (now - timedelta(days=days_back)).date()
        assert any(t.date() == day for t in remaining), day
    # Son 4 haftanın her birinde en az bir yedek kalır
    for weeks_back in range(4):
        key = (now - timedelta(weeks=weeks_back)).isocalendar()[:2]
        assert any(t.isocalendar()[:2] == key for t in remaining)
    # Son 6 ayın her birinde en az bir yedek kalır
    for months_back in range(6):
        year, month = backup_mod._shift_month(now.year, now.month, -months_back)
        assert any((t.year, t.month) == (year, month) for t in remaining)
    # Politika dışı eski yedekler silinmiş; en yeni her zaman kalır
    assert len(remaining) < len(created)
    assert max(remaining) == max(created)
    # 6 aylık politika: en eski korunan yedek Ocak 2026'dan önce olamaz
    assert min(remaining) >= datetime(2026, 1, 1)


def test_restore_drill_passes_for_a_good_backup_and_fails_for_tampered_ones(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db", rows=5)
    backups = tmp_path / "yedek"
    manifest = backup_mod.write_backup(url, str(backups))

    good = backup_mod.run_restore_drill(str(backups))
    assert good["ok"] is True and good["rows"] == 5

    encrypted = backups / manifest["file"]
    original = encrypted.read_bytes()
    tampered = original[:-1] + bytes([original[-1] ^ 1])
    encrypted.write_bytes(tampered)
    assert backup_mod.run_restore_drill(str(backups))["ok"] is False  # manifest özeti uyuşmaz

    # Saldırgan manifest özetini de güncellese bile şifreleme etiketi yakalar
    real_manifest = next(backups.glob(f"*{backup_mod.MANIFEST_SUFFIX}"))
    data = json.loads(real_manifest.read_text(encoding="utf-8"))
    data["sha256"] = crypto_mod.sha256_hex(tampered)
    real_manifest.write_text(json.dumps(data), encoding="utf-8")
    result = backup_mod.run_restore_drill(str(backups))
    assert result["ok"] is False and "bütünlük" in result["reason"]


def test_restore_drill_does_not_touch_the_source_database(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db", rows=2)
    before = (tmp_path / "kaynak.db").read_bytes()
    backup_mod.write_backup(url, str(tmp_path / "yedek"))
    assert backup_mod.run_restore_drill(str(tmp_path / "yedek"))["ok"] is True
    assert (tmp_path / "kaynak.db").read_bytes() == before


def test_health_endpoint_reports_backup_state(monkeypatch, tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    backups = str(tmp_path / "yedek")
    monkeypatch.setattr(main, "BACKUP_DIR", backups)
    monkeypatch.setattr(main, "OFFSITE_DIR", "")

    first = client.get("/health").json()
    assert first["backup"]["status"] == "critical"
    assert str(tmp_path) not in json.dumps(first)

    backup_mod.write_backup(url, backups)
    healthy = client.get("/health").json()
    assert healthy["status"] == "ok"
    assert str(tmp_path) not in json.dumps(healthy)

    # Son yedek eşiğin üstünde eski ise uyarı
    status_path = os.path.join(backups, backup_mod.STATUS_FILE)
    data = json.loads(Path(status_path).read_text(encoding="utf-8"))
    data["created_at"] = (utcnow() - timedelta(hours=30)).isoformat()
    Path(status_path).write_text(json.dumps(data), encoding="utf-8")
    stale = client.get("/health").json()
    assert stale["status"] == "warning"


def test_admin_backup_endpoint_writes_an_encrypted_backup_and_returns_only_the_name(tmp_path, monkeypatch):
    _, headers_a = login_as("admin_a")
    response = client.post("/api/admin/backup-database", headers=headers_a)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file"].endswith(".enc")
    assert "/" not in body["file"] and "\\" not in body["file"]  # yalnızca ad, dizin yolu değil
    written = list((tmp_path / "yedekler").glob("*.enc"))
    assert [p.name for p in written] == [body["file"]]
