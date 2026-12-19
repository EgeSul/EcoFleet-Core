"""Test modülü (otomatik bölünmüş): test_infra."""
from pathlib import Path
from tests.support import *  # noqa: F401,F403


# 12. DAĞITIM DOSYALARI ÇALIŞMA ZAMANI PAKETLERİNİ İÇERİR
def test_deployment_files_include_runtime_packages():
    root = ROOT_DIR
    with open(os.path.join(root, "Dockerfile"), encoding="utf-8") as f:
        dockerfile = f.read()
    assert "COPY services ./services" in dockerfile
    assert "COPY core ./core" in dockerfile
    assert "COPY routers ./routers" in dockerfile
    assert "COPY scripts ./scripts" in dockerfile
    assert "COPY alembic ./alembic" in dockerfile
    assert "postgresql-client" in dockerfile  # pg_dump için
    assert "COPY EcoFleet.API ./EcoFleet.API" in dockerfile
    with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as f:
        requirements = f.read().lower()
    assert "argon2-cffi" in requirements


def test_production_settings_are_validated_and_block_unsafe_values():
    assert app_settings.runtime_errors(_production_env()) == []
    assert app_settings.runtime_errors({"ECOFLEET_ENV": "development"}) == []
    assert any("DATABASE_URL" in e for e in app_settings.runtime_errors(_production_env(DATABASE_URL="sqlite:///x.db")))
    assert any("CORS" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_CORS_ORIGINS="http://filo")))
    assert any("SECRET" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_SECRET_KEY="change-me")))
    assert any("BACKUP_KEY" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_BACKUP_KEY="kisa")))
    assert any("PUBLIC_URL" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_PUBLIC_URL="http://x")))
    assert any("PLATFORM" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_PLATFORM_KEY="kisa")))
    assert any("ECOFLEET_ENV" in e for e in app_settings.runtime_errors({"ECOFLEET_ENV": "prod"}))
    # Staging de üretimle aynı kurallara tabidir
    assert app_settings.runtime_errors(_production_env(ECOFLEET_ENV="staging")) == []
    assert app_settings.runtime_errors(_production_env(ECOFLEET_ENV="staging", DATABASE_URL="sqlite:///x.db"))


def test_api_documentation_is_closed_outside_development():
    assert app_settings.openapi_kwargs("production") == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert app_settings.openapi_kwargs("staging")["docs_url"] is None
    assert app_settings.openapi_kwargs("development") == {}


def test_every_response_carries_security_headers_and_request_id():
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert len(response.headers["X-Request-ID"]) == 32  # gelen kimlik yoksa üretilir

    echoed = client.get("/health", headers={"X-Request-ID": "istek-kimligi-12345"})
    assert echoed.headers["X-Request-ID"] == "istek-kimligi-12345"
    # Geçersiz (ör. enjeksiyon içeren) kimlik kabul edilmez; yenisi üretilir
    replaced = client.get("/health", headers={"X-Request-ID": "kotu kimlik<script>"})
    assert replaced.headers["X-Request-ID"] != "kotu kimlik<script>"
    assert len(replaced.headers["X-Request-ID"]) == 32


def test_readiness_is_200_when_database_is_reachable_and_503_otherwise(monkeypatch):
    assert client.get("/ready").status_code == 200

    class BrokenEngine:
        def connect(self):
            raise RuntimeError("bağlantı yok")

    monkeypatch.setattr(main, "engine", BrokenEngine())
    response = client.get("/ready")
    assert response.status_code == 503
    assert "bağlantı" not in response.text  # iç hata ayrıntısı sızmaz


def test_metrics_render_counters_and_histogram_and_require_token_when_configured(monkeypatch):
    client.get("/health")
    text = client.get("/metrics").text
    assert 'ecofleet_http_requests_total{method="GET",status="200"}' in text
    assert "ecofleet_http_request_duration_seconds_bucket{le=\"+Inf\"}" in text

    monkeypatch.setattr(app_config, "ECOFLEET_METRICS_TOKEN", "metrik-belirteci-1234567890")
    assert client.get("/metrics").status_code == 403
    assert client.get("/metrics", headers={"X-Metrics-Token": "yanlis"}).status_code == 403
    ok = client.get("/metrics", headers={"X-Metrics-Token": "metrik-belirteci-1234567890"})
    assert ok.status_code == 200


def test_http_metrics_unit_rendering_is_cumulative_and_low_cardinality():
    metrics = HttpMetrics()
    metrics.observe("GET", 200, 0.02)
    metrics.observe("PATCH-BILINMEYEN", 500, 3.0)  # bilinmeyen yöntem "OTHER"a indirgenir
    text = metrics.render()
    assert 'ecofleet_http_requests_total{method="GET",status="200"} 1' in text
    assert 'ecofleet_http_requests_total{method="OTHER",status="500"} 1' in text
    assert 'ecofleet_http_request_duration_seconds_bucket{le="0.025"} 1' in text
    assert 'ecofleet_http_request_duration_seconds_bucket{le="5.0"} 2' in text
    assert "PATCH-BILINMEYEN" not in text


def test_container_and_compose_hardening_is_declared():
    root = ROOT_DIR
    dockerfile = Path(os.path.join(root, "Dockerfile")).read_text(encoding="utf-8")
    assert "USER ecofleet" in dockerfile
    healthcheck = [line for line in dockerfile.splitlines() if "HEALTHCHECK" in line or "CMD curl" in line]
    assert any("/ready" in line for line in healthcheck)
    cmd_line = [line for line in dockerfile.splitlines() if line.startswith("CMD")][0]
    assert "uvicorn" in cmd_line and "migrate" not in cmd_line  # migration ayrı servis

    compose = yaml.safe_load(open(os.path.join(root, "docker-compose.yml"), encoding="utf-8"))
    services = compose["services"]
    assert {"migrate", "api", "ui", "postgres"} <= set(services)
    assert services["api"]["read_only"] is True
    assert services["api"]["cap_drop"] == ["ALL"]
    assert services["api"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert services["migrate"]["command"] == ["python", "scripts/migrate.py"]
    assert "443:8443" in services["ui"]["ports"]
    assert not any(str(port).startswith("5432") for port in services["postgres"].get("ports", []))
    assert ":?" in services["api"]["environment"]["ECOFLEET_SECRET_KEY"]  # sır tanımsızsa başlamaz
    assert ":?" in services["api"]["environment"]["ECOFLEET_BACKUP_KEY"]


def test_nginx_terminates_tls_and_hides_docs_and_internal_endpoints():
    root = ROOT_DIR
    nginx = Path(os.path.join(root, "EcoFleet.UI", "nginx.conf")).read_text(encoding="utf-8")
    assert "ssl_certificate /etc/nginx/certs/fullchain.pem" in nginx
    assert "Strict-Transport-Security" in nginx
    assert "Content-Security-Policy" in nginx
    assert "return 404" in nginx and "docs" in nginx  # üretimde belge kapalı
    internal = nginx[nginx.index("location ~ ^/(health|ready|metrics)$"):]
    assert "deny all;" in internal.split("}")[0]
    assert "server_tokens off;" in nginx


def test_ci_pipeline_declares_required_quality_gates():
    root = ROOT_DIR
    workflow = yaml.safe_load(open(os.path.join(root, ".github", "workflows", "ci.yml"), encoding="utf-8"))
    jobs = workflow["jobs"]
    assert {"lint-and-test", "postgres-migrations", "security", "image", "deploy"} <= set(jobs)
    security_steps = " ".join(str(step) for step in jobs["security"]["steps"])
    assert "gitleaks" in security_steps and "pip-audit" in security_steps
    assert "trivy-action" in " ".join(str(step) for step in jobs["image"]["steps"])
    assert jobs["deploy"]["environment"] == "production"
    assert "migrate.py --check" in " ".join(str(step) for step in jobs["postgres-migrations"]["steps"])


def test_environment_template_contains_no_real_secrets():
    root = ROOT_DIR
    lines = Path(os.path.join(root, ".env.example")).read_text(encoding="utf-8").splitlines()
    values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    assert values["ECOFLEET_ENV"] == "production"
    assert values["ECOFLEET_SECRET_KEY"].startswith("change-")
    assert values["POSTGRES_PASSWORD"].startswith("change-")
    assert values["ECOFLEET_BACKUP_KEY"] == ""  # gerçek anahtar şablonda yok
