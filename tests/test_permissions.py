import shutil
"""Test modülü (otomatik bölünmüş): test_permissions."""
from tests.support import *  # noqa: F401,F403


def test_vehicle_permission_matrix():
    r = _roster()
    assert client.get("/api/vehicles", headers=r["personel"]).status_code == 200
    assert client.get("/api/vehicles", headers=r["yetkili"]).status_code == 200

    # Yeni araç kartı: yalnızca yetkili ve admin
    assert client.post("/api/vehicles/save", json={"plate": "34 N 1"}, headers=r["personel"]).status_code == 403
    assert client.post("/api/vehicles/save", json={"plate": "34 N 2"}, headers=r["yetkili"]).status_code == 200
    assert client.post("/api/vehicles/save", json={"plate": "34 N 3"}, headers=r["admin"]).status_code == 200

    # Zimmetli araçta izinli alan: personel de yapabilir
    assert client.post("/api/vehicles/save", json={"id": r["own"], "km": "300"}, headers=r["personel"]).status_code == 200
    # Zimmetli olmayan araç: personel yapamaz
    assert client.post("/api/vehicles/save", json={"id": r["other"], "km": "5"}, headers=r["personel"]).status_code == 403
    assert client.post("/api/vehicles/save", json={"id": r["other"], "plate": "34 RS 2", "km": "6"}, headers=r["yetkili"]).status_code == 200

    # Silme: yalnızca yetkili ve admin
    d1 = client.post("/api/vehicles/save", json={"plate": "34 D 1"}, headers=r["admin"]).json()["vehicle"]["id"]
    d2 = client.post("/api/vehicles/save", json={"plate": "34 D 2"}, headers=r["admin"]).json()["vehicle"]["id"]
    d3 = client.post("/api/vehicles/save", json={"plate": "34 D 3"}, headers=r["admin"]).json()["vehicle"]["id"]
    assert client.delete(f"/api/vehicles/{d1}", params={"confirm_plate": "34D1"}, headers=r["personel"]).status_code == 403
    assert client.delete(f"/api/vehicles/{d2}", params={"confirm_plate": "34D2"}, headers=r["yetkili"]).status_code == 200
    assert client.delete(f"/api/vehicles/{d3}", params={"confirm_plate": "34D3"}, headers=r["admin"]).status_code == 200

    # Toplu içe aktarma: yalnızca yetkili ve admin
    assert client.post("/api/vehicles/bulk-upsert", json={"rows": [{"plate": "34 B 9"}]},
                       headers=r["personel"]).status_code == 403
    assert client.post("/api/vehicles/bulk-upsert", json={"rows": [{"plate": "34 B 1"}]},
                       headers=r["yetkili"]).status_code == 200


def test_personnel_field_level_rule_ignores_non_field_changes():
    r = _roster()
    # 'brand' personelin izinli alanları arasında değil: değişiklik yok sayılır
    client.post("/api/vehicles/save", json={"id": r["own"], "brand": "Degisti", "km": "410"}, headers=r["personel"])
    vehicle = [v for v in client.get("/api/vehicles", headers=r["admin"]).json() if v["id"] == r["own"]][0]
    assert vehicle["brand"] == "Eski"
    assert vehicle["km"] == "410"


def test_module_permission_matrix(monkeypatch):
    r = _roster()
    record = {"Plaka": "34 RS 1", "Durum": "Arızalı", "Açıklama": "Test"}
    assert client.post("/api/modules/create", json={"module_key": "faults", "record": record}, headers=r["personel"]).status_code == 200
    other_record = {"Plaka": "34 RS 1", "Durum": "Arızalı", "Açıklama": "Yetkili kaydı"}
    assert client.post("/api/modules/create", json={"module_key": "faults", "record": other_record}, headers=r["yetkili"]).status_code == 200
    assert client.get("/api/modules", headers=r["personel"]).status_code == 200

    bulk = {"module_key": "faults", "rows": [{"Plaka": "34 RS 1", "Durum": "Arızalı"}]}
    assert client.post("/api/modules/bulk-import", json=bulk, headers=r["personel"]).status_code == 403
    assert client.post("/api/modules/bulk-import", json=bulk, headers=r["yetkili"]).status_code == 200

    faults = client.get("/api/modules", headers=r["admin"]).json()["faults"]
    ids = [f["id"] for f in faults]
    assert client.delete(f"/api/modules/{ids[0]}", headers=r["personel"]).status_code == 403
    assert client.delete(f"/api/modules/{ids[0]}", headers=r["yetkili"]).status_code == 200


def test_notification_user_and_audit_permission_matrix(tmp_path, monkeypatch):
    monkeypatch.setattr(admin_router, "BACKUP_DIR", str(tmp_path))
    # Bu test izin matrisini sınar; kota (Faz 4) ayrıca test edilir
    monkeypatch.setitem(plans.PLAN_LIMITS, "demo", {"users": 50, "vehicles": 50})
    r = _roster()
    assert client.get("/api/notifications", headers=r["personel"]).status_code == 403
    assert client.get("/api/notifications", headers=r["yetkili"]).status_code == 200

    assert client.get("/api/users", headers=r["personel"]).status_code == 403
    assert client.get("/api/users", headers=r["yetkili"]).status_code == 200

    def create(headers, username, role):
        return _create_direct(headers, username=username, full_name=username.title(), confirm_full_name=username.title(), role=role)

    assert create(r["personel"], "mat_p1", "personel").status_code == 403
    assert create(r["yetkili"], "mat_y1", "personel").status_code == 200
    # Yetkili admin rolü atayamaz (user:assign_admin yalnızca admin'de)
    assert create(r["yetkili"], "mat_y2", "admin").status_code == 403
    assert create(r["admin"], "mat_a1", "admin").status_code == 200

    invite = {"email": "mat@firma-a.com", "full_name": "Mat Davet", "role": "personel"}
    assert client.post("/api/users/invitations", json=invite, headers=r["personel"]).status_code == 403
    assert client.post("/api/users/invitations", json={**invite, "email": "mat2@firma-a.com"},
                       headers=r["yetkili"]).status_code == 200

    # Personel başkasının hesabını askıya alamaz
    assert client.post(f"/api/users/{r['yetkili_id']}/status", headers=r["personel"],
                       json={"action": "suspend", "confirm_full_name": "Yetkili M"}).status_code == 403

    assert client.get("/api/logs/audit", headers=r["personel"]).status_code == 403
    assert client.get("/api/logs/audit", headers=r["yetkili"]).status_code == 403
    assert client.get("/api/logs/audit", headers=r["admin"]).status_code == 200

    assert client.post("/api/admin/backup-database", headers=r["yetkili"]).status_code == 403  # yetki kontrolü pg_dump gerektirmez
    assert client.get("/api/tenant/backup", headers=r["yetkili"]).status_code == 403
    assert client.get("/api/tenant/backup", headers=r["admin"]).status_code == 200
    assert client.post("/api/tenant/restore", json={"checksum": "x", "data": {}, "confirm": False},
                       headers=r["yetkili"]).status_code == 403
    assert client.post("/api/tenant/restore", json={"checksum": "x", "data": {}, "confirm": False},
                       headers=r["admin"]).status_code == 400


def test_read_only_endpoints_are_open_to_every_role():
    r = _roster()
    for role in ("personel", "yetkili", "admin"):
        assert client.get("/api/daily-km", headers=r[role]).status_code == 200
        assert client.get("/api/tenants/current", headers=r[role]).status_code == 200


def test_every_route_is_guarded_by_a_permission_or_explicitly_public():
    modules = [admin_router, auth_router_module(), modules_router, notif_router, tenants_router2, users_router, vehicles_router]
    unguarded = []
    seen_public = set()
    for module in modules:
        for route in module.router.routes:
            if not isinstance(route, APIRoute):
                continue
            name = route.endpoint.__name__
            calls = list(_route_permission_calls(route.dependant))
            has_permission_guard = any(getattr(c, "required_permissions", None) for c in calls)
            if name in PUBLIC_ENDPOINTS:
                seen_public.add(name)
                continue
            if name in SELF_SERVICE_ENDPOINTS:
                continue
            if not has_permission_guard:
                unguarded.append(f"{module.__name__}.{name} {sorted(route.methods)} {route.path}")
    assert unguarded == [], f"İzinsiz uç(lar): {unguarded}"
    assert seen_public == PUBLIC_ENDPOINTS, f"Kamuya açık listesi güncel değil: {PUBLIC_ENDPOINTS - seen_public}"


def test_permission_matrix_document_matches_code():
    root = ROOT_DIR
    with open(os.path.join(root, "docs", "YETKI_MATRISI.md"), encoding="utf-8") as handle:
        documented = handle.read().replace("\r\n", "\n")
    assert documented == perms.render_matrix_markdown(), "docs/YETKI_MATRISI.md kodla uyuşmuyor; yeniden üretin."


@pytest.mark.skipif(shutil.which("pg_dump") is None, reason="pg_dump yok (CI/Docker test imajında çalışır)")
def test_admin_can_create_a_backup_while_yetkili_cannot(tmp_path, monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_DIR", str(tmp_path / "yedek"))
    r = _roster()
    assert client.post("/api/admin/backup-database", headers=r["yetkili"]).status_code == 403
    assert client.post("/api/admin/backup-database", headers=r["admin"]).status_code == 200
