"""Yetki matrisinden üretilen testler: her korumalı uç ve her rol için beklenen sonucu uygulama kaydından hesaplar.

Elle yazılmış bir tablo yoktur: uç yetki bağımlılığı eklenirse veya matris değişirse testler otomatik kapsar.
"""
import re

import pytest
from fastapi.routing import APIRoute

from tests.support import *  # noqa: F401,F403  (önce: yol ayarını yapar)
from tests.support import _roster, _route_permission_calls
from core import permissions as perms

GUARDED_MODULES = (admin_router, modules_router, notif_router, users_router, vehicles_router, tenants_router2)


def _requirement(route):
    for call in _route_permission_calls(route.dependant):
        required = getattr(call, "required_permissions", None)
        if required:
            return required
    return None


def _cases():
    cases = []
    for module in GUARDED_MODULES:
        for route in module.router.routes:
            if not isinstance(route, APIRoute):
                continue
            required = _requirement(route)
            if not required:
                continue
            for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                cases.append(pytest.param(route, method, required, id=f"{method} {route.path}"))
    return cases


def _role_allowed(role, required):
    return any(perms.has_permission(role, permission) for permission in required)


@pytest.mark.parametrize("route,method,required", _cases())
def test_route_outcome_matches_the_permission_matrix_for_every_role(route, method, required):
    roster = _roster()
    path = re.sub(r"\{[^}]+\}", "1", route.path)
    for role in ("personel", "yetkili", "admin"):
        response = client.request(method, path, headers=roster[role])
        if response.status_code == 500 and "pg_dump bulunamadı" in response.text:
            pytest.skip("pg_dump yok: yedek ucu bu makinede çalıştırılamaz (CI/Docker'da çalışır)")
        if _role_allowed(role, required):
            assert response.status_code not in (401, 403), f"{role} izinli olmalı: {response.status_code}"
            assert response.status_code < 500, f"{role} için sunucu hatası: {response.text}"
        else:
            assert response.status_code == 403, f"{role} izinsiz olmalı: {response.status_code}"
