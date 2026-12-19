"""Test modülü (otomatik bölünmüş): test_tenant_isolation."""
from tests.support import *  # noqa: F401,F403


# 2. ÇAPRAZ KİRACI ARAÇ İZOLASYONU + BİLEŞİK BENZERSİZLİK TESTİ
def test_cross_tenant_vehicle_isolation_and_composite_uniqueness():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    # Firma A araç ekler
    r_a = client.post("/api/vehicles/save", json={"plate": "34 ABC 123", "km": "10000"}, headers=headers_a)
    assert r_a.status_code == 200, r_a.text
    vehicle_a_id = r_a.json()["vehicle"]["id"]

    # Firma A aynı plakayı ikinci kez ekleyemez
    dup_a = client.post("/api/vehicles/save", json={"plate": "34 ABC 123"}, headers=headers_a)
    assert dup_a.status_code == 400

    # Firma B AYNI PLAKAYI kendi şirketine ekleyebilmeli (Composite Uniqueness)
    r_b = client.post("/api/vehicles/save", json={"plate": "34 ABC 123", "km": "500"}, headers=headers_b)
    assert r_b.status_code == 200, r_b.text
    vehicle_b_id = r_b.json()["vehicle"]["id"]
    assert vehicle_a_id != vehicle_b_id

    # Firma A sadece kendi aracını görür
    list_a = client.get("/api/vehicles", headers=headers_a).json()
    assert len(list_a) == 1 and list_a[0]["id"] == vehicle_a_id

    # Firma B, Firma A'nın aracını ID vererek güncelleyemez veya silemez (404 dönmeli)
    hack_update = client.post(
        "/api/vehicles/save",
        json={"id": vehicle_a_id, "plate": "34 ABC 123", "km": "999999"},
        headers=headers_b,
    )
    assert hack_update.status_code == 404

    hack_delete = client.delete(
        f"/api/vehicles/{vehicle_a_id}",
        params={"confirm_plate": "34ABC123"},
        headers=headers_b,
    )
    assert hack_delete.status_code == 404


# 3. MODÜL, BİLDİRİM VE AUDIT İZOLASYONU TESTİ
def test_cross_tenant_modules_notifications_and_audit():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    # Firma A arıza kaydı açar
    create_mod = client.post(
        "/api/modules/create",
        json={"module_key": "faults", "record": {"Plaka": "34 ABC 123", "Durum": "Arızalı", "Açıklama": "Fren"}},
        headers=headers_a,
    )
    assert create_mod.status_code == 200, create_mod.text

    mods_a = client.get("/api/modules", headers=headers_a).json()["faults"]
    assert len(mods_a) == 1
    mod_a_id = mods_a[0]["id"]

    # Firma B bu arıza kaydını göremez ve silemez
    mods_b = client.get("/api/modules", headers=headers_b).json()["faults"]
    assert len(mods_b) == 0
    assert client.delete(f"/api/modules/{mod_a_id}", headers=headers_b).status_code == 404

    # Bildirimler izole olmalı
    notifs_a = client.get("/api/notifications", headers=headers_a).json()
    notifs_b = client.get("/api/notifications", headers=headers_b).json()
    assert len(notifs_a) >= 1
    assert len(notifs_b) == 0

    # Audit logları izole olmalı (Firma B, Firma A'nın logunu görmemeli)
    audits_b = client.get("/api/logs/audit", headers=headers_b).json()
    assert all("admin_a" not in str(a.get("details", "")) for a in audits_b)


@pytest.mark.parametrize(
    "method,path_tpl,body,params",
    [
        ("POST", "/api/vehicles/save", {"id": "{vehicle}", "plate": "34 MTX 001", "km": "1"}, None),
        ("DELETE", "/api/vehicles/{vehicle}", None, {"confirm_plate": "34MTX001"}),
        ("DELETE", "/api/modules/{module}", None, None),
        ("POST", "/api/notifications/{notification}/toggle-read", None, None),
        ("POST", "/api/users/{user}/approve-or-role",
         {"confirm_full_name": "Ali A", "target_role": "personel", "approve": False}, None),
    ],
)
def test_cross_tenant_resource_matrix(method, path_tpl, body, params):
    ids = _tenant_a_resources()
    _, headers_b = login_as("admin_b")
    _, headers_a = login_as("admin_a")

    path = path_tpl.format(**ids)
    if body is not None:
        body = {k: (ids[v[1:-1]] if isinstance(v, str) and v.startswith("{") else v) for k, v in body.items()}
    resp = client.request(method, path, json=body, params=params, headers=headers_b)
    assert resp.status_code == 404, f"{method} {path} -> {resp.status_code} {resp.text}"

    # Firma B'nin denemesi Firma A'nın kaynağını değiştirmemeli
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 1
    assert len(client.get("/api/modules", headers=headers_a).json()["faults"]) == 1
    assert client.get("/api/notifications", headers=headers_a).json()[0]["id"] == ids["notification"]


# 14. İSTEK GÖVDESİNDEKİ tenant_id YOK SAYILIR (kurum yalnızca token'dan)
def test_request_body_tenant_id_is_ignored():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    r = client.post("/api/vehicles/save", json={"plate": "34 TID 999", "tenant_id": 2}, headers=headers_a)
    assert r.status_code == 200, r.text
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 1
    assert len(client.get("/api/vehicles", headers=headers_b).json()) == 0

    created = _create_direct(headers_a, username="gizli_kullanici", tenant_id=2)
    assert created.status_code == 200, created.text
    assert all(u["username"] != "gizli_kullanici" for u in client.get("/api/users", headers=headers_b).json())


# 15. TOKEN KURUMU ile İSTEK ADRESİ (x-tenant-slug) UYUŞMALI
def test_token_must_match_requested_tenant_slug():
    _, headers_a = login_as("admin_a")

    ok = client.get("/api/tenants/current", headers={**headers_a, "x-tenant-slug": "firma_1"})
    assert ok.status_code == 200 and ok.json()["slug"] == "firma_1"

    mismatch = client.get("/api/tenants/current", headers={**headers_a, "x-tenant-slug": "firma_2"})
    assert mismatch.status_code == 403


def test_routers_never_query_outside_tenant_scope():
    root = ROOT_DIR
    offenders = []
    for path in glob.glob(os.path.join(root, "routers", "*.py")):
        if os.path.basename(path) in PLATFORM_FILES:
            continue
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if fn.name in PRE_AUTH_FUNCTIONS:
                continue
            for node in ast.walk(fn):
                if (isinstance(node, ast.Attribute) and node.attr == "query"
                        and isinstance(node.value, ast.Name) and node.value.id == "db"):
                    offenders.append(f"{os.path.basename(path)}:{fn.name}")
    assert offenders == [], f"Tenant kapsamı dışı db.query kullanımı: {offenders}"


def test_routers_do_not_read_tenant_id_from_payload():
    root = ROOT_DIR
    pattern = re.compile(r'(data|payload|body)\.tenant_id|(payload|data)\.get\(\s*["\']tenant_id')
    offenders = []
    for path in glob.glob(os.path.join(root, "routers", "*.py")):
        with open(path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                if pattern.search(line):
                    offenders.append(f"{os.path.basename(path)}:{lineno}")
    assert offenders == [], f"İstek gövdesinden tenant_id okunuyor: {offenders}"
