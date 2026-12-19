"""Test modülü (otomatik bölünmüş): test_constraints."""
from core.clock import utcnow
from tests.support import *  # noqa: F401,F403


def test_daily_km_one_record_per_plate_per_day_per_tenant():
    _expect_ok(models.DailyKmLog(tenant_id=1, plate="34 GUN 1", date_str="2026-01-01",
                                 first_km=10, last_km=20, daily_km_diff=10))
    # Aynı kurum, aynı plaka, aynı gün: reddedilir
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 GUN 1", date_str="2026-01-01",
                                        first_km=30, last_km=40, daily_km_diff=10))
    # Başka kurum aynı plaka ve gün için kayıt açabilir
    _expect_ok(models.DailyKmLog(tenant_id=2, plate="34 GUN 1", date_str="2026-01-01",
                                 first_km=1, last_km=2, daily_km_diff=1))


def test_daily_km_numeric_checks_reject_negative_and_inverted_values():
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 NEG 1", date_str="2026-01-02", first_km=-1, last_km=5))
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 NEG 2", date_str="2026-01-02", first_km=50, last_km=10))
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 NEG 3", date_str="2026-01-02",
                                        first_km=5, last_km=10, edit_count=0))
    _expect_ok(models.DailyKmLog(tenant_id=1, plate="34 NEG 4", date_str="2026-01-02",
                                 first_km=5, last_km=10, daily_km_diff=5))


def test_fuel_numeric_checks_reject_negative_values():
    base = dict(tenant_id=1, plate="34 YAK 1", plate_norm="34YAK1", row_hash="h-ok")
    _expect_violation(models.FuelRecord(**{**base, "row_hash": "h-1", "liters": -1.0}))
    _expect_violation(models.FuelRecord(**{**base, "row_hash": "h-2", "total_amount": -5.0}))
    _expect_ok(models.FuelRecord(**{**base, "row_hash": "h-3", "liters": 40.0, "total_amount": 1200.0}))


def test_role_approval_and_plan_are_limited_to_known_values():
    _expect_violation(_user(username="rolsuz", role="superuser"))
    _expect_violation(_user(username="onaysiz", approval_status="Bekliyor"))
    _expect_ok(_user(username="gecerli", role="yetkili", approval_status="Pending"))

    db = TestingSessionLocal()
    try:
        db.add(models.Tenant(name="Plansiz", slug="plansiz", plan="gold", is_active=True))
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()
    _expect_ok(models.Tenant(name="Pro Kurum", slug="pro-kurum", plan="pro", is_active=True))


def test_phone_is_unique_per_tenant_but_empty_phones_are_allowed():
    _expect_ok(_user(username="tel1", phone="5559990001"))
    # Aynı kurumda aynı telefon: reddedilir
    _expect_violation(_user(username="tel2", phone="5559990001"))
    # Başka kurumda aynı telefon: izinli
    _expect_ok(_user(tenant_id=2, username="tel3", phone="5559990001"))
    # Boş telefonlar birbiriyle çakışmaz
    _expect_ok(_user(username="bos1", phone=""))
    _expect_ok(_user(username="bos2", phone=""))


def test_user_must_belong_to_a_tenant():
    _expect_violation(_user(username="kurumsuz", tenant_id=None))


def test_session_must_belong_to_the_same_tenant_as_its_user():
    db = TestingSessionLocal()
    admin_a = db.query(models.User).filter(models.User.username == "admin_a").first()
    admin_a_id = admin_a.id
    db.close()
    now = utcnow()

    def session(tenant_id, token):
        return models.UserSession(
            tenant_id=tenant_id, user_id=admin_a_id, refresh_token_hash=token,
            created_at=now, last_used_at=now, expires_at=now + timedelta(days=1),
            absolute_expires_at=now + timedelta(days=30),
        )

    # Kullanıcının kendi kurumuna ait oturum: kabul
    _expect_ok(session(1, "tok-own"))
    # Firma A kullanıcısının Firma B kurumuna bağlı oturumu: reddedilir (bileşik FK)
    _expect_violation(session(2, "tok-cross"))


def test_session_expiry_must_be_after_creation():
    db = TestingSessionLocal()
    admin_a_id = db.query(models.User).filter(models.User.username == "admin_a").first().id
    db.close()
    now = utcnow()
    _expect_violation(models.UserSession(
        tenant_id=1, user_id=admin_a_id, refresh_token_hash="tok-expired",
        created_at=now, last_used_at=now, expires_at=now, absolute_expires_at=now + timedelta(days=30),
    ))


def test_duplicate_phone_in_same_tenant_returns_409_via_api():
    _, headers_a = login_as("admin_a")
    first = _create_direct(headers_a, username="telefonlu1", phone="5551230001")
    assert first.status_code == 200, first.text
    # Aynı kurumda aynı telefon: istemciye 409 (iç hata ayrıntısı yok)
    dup = _create_direct(headers_a, username="telefonlu2", phone="5551230001")
    assert dup.status_code == 409
    assert "Lütfen" in dup.json()["detail"] or "tekrar" in dup.json()["detail"]
    assert "sqlalchemy" not in dup.text.lower()
    # Başka kurum aynı telefonla açabilir
    _, headers_b = login_as("admin_b")
    other = _create_direct(headers_b, username="telefonlu3", phone="5551230001")
    assert other.status_code == 200, other.text


def test_integrity_checker_reports_violations_in_legacy_database(scratch_url, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "check_integrity", os.path.join(ROOT_DIR, "scripts", "check_integrity.py")
    )
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)

    # Yeni kurulum: temiz, ihlal yok
    with scratch_database("temiz") as clean_url:
        clean_engine = create_engine(clean_url)
        models.Base.metadata.create_all(bind=clean_engine)
        assert all(not count for _, count, _ in checker.run_checks(clean_engine) if count is not None)
        clean_engine.dispose()

    # Eski kurulum simülasyonu: kısıtlar ve benzersiz telefon indeksi olmadan yazılmış ihlalli veri
    legacy_engine = create_engine(scratch_url)
    models.Base.metadata.create_all(bind=legacy_engine)
    with legacy_engine.begin() as connection:
        for (constraint,) in connection.execute(text(
            "SELECT conname FROM pg_constraint WHERE contype = 'c' AND connamespace = 'public'::regnamespace"
        )).fetchall():
            table = connection.execute(text(
                "SELECT conrelid::regclass::text FROM pg_constraint WHERE conname = :n"), {"n": constraint}).scalar()
            connection.execute(text(f'ALTER TABLE {table} DROP CONSTRAINT "{constraint}"'))
        connection.execute(text("DROP INDEX uq_user_tenant_phone"))
    db = sessionmaker(bind=legacy_engine)()
    db.add(models.Tenant(id=1, name="Eski", slug="eski", plan="gold", is_active=True))
    db.commit()  # kurum önce yazılır: alt tablolardaki yabancı anahtar sırası garanti olsun
    db.add(_user(username="eski1", phone="5550001111"))
    db.add(_user(username="eski2", phone="5550001111"))
    db.add(_user(username="eski3", role="superuser"))
    db.add(models.DailyKmLog(tenant_id=1, plate="34 ESK 1", date_str="2026-03-01", first_km=-4, last_km=2, daily_km_diff=0))
    db.commit()
    db.close()

    results = {label: count for label, count, _ in checker.run_checks(legacy_engine) if count is not None}
    legacy_engine.dispose()
    assert results["aynı kurumda aynı telefon (boş olmayan)"] == 1
    assert results["geçersiz kullanıcı rolü"] == 1
    assert results["geçersiz kurum planı"] == 1
    assert results["günlük KM: negatif değer, son KM < ilk KM veya edit_count < 1"] == 1
    assert checker.main(["--url", scratch_url]) == 1


# 18. ARAÇ SAYISAL ALANLARI: DOĞRULAMA, NORMALİZASYON VE TOPLU İÇE AKTARMA ATOMİKLİĞİ
def test_vehicle_numeric_fields_are_validated_and_normalized():
    _, headers_a = login_as("admin_a")

    assert client.post("/api/vehicles/save", json={"plate": "34 SAY 1", "km": "-5"}, headers=headers_a).status_code == 400
    assert client.post("/api/vehicles/save", json={"plate": "34 SAY 2", "km": "abc"}, headers=headers_a).status_code == 400
    assert client.post("/api/vehicles/save", json={"plate": "34 SAY 3", "mtvAmount": "-1"}, headers=headers_a).status_code == 400

    ok = client.post("/api/vehicles/save", json={"plate": "34 SAY 4", "km": "1.234,5"}, headers=headers_a)
    assert ok.status_code == 200, ok.text
    stored = [v for v in client.get("/api/vehicles", headers=headers_a).json() if v["plate"] == "34 SAY 4"][0]
    assert stored["km"] == "1234.5"

    empty = client.post("/api/vehicles/save", json={"plate": "34 SAY 5", "km": ""}, headers=headers_a)
    assert empty.status_code == 200, empty.text


def test_personnel_cannot_save_negative_km_on_assigned_vehicle():
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="personel_km").status_code == 200
    vid = client.post(
        "/api/vehicles/save",
        json={"plate": "34 PRS 1", "responsible": "Personel X", "km": "100"},
        headers=headers_a,
    ).json()["vehicle"]["id"]

    _, personel_headers = login_as("personel_km", "PersonelSifre123")
    bad = client.post("/api/vehicles/save", json={"id": vid, "km": "-1"}, headers=personel_headers)
    assert bad.status_code == 400
    good = client.post("/api/vehicles/save", json={"id": vid, "km": "250"}, headers=personel_headers)
    assert good.status_code == 200, good.text


def test_bulk_import_rejects_whole_batch_on_one_invalid_row():
    _, headers_a = login_as("admin_a")
    bulk = client.post(
        "/api/vehicles/bulk-upsert",
        json={"rows": [{"plate": "34 BLK 1", "km": "100"}, {"plate": "34 BLK 2", "km": "-3"}]},
        headers=headers_a,
    )
    assert bulk.status_code == 400
    assert "2. satır" in bulk.json()["detail"]
    # Hiçbir satır yazılmamış olmalı (atomiklik)
    assert client.get("/api/vehicles", headers=headers_a).json() == []


def test_legacy_invalid_km_value_does_not_crash_updates():
    _, headers_a = login_as("admin_a")
    vid = client.post("/api/vehicles/save", json={"plate": "34 ESK 9", "km": "10"}, headers=headers_a).json()["vehicle"]["id"]
    db = TestingSessionLocal()
    db.query(models.Vehicle).filter(models.Vehicle.id == vid).update({"km": "eski-bozuk-deger"})
    db.commit()
    db.close()

    # Eski bozuk kayıt güncellenebilmeli (500 yerine geçerli bir yanıt)
    resp = client.post("/api/vehicles/save", json={"id": vid, "plate": "34 ESK 9", "km": "20"}, headers=headers_a)
    assert resp.status_code == 200, resp.text
