"""SQLite -> PostgreSQL veri taşıma aracının testleri (scripts/migrate_sqlite_to_postgres.py)."""
import importlib.util
import os
from datetime import datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError

from tests.support import *  # noqa: F401,F403
from tests.support import _run_migrate, models, pg_rows, pg_run, scratch_database

_spec = importlib.util.spec_from_file_location(
    "migrate_sqlite_to_postgres", os.path.join(ROOT_DIR, "scripts", "migrate_sqlite_to_postgres.py")
)
mover = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mover)

NOW = datetime(2026, 2, 1, 10, 30, 0, 123456)


def _make_sqlite_source(path, *, ignore_checks=False):
    engine = create_engine("sqlite:///" + path.as_posix())
    if ignore_checks:
        @event.listens_for(engine, "connect")
        def _relax(dbapi_connection, _record):
            dbapi_connection.execute("PRAGMA ignore_check_constraints=ON")

    models.Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(models.Tenant.__table__.insert(), [
            {"id": 1, "name": "Kaynak A", "slug": "kaynak-a", "plan": "pro", "is_active": True, "created_at": NOW},
            {"id": 2, "name": "Kaynak B", "slug": "kaynak-b", "plan": "basic", "is_active": False, "created_at": None},
        ])
        connection.execute(models.User.__table__.insert(), [
            {"tenant_id": 1, "username": "a_admin", "password_hash": "h", "full_name": "A Admin", "role": "admin",
             "is_active": True, "approval_status": "Approved", "phone": "5551110001",
             "created_at": "2026-01-01 00:00:00", "failed_login_attempts": 0, "locked_until": "",
             "email_verified": False},
        ] + ([{"tenant_id": 1, "username": "bozuk", "password_hash": "h", "full_name": "Bozuk", "role": "superuser",
               "is_active": True, "approval_status": "Approved", "phone": "", "created_at": "2026-01-01 00:00:00",
               "failed_login_attempts": 0, "locked_until": "", "email_verified": False}] if ignore_checks else []))
        connection.execute(models.DailyKmLog.__table__.insert(), [
            {"tenant_id": 1, "plate": "34 MIG 1", "date_str": "2026-02-01", "first_km": 10.5, "last_km": 25.25,
             "daily_km_diff": 14.75, "edit_count": 2, "first_editor": "", "last_editor": ""},
        ])
    engine.dispose()


def _counts(url):
    return {name: pg_rows(url, f'SELECT COUNT(*) FROM "{name}"')[0][0]
            for name in ("tenants", "users", "daily_km_logs")}


def test_copies_all_rows_with_matching_digests_and_keeps_datetimes_and_sequences(tmp_path, scratch_url):
    source = tmp_path / "eski.db"
    _make_sqlite_source(source)
    assert _run_migrate(scratch_url).returncode == 0

    report = mover.run(str(source), scratch_url)

    assert report["tenants"]["rows"] == 2 and report["users"]["rows"] == 1 and report["daily_km_logs"]["rows"] == 1
    assert _counts(scratch_url) == {"tenants": 2, "users": 1, "daily_km_logs": 1}
    # Tarih ve ondalık değerler birebir korunur (SQLite metninden PostgreSQL zaman damgasına)
    assert pg_rows(scratch_url, "SELECT created_at FROM tenants WHERE id = 1") == [(NOW,)]
    assert pg_rows(scratch_url, "SELECT last_km, daily_km_diff FROM daily_km_logs") == [(25.25, 14.75)]
    # Kimlik sayacı taşınan en büyük kimliğin ardından devam eder
    pg_run(scratch_url, "INSERT INTO tenants (name, slug, plan, is_active) VALUES ('Yeni', 'yeni', 'demo', true)")
    assert pg_rows(scratch_url, "SELECT id FROM tenants WHERE slug = 'yeni'") == [(3,)]


def test_refuses_a_target_that_already_contains_data(tmp_path, scratch_url):
    source = tmp_path / "eski.db"
    _make_sqlite_source(source)
    assert _run_migrate(scratch_url).returncode == 0
    pg_run(scratch_url, "INSERT INTO tenants (id, name, slug, plan, is_active) VALUES (9, 'Mevcut', 'mevcut', 'demo', true)")

    with pytest.raises(mover.MigrationRefused, match="boş değil"):
        mover.run(str(source), scratch_url)
    assert pg_rows(scratch_url, "SELECT slug FROM tenants") == [("mevcut",)]  # mevcut veri değişmedi


def test_refuses_a_target_that_was_not_migrated(tmp_path, scratch_url):
    source = tmp_path / "eski.db"
    _make_sqlite_source(source)  # hedefte migration çalıştırılmadı

    with pytest.raises(mover.MigrationRefused, match="migration ile oluşturulmamış"):
        mover.run(str(source), scratch_url)


def test_invalid_source_row_rolls_back_the_whole_transfer(tmp_path, scratch_url):
    source = tmp_path / "bozuk.db"
    _make_sqlite_source(source, ignore_checks=True)  # 'superuser' rolü kaynakta kabul edilir, hedefte reddedilir
    assert _run_migrate(scratch_url).returncode == 0

    with pytest.raises(IntegrityError):
        mover.run(str(source), scratch_url)
    assert _counts(scratch_url) == {"tenants": 0, "users": 0, "daily_km_logs": 0}  # kısmi yazım yok


def test_missing_source_file_is_refused(tmp_path, scratch_url):
    assert _run_migrate(scratch_url).returncode == 0
    with pytest.raises(mover.MigrationRefused, match="bulunamadı"):
        mover.run(str(tmp_path / "yok.db"), scratch_url)
