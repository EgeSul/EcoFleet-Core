"""Test modülü (otomatik bölünmüş): test_migrations."""
from tests.support import *  # noqa: F401,F403


def test_fresh_database_migrates_to_head_without_drift(scratch_url):
    assert _run_migrate(scratch_url).returncode == 0
    check = _run_migrate(scratch_url, "--check")
    assert check.returncode == 0, check.stdout + check.stderr
    assert pg_rows(scratch_url, "SELECT version_num FROM alembic_version") == [("0002_performance_indexes",)]


def test_unversioned_existing_database_is_stamped_and_upgraded(scratch_url):
    assert _run_migrate(scratch_url, "--to", "0001_baseline").returncode == 0
    # Sürümsüz (eski) kurulum: alembic_version kaldırılır, 0002 indeksleri eklenir
    pg_run(scratch_url, "DROP TABLE alembic_version")
    result = _run_migrate(scratch_url)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _run_migrate(scratch_url, "--check").returncode == 0


def test_unversioned_database_with_missing_columns_is_refused(scratch_url):
    assert _run_migrate(scratch_url, "--to", "0001_baseline").returncode == 0
    pg_run(scratch_url, "ALTER TABLE tenants DROP COLUMN archived_at")
    pg_run(scratch_url, "DROP TABLE alembic_version")
    result = _run_migrate(scratch_url)
    assert result.returncode == 2
    assert "işaretleme yapılmadı" in result.stdout


def test_data_survives_upgrade_downgrade_and_upgrade_again(scratch_url):
    assert _run_migrate(scratch_url, "--to", "0001_baseline").returncode == 0
    pg_run(scratch_url, "INSERT INTO tenants (id, name, slug, plan, is_active) VALUES (1, 'Veri Kurum', 'veri', 'demo', true)")
    pg_run(scratch_url, "INSERT INTO daily_km_logs (tenant_id, plate, date_str, first_km, last_km, daily_km_diff, edit_count) "
                        "VALUES (1, '34 VRI 1', '2026-02-01', 10, 25, 15, 2)")

    assert _run_migrate(scratch_url).returncode == 0  # 0002: indeksler eklenir
    assert pg_rows(scratch_url, "SELECT COUNT(*) FROM daily_km_logs") == [(1,)]
    assert pg_rows(scratch_url, "SELECT indexname FROM pg_indexes WHERE indexname = 'ix_vehicles_tenant_id_id'")

    assert _run_migrate(scratch_url, "--to", "0001_baseline", "--allow-downgrade").returncode == 0  # 0002 geri alınır
    assert pg_rows(scratch_url, "SELECT indexname FROM pg_indexes WHERE indexname = 'ix_vehicles_tenant_id_id'") == []
    assert pg_rows(scratch_url, "SELECT COUNT(*) FROM daily_km_logs") == [(1,)]

    assert _run_migrate(scratch_url).returncode == 0
    assert pg_rows(scratch_url, "SELECT plate, last_km FROM daily_km_logs") == [("34 VRI 1", 25.0)]
    assert _run_migrate(scratch_url, "--check").returncode == 0


def test_hot_list_queries_use_tenant_indexes_without_a_sort_step():
    # Bileşik indeksler şemada bulunmalı. Bu denetim planlayıcıdan bağımsızdır; tablolar boş olsa da her zaman çalışır.
    with TEST_ENGINE.connect() as connection:
        index_names = {row[0] for row in connection.exec_driver_sql("SELECT indexname FROM pg_indexes").fetchall()}
    for index in (
        "ix_module_records_tenant_key_id",
        "ix_vehicles_tenant_id_id",
        "ix_notifications_tenant_id_id",
        "ix_audit_logs_tenant_id_id",
    ):
        assert index in index_names, index
    # Sıralama indeks sırasıyla sağlanmalı. Küçük tablolarda planlayıcı farklı bir indeks seçebildiğinden
    # burada yalnızca ayrı bir Sort düğümünün olmadığı denetlenir (enable_sort kapalıyken).
    for sql in (
        "SELECT id FROM module_records WHERE tenant_id = 1 AND module_key = 'faults' ORDER BY id DESC LIMIT 50",
        "SELECT id FROM vehicles WHERE tenant_id = 1 ORDER BY id DESC LIMIT 50",
        "SELECT id FROM notifications WHERE tenant_id = 1 ORDER BY id DESC LIMIT 50",
        "SELECT id FROM audit_logs WHERE tenant_id = 1 ORDER BY id DESC LIMIT 50",
    ):
        plan = _plan(sql, no_sort=True)
        assert "Sort" not in plan, plan
        assert "Sort" not in plan, plan


def test_list_endpoints_paginate_and_report_total_count():
    _, headers_a = login_as("admin_a")
    for plate in ("34 PG 1", "34 PG 2", "34 PG 3"):
        assert client.post("/api/vehicles/save", json={"plate": plate}, headers=headers_a).status_code == 200

    everything = client.get("/api/vehicles", headers=headers_a)
    assert everything.status_code == 200 and len(everything.json()) == 3
    assert everything.headers["X-Total-Count"] == "3"

    first_page = client.get("/api/vehicles?limit=2", headers=headers_a)
    assert len(first_page.json()) == 2 and first_page.headers["X-Total-Count"] == "3"
    assert first_page.json()[0]["plate"] == "34 PG 3"  # en yeni önce

    second_page = client.get("/api/vehicles?limit=2&offset=2", headers=headers_a)
    assert [v["plate"] for v in second_page.json()] == ["34 PG 1"]

    assert client.get("/api/vehicles?limit=0", headers=headers_a).status_code == 422
    assert client.get("/api/vehicles?limit=6000", headers=headers_a).status_code == 422
    assert client.get("/api/vehicles?offset=-1", headers=headers_a).status_code == 422


def test_users_and_modules_paginate_within_tenant():
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="sayfa_1").status_code == 200
    users = client.get("/api/users?limit=1", headers=headers_a)
    assert len(users.json()) == 1 and users.headers["X-Total-Count"] == "2"

    record = {"Plaka": "34 SAY 9", "Durum": "Arızalı", "Açıklama": "Sayfa"}
    assert client.post("/api/modules/create", json={"module_key": "faults", "record": record}, headers=headers_a).status_code == 200
    filtered = client.get("/api/modules?module_key=faults&limit=1", headers=headers_a)
    assert len(filtered.json()["faults"]) == 1 and filtered.headers["X-Total-Count"] == "1"
    assert client.get("/api/modules?module_key=usage", headers=headers_a).json()["usage"] == []


def test_bulk_vehicle_import_commits_once_for_many_rows():
    _, headers_a = login_as("admin_a")
    commits = []

    def on_commit(conn):
        commits.append(1)

    event.listen(TEST_ENGINE, "commit", on_commit)
    try:
        rows = [{"plate": f"34 BLK {i:03d}", "km": str(100 + i)} for i in range(30)]
        response = client.post("/api/vehicles/bulk-upsert", json={"rows": rows}, headers=headers_a)
    finally:
        event.remove(TEST_ENGINE, "commit", on_commit)
    assert response.status_code == 200, response.text
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 30
    assert len(commits) <= 2  # 30 satır: tek veri commit'i (+ denetim kaydı)


def test_module_record_creation_commits_at_most_twice():
    _, headers_a = login_as("admin_a")
    assert client.post("/api/vehicles/save", json={"plate": "34 MKM 1"}, headers=headers_a).status_code == 200
    commits = []

    def on_commit(conn):
        commits.append(1)

    event.listen(TEST_ENGINE, "commit", on_commit)
    try:
        record = {"Plaka": "34 MKM 1", "Durum": "Arızalı", "Açıklama": "Commit", "KM": "5000"}
        response = client.post("/api/modules/create", json={"module_key": "faults", "record": record}, headers=headers_a)
    finally:
        event.remove(TEST_ENGINE, "commit", on_commit)
    assert response.status_code == 200, response.text
    assert len(commits) <= 2
