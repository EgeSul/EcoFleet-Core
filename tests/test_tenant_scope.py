"""TenantScope birim testleri: kapsam sınırının her dalı (kurum kimliği, kurumsuz model, sütun sorgusu)."""
import pytest

from core.scope import TenantScope
from tests.support import (  # noqa: F401 (fixture'lar ve yol ayarı için)
    TestingSessionLocal,
    _relaxed_login_limits,
    _relaxed_session_limit,
    setup_clean_db,
)
from tests.support import models


def test_tenant_scope_requires_a_tenant_id():
    db = TestingSessionLocal()
    try:
        with pytest.raises(ValueError):
            TenantScope(db, 0)
    finally:
        db.close()


def test_tenant_scope_refuses_models_without_a_tenant_column():
    db = TestingSessionLocal()
    try:
        with pytest.raises(TypeError):
            TenantScope(db, 1).query(models.Tenant)  # kurumun kendisi tenant_id taşımaz
    finally:
        db.close()


def test_tenant_scope_filters_column_queries_by_owner_tenant():
    db = TestingSessionLocal()
    try:
        db.add(models.Vehicle(tenant_id=1, plate="34 SCP 1", plate_norm="34SCP1"))
        db.add(models.Vehicle(tenant_id=2, plate="06 SCP 2", plate_norm="06SCP2"))
        db.commit()
        plates = [row[0] for row in TenantScope(db, 1).query(models.Vehicle.plate).all()]
        assert plates == ["34 SCP 1"]
    finally:
        db.close()


def test_tenant_scope_returns_its_own_tenant_record():
    db = TestingSessionLocal()
    try:
        assert TenantScope(db, 2).tenant().slug == "firma_2"
        assert TenantScope(db, 999).tenant() is None
    finally:
        db.close()
