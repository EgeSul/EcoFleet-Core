import ast
import base64
import glob
import json
import os
import contextlib
import subprocess
import uuid

import yaml
import re
import sys

import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# Proje ana dizinini Python yoluna ekle
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("ECOFLEET_BACKUP_KEY", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")  # testler şifreli yedek üretebilsin

# PostgreSQL test veritabanı. Testler tabloları boşaltır ve yeniden oluşturur; bu yüzden gerçek veritabanına
# karşı çalışmamak için adında 'test' geçmeyen bir URL reddedilir.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL tanımlı değil (PostgreSQL test veritabanı). Bkz. README: Testler.")
_TEST_URL = make_url(TEST_DATABASE_URL)
if _TEST_URL.get_backend_name() != "postgresql" or "test" not in (_TEST_URL.database or "").lower():
    raise RuntimeError("TEST_DATABASE_URL PostgreSQL olmalı ve veritabanı adı 'test' içermeli.")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL  # uygulama (database.py) bu test veritabanına bağlanır
import main
import models
from core import config as app_config
from core import plans
from core import mailer
from core import backup as backup_mod
from core import settings as app_settings
from core.metrics import HttpMetrics
from core import crypto as crypto_mod
from core.security import hash_token
from core import permissions as perms
from fastapi.routing import APIRoute
import routers as routers_pkg
from routers import admin as admin_router, modules as modules_router, notifications as notif_router, tenants as tenants_router2, users as users_router, vehicles as vehicles_router
from database import engine as TEST_ENGINE, get_db

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


main.app.dependency_overrides[get_db] = override_get_db
client = TestClient(main.app)

PLATFORM_KEY = "platform-test-key-0123456789abcdef0123456789"
PLATFORM_HEADERS = {"X-Platform-Key": PLATFORM_KEY}


def ensure_tenants(db):
    """models.Tenant tanımlıysa 1 ve 2 numaralı test şirketlerini otomatik açar."""
    if not hasattr(models, "Tenant"):
        return
    for tid in (1, 2):
        if not db.query(models.Tenant).filter(models.Tenant.id == tid).first():
            kwargs = {"id": tid}
            for col in models.Tenant.__table__.columns:
                if col.name == "id" or col.nullable or col.default is not None:
                    continue
                py_type = col.type.python_type
                if py_type is bool:
                    kwargs[col.name] = True
                elif py_type is int:
                    kwargs[col.name] = tid
                else:
                    kwargs[col.name] = f"firma_{tid}"
            db.add(models.Tenant(**kwargs))
    db.commit()


@pytest.fixture(autouse=True)
def setup_clean_db():
    """Her testten önce tertemiz tablolar ve iki ayrı şirketin adminini hazırlar."""
    _ensure_schema()
    _truncate_all()

    db = TestingSessionLocal()
    ensure_tenants(db)
    _sync_sequences()  # sabit kimlikli (1, 2) kurumlardan sonra otomatik kimlik sayacı ilerletilir

    admin_a = models.User(
        tenant_id=1,
        username="admin_a",
        email="admin@firma-a.com",
        phone="5550000001",
        password_hash=main.hash_password("GucluSifre123"),
        full_name="Ali A",
        role="admin",
        unit="Merkez",
        title="Admin",
        photo="",
        is_active=True,
        approval_status="Approved",
        approved_by="system",
        created_at="2026-01-01 00:00:00",
    )
    admin_b = models.User(
        tenant_id=2,
        username="admin_b",
        email="admin@firma-b.com",
        phone="5550000002",
        password_hash=main.hash_password("GucluSifre123"),
        full_name="Veli B",
        role="admin",
        unit="Merkez",
        title="Admin",
        photo="",
        is_active=True,
        approval_status="Approved",
        approved_by="system",
        created_at="2026-01-01 00:00:00",
    )
    db.add_all([admin_a, admin_b])
    db.commit()
    db.close()
    yield


@pytest.fixture(autouse=True)
def _isolated_backup_dir(tmp_path, monkeypatch):
    from routers import admin as admin_module
    backups = str(tmp_path / "yedekler")
    monkeypatch.setattr(app_config, "BACKUP_DIR", backups)
    monkeypatch.setattr(admin_module, "BACKUP_DIR", backups)
    monkeypatch.setattr(main, "BACKUP_DIR", backups)


@pytest.fixture(autouse=True)
def _relaxed_login_limits(monkeypatch):
    # Hız sınırları ve sıfırlama istekleri diğer testleri etkilemesin; ilgili testler kendi değerini ayarlar
    from core import throttle
    monkeypatch.setattr(app_config, "LOGIN_MAX_ATTEMPTS", 100000)
    monkeypatch.setattr(app_config, "RESET_REQUEST_LIMIT", 100000)
    throttle.login_limiter.clear()
    throttle.reset_limiter.clear()


@pytest.fixture(autouse=True)
def _relaxed_session_limit(monkeypatch):
    monkeypatch.setattr(app_config, "MAX_ACTIVE_SESSIONS", 1000)


def login_as(username: str, password: str = "GucluSifre123"):
    resp = client.post("/api/auth/login", json={"identifier": username, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return data, headers


# 1. ARGON2 & YETKİSİZ ERİŞİM TESTİ


# 2. ÇAPRAZ KİRACI ARAÇ İZOLASYONU + BİLEŞİK BENZERSİZLİK TESTİ


# 3. MODÜL, BİLDİRİM VE AUDIT İZOLASYONU TESTİ


# 4. REFRESH TOKEN ROTATION, LOGOUT VE ŞİFRE DEĞİŞTİRME TESTİ

    # 5. TENANT BAZLI BACKUP & RESTORE (CHECKSUM + İZOLASYON) TESTİ

    # 6. KURUM ONBOARDING, SUBDOMAIN/SLUG GİRİŞİ VE DONDURULAN KURUM KİLİDİ TESTİ


# 7. KURUM AÇMA PLATFORM ANAHTARI İLE KORUNUR


def _create_direct(headers, **overrides):
    body = {
        "username": "personel_x",
        "email": "",
        "phone": "",
        "full_name": "Personel X",
        "confirm_full_name": "Personel X",
        "password": "PersonelSifre123",
        "role": "personel",
        "unit": "Merkez",
        "title": "Personel",
    }
    body.update(overrides)
    return client.post("/api/users/create-direct", json=body, headers=headers)


# 8. YETKİLİ ADMİN HESABINI YÖNETEMEZ (VE CROSS-TENANT ADMİN YÖNETİMİ REDDEDİLİR)


# 9. KURUMDA SON AKTİF ADMİN KİLİTLENEMEZ


# 10. ROL DEĞERLERİ WHITELIST İLE SINIRLIDIR


# 11. KAYIT KURUM KODU ZORUNLU, BAŞVURU YANLIŞ KURUMA DÜŞMEZ, RED MESAJI DOĞRU GELİR


# 12. DAĞITIM DOSYALARI ÇALIŞMA ZAMANI PAKETLERİNİ İÇERİR


# 13. TENANT KAPSAMI: ÇAPRAZ KİRACI KAYNAK ERİŞİM MATRİSİ (parametrik)
def _tenant_a_resources():
    _, headers_a = login_as("admin_a")
    veh_id = client.post("/api/vehicles/save", json={"plate": "34 MTX 001"}, headers=headers_a).json()["vehicle"]["id"]
    client.post(
        "/api/modules/create",
        json={"module_key": "faults", "record": {"Plaka": "34 MTX 001", "Durum": "Arızalı"}},
        headers=headers_a,
    )
    mod_id = client.get("/api/modules", headers=headers_a).json()["faults"][0]["id"]
    notif_id = client.get("/api/notifications", headers=headers_a).json()[0]["id"]
    admin_id = login_as("admin_a")[0]["user"]["id"]
    return {"vehicle": veh_id, "module": mod_id, "notification": notif_id, "user": admin_id}




# 14. İSTEK GÖVDESİNDEKİ tenant_id YOK SAYILIR (kurum yalnızca token'dan)


# 15. TOKEN KURUMU ile İSTEK ADRESİ (x-tenant-slug) UYUŞMALI


# 16. STATİK KORUMA: ROUTER'LAR TENANT KAPSAMI DIŞINDA SORGU YAPAMAZ
PRE_AUTH_FUNCTIONS = {"login", "refresh_session", "accept_invitation", "request_password_reset", "confirm_password_reset"}
PLATFORM_FILES = {"platform.py"}  # platform uçları anahtarla korunur ve kurumlar arası çalışır  # kimlik öncesi: kullanıcı/oturum token'dan çözülür






# 17. FAZ 3: VERİTABANI KISITLARI (benzersizlik, CHECK, bileşik yabancı anahtar)
def _expect_ok(obj):
    db = TestingSessionLocal()
    try:
        db.add(obj)
        db.commit()
    finally:
        db.close()


def _expect_violation(obj):
    db = TestingSessionLocal()
    try:
        db.add(obj)
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()


def _user(**overrides):
    base = dict(
        tenant_id=1, username="kullanici", password_hash="hash", full_name="Test Kullanici",
        role="personel", approval_status="Approved", is_active=True, phone="",
    )
    base.update(overrides)
    return models.User(**base)






















# 18. ARAÇ SAYISAL ALANLARI: DOĞRULAMA, NORMALİZASYON VE TOPLU İÇE AKTARMA ATOMİKLİĞİ








# 19. FAZ 4: PLATFORM YÖNETİMİ, KURUM YAŞAM DÖNGÜSÜ
@pytest.fixture
def platform_enabled(monkeypatch):
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)


def _user_id(username, password="PersonelSifre123"):
    return client.post("/api/auth/login", json={"identifier": username, "password": password}).json()["user"]["id"]
























# 20. FAZ 5: YETKİ MATRİSİ (rol x uç), ALAN DÜZEYİ KURALI VE KAPSAM TESTLERİ
def _roster(platform=None):
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="yetkili_m", full_name="Yetkili M", confirm_full_name="Yetkili M",
                          role="yetkili").status_code == 200
    assert _create_direct(headers_a, username="personel_m", full_name="Personel M", confirm_full_name="Personel M").status_code == 200
    _, yetkili = login_as("yetkili_m", "PersonelSifre123")
    _, personel = login_as("personel_m", "PersonelSifre123")
    own = client.post("/api/vehicles/save", json={"plate": "34 RS 1", "responsible": "Personel M", "brand": "Eski"},
                      headers=headers_a).json()["vehicle"]["id"]
    other = client.post("/api/vehicles/save", json={"plate": "34 RS 2", "responsible": "Baska Biri"},
                        headers=headers_a).json()["vehicle"]["id"]
    return {"admin": headers_a, "yetkili": yetkili, "personel": personel, "own": own, "other": other,
            "personel_id": _user_id("personel_m"), "yetkili_id": _user_id("yetkili_m")}












def _route_permission_calls(dependant):
    for sub in dependant.dependencies:
        yield sub.call
        yield from _route_permission_calls(sub)


SELF_SERVICE_ENDPOINTS = {"logout", "logout_all_devices", "change_password", "list_sessions", "revoke_session"}  # yalnızca kendi oturumu/hesabı
PUBLIC_ENDPOINTS = {"login", "refresh_session", "register_account", "accept_invitation",
                    "resolve_tenant_public", "onboard_tenant",
                    "request_password_reset", "confirm_password_reset"}  # kimlik öncesi veya platform anahtarı




def auth_router_module():
    from routers import auth as auth_module
    return auth_module




# 22. FAZ 6: SaaS OTURUM SİSTEMİ (yeniden kullanım tespiti, hareketsizlik, mutlak ömür, oturum listesi, sınır)
def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _session_row_by_refresh(raw_refresh):
    db = TestingSessionLocal()
    row = db.query(models.UserSession).filter(models.UserSession.refresh_token_hash == hash_token(raw_refresh)).first()
    result = (row.id, row.absolute_expires_at, row.expires_at, row.last_used_at, row.created_at) if row else None
    db.close()
    return result


def _age_sessions(**fields):
    db = TestingSessionLocal()
    db.query(models.UserSession).update(fields, synchronize_session=False)
    db.commit()
    db.close()














# 23. FAZ 7: PAROLA GÜVENLİĞİ VE ERİŞİM ENGELLEME
def _lock_state(username):
    db = TestingSessionLocal()
    user = db.query(models.User).filter(models.User.username == username).first()
    state = (user.failed_login_attempts, user.locked_until)
    db.close()
    return state


def _set_lock(username, **fields):
    db = TestingSessionLocal()
    db.query(models.User).filter(models.User.username == username).update(fields, synchronize_session=False)
    db.commit()
    db.close()
















def _reset_token_from_log(monkeypatch):
    sent = {}

    def capture(to_email, username, link):
        sent["link"] = link
        return True

    monkeypatch.setattr(mailer, "send_password_reset", capture)
    return sent










# 24. FAZ 8: MIGRATION, İNDEKS PLANLARI, SAYFALAMA, TOPLU YAZMA


def _run_migrate(db_url, *args):
    """Migration'ı ayrı bir süreçte, verilen veritabanı üzerinde çalıştırır (uygulama veritabanına dokunmaz)."""
    env = {**os.environ, "DATABASE_URL": db_url, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(
        [sys.executable, os.path.join(ROOT_DIR, "scripts", "migrate.py"), *args],
        env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT_DIR,
    )


def _ensure_schema():
    """Test veritabanındaki tabloları bir kez (oturum başına) modellere göre yeniden kurar."""
    global _SCHEMA_READY
    if not globals().get("_SCHEMA_READY"):
        models.Base.metadata.drop_all(bind=TEST_ENGINE)
        models.Base.metadata.create_all(bind=TEST_ENGINE)
        _SCHEMA_READY = True


def _truncate_all():
    tables = ", ".join(f'"{table.name}"' for table in models.Base.metadata.sorted_tables)
    with TEST_ENGINE.begin() as connection:
        connection.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))


def _sync_sequences():
    """Elle verilen kimliklerden sonra otomatik kimlik sayacını en büyük kimliğin ardına taşır."""
    with TEST_ENGINE.begin() as connection:
        for table in models.Base.metadata.sorted_tables:
            key = list(table.primary_key.columns)
            if len(key) == 1 and str(key[0].type) == "INTEGER":
                connection.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('{table.name}', '{key[0].name}'), "
                    f"COALESCE((SELECT MAX({key[0].name}) FROM \"{table.name}\"), 0) + 1, false)"
                ))


def _admin_url():
    """Yeni geçici veritabanları oluşturmak için sunucunun 'postgres' bakım veritabanı."""
    return _TEST_URL.set(database="postgres")


@contextlib.contextmanager
def scratch_database(label="scratch"):
    """Testlere özel, geçici bir PostgreSQL veritabanı. İş bitince silinir. URL (parola dahil) döner."""
    name = f"ecofleet_test_{label}_{uuid.uuid4().hex[:10]}"
    admin = create_engine(_admin_url(), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield _TEST_URL.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def scratch_url():
    with scratch_database("fixture") as url:
        yield url


def pg_run(url, sql):
    """DDL/DML komutunu otomatik işlemle çalıştırır (ALTER/DROP gibi sorgular kalıcı olsun)."""
    engine = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            connection.execute(text(sql))
    finally:
        engine.dispose()


def pg_rows(url, sql):
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            return [tuple(row) for row in connection.execute(text(sql)).fetchall()]
    finally:
        engine.dispose()










def _plan(sql, no_sort=False):
    """Sorgu planı. Küçük test tablolarında planlayıcı tablo taramasını seçebileceği için indeks kullanımı zorlanır.

    no_sort=True: ayrı Sort düğümü kapatılır; sıralama bir indeksten sağlanmak zorunda kalır.
    """
    with TEST_ENGINE.begin() as connection:
        # Planlayıcı istatistikleri otomatik analiz zamanlamasına bağlı kalmasın: plan her zaman güncel veriye göre seçilir
        connection.exec_driver_sql("ANALYZE")
        connection.exec_driver_sql("SET LOCAL enable_seqscan = off")
        connection.exec_driver_sql("SET LOCAL enable_bitmapscan = off")  # sıralamayı indeks taraması verir
        if no_sort:
            connection.exec_driver_sql("SET LOCAL enable_sort = off")
        rows = connection.exec_driver_sql("EXPLAIN " + sql).fetchall()
    return "\n".join(str(row[0]) for row in rows)












# 25. FAZ 9: YEDEKLEME STRATEJİLERİ (şifreleme, tam yedek, dış kopya, saklama, prova, sağlık)
def _make_source_db(url, rows=3):
    pg_run(url, "CREATE TABLE notlar (id SERIAL PRIMARY KEY, metin TEXT NOT NULL)")
    for index in range(rows):
        pg_run(url, f"INSERT INTO notlar (metin) VALUES ('n{index}')")
    return url


def _count_notlar(url):
    return pg_rows(url, "SELECT COUNT(*) FROM notlar")[0][0]






















# 26. FAZ 10: ÜRETİM ALTYAPISI (doğrulama, belgeler, başlıklar, istek kimliği, hazırlık, metrikler, dağıtım dosyaları)
def _production_env(**overrides):
    env = {
        "ECOFLEET_ENV": "production",
        "ECOFLEET_SECRET_KEY": "u" * 40,
        "DATABASE_URL": "postgresql://ecofleet:parola@db:5432/ecofleet",
        "ECOFLEET_CORS_ORIGINS": "https://filo.example.gov.tr",
        "ECOFLEET_PUBLIC_URL": "https://filo.example.gov.tr",
        "ECOFLEET_BACKUP_KEY": base64.b64encode(b"0123456789abcdef0123456789abcdef").decode(),
    }
    env.update(overrides)
    return env


from loguru import logger as _test_logger  # noqa: E402
_test_logger.remove()
_test_logger.add(sys.stderr, level="WARNING")

__all__ = [name for name in list(globals()) if not name.startswith('__')]
