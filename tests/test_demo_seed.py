"""Deneme filo projesi yükleyicisi: 50 araç, tüm modüller, tekrar çalıştırılabilirlik ve kiracı izolasyonu."""
import importlib.util
import os
import secrets

from core import config as app_config
from tests.support import *  # noqa: F401,F403
from tests.support import PLATFORM_KEY, client, login_as

_spec = importlib.util.spec_from_file_location("seed_demo", os.path.join(ROOT_DIR, "scripts", "seed_demo.py"))
seed_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_demo)

# Test anında üretilir; kodda sabit parola bulunmaz. Harf + rakam içerir (parola politikası).
DENEME_PASSWORD = "Deneme-" + secrets.token_urlsafe(10) + "2026"


class _TestHttp:
    """Uygulamanın test istemcisini seed betiğinin HTTP arayüzüne uyarlar."""

    def request(self, method, path, body=None, headers=None):
        response = client.request(method, path, json=body, headers=headers)
        try:
            parsed = response.json()
        except ValueError:
            parsed = response.text
        return response.status_code, parsed, dict(response.headers)


def test_demo_project_loads_50_vehicles_and_every_module_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)
    data = seed_demo.load_data()

    first = seed_demo.run(_TestHttp(), data, PLATFORM_KEY, DENEME_PASSWORD)
    assert first["tenant_created"] is True
    assert first["vehicles"] == 50
    assert set(first["modules"]) == set(data["modules"])
    assert all(count > 0 for count in first["modules"].values()), first["modules"]

    second = seed_demo.run(_TestHttp(), data, PLATFORM_KEY, DENEME_PASSWORD)
    assert second["tenant_created"] is False
    assert second["vehicles"] == 50
    assert second["modules"] == first["modules"]  # tekrar çalıştırma hiçbir kaydı çoğaltmaz


def test_demo_data_is_invisible_to_other_tenants(monkeypatch):
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)
    seed_demo.run(_TestHttp(), seed_demo.load_data(), PLATFORM_KEY, DENEME_PASSWORD)
    _, headers_a = login_as("admin_a")
    assert client.get("/api/vehicles", headers=headers_a).json() == []  # Firma A deneme projesini göremez
    assert client.get("/api/modules?module_key=purchases", headers=headers_a).json()["purchases"] == []


def test_generated_demo_file_matches_its_generator_contract():
    data = seed_demo.load_data()
    assert len(data["vehicles"]) == 50
    plates = [v["plate"] for v in data["vehicles"]]
    assert len(set(plates)) == 50  # plakalar benzersiz
    assert {"faults", "fuel", "inspection", "accidents", "maintenance", "tires_battery",
            "insurance", "assignments", "usage", "purchases"} <= set(data["modules"])
