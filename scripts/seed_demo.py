"""Deneme filo projesini uygulamanın API'si üzerinden yükler (tekrar çalıştırılabilir, yinelemez).

Kullanım (API çalışırken):  python scripts/seed_demo.py [--base http://127.0.0.1:8000]
Gerekenler (.devdata/dev.env): ECOFLEET_PLATFORM_KEY (kurum açma), DENEME_PASSWORD (yönetici parolası).
Veri kaynağı: deneme-veri/deneme.json (scripts/generate_demo_data.py ile üretilir).
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_PATH = os.path.join(ROOT, "deneme-veri", "deneme.json")
CHUNK = 500


def load_data(path: str = DATA_PATH) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class UrlHttp:
    """Canlı API'ye HTTP çağrısı yapan küçük istemci (betik dışından da kullanılabilir)."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def request(self, method, path, body=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.status, _parse(resp.read()), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, _parse(exc.read()), dict(exc.headers)


def _parse(raw: bytes):
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode("utf-8", "replace")


def _total(headers: dict) -> int:
    """X-Total-Count başlığını (büyük/küçük harf fark etmeksizin) okur."""
    lowered = {str(key).lower(): value for key, value in headers.items()}
    return int(lowered.get("x-total-count", 0))


def _chunks(rows, size=CHUNK):
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


def run(http, data: dict, platform_key: str, admin_password: str) -> dict:
    """Kurumu (yoksa) açar, yöneticiyle girer, araçları ve tüm modül kayıtlarını yükler. Özet döndürür."""
    tenant = data["tenant"]
    exists_status, _, _ = http.request("GET", f"/api/tenants/resolve/{tenant['slug']}")
    created = exists_status != 200  # aktif kurum çözümlenebiliyorsa zaten açılmıştır
    if created:
        status, body, _ = http.request("POST", "/api/tenants/onboard", {
        "company_name": tenant["company_name"], "slug": tenant["slug"],
        "admin_username": tenant["admin_username"], "admin_email": tenant["admin_email"],
        "admin_phone": tenant["admin_phone"], "admin_password": admin_password,
            "admin_full_name": tenant["admin_full_name"],
        }, {"X-Platform-Key": platform_key})
        if status != 200:
            raise RuntimeError(f"Kurum açılamadı ({status}): {body}")

    status, body, _ = http.request("POST", "/api/auth/login", {
        "identifier": tenant["admin_username"], "password": admin_password, "tenant_slug": tenant["slug"],
    })
    if status != 200:
        raise RuntimeError(f"Yönetici girişi başarısız ({status}): {body}")
    auth = {"Authorization": f"Bearer {body['access_token']}"}

    for rows in _chunks(data["vehicles"]):
        status, body, _ = http.request("POST", "/api/vehicles/bulk-upsert", {"rows": rows}, auth)
        if status != 200:
            raise RuntimeError(f"Araç yüklenemedi ({status}): {body}")
    for module_key, rows in data["modules"].items():
        for chunk in _chunks(rows):
            status, body, _ = http.request("POST", "/api/modules/bulk-import", {"module_key": module_key, "rows": chunk}, auth)
            if status != 200:
                raise RuntimeError(f"{module_key} yüklenemedi ({status}): {body}")

    _, _, vehicle_headers = http.request("GET", "/api/vehicles?limit=1", None, auth)
    summary = {"tenant_created": created, "vehicles": _total(vehicle_headers), "modules": {}}
    for module_key in data["modules"]:
        _, _, headers = http.request("GET", f"/api/modules?module_key={module_key}&limit=1", None, auth)
        summary["modules"][module_key] = _total(headers)
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Deneme filo projesini yükler")
    parser.add_argument("--base", default="http://127.0.0.1:8000", help="API adresi")
    args = parser.parse_args(argv)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import dev_env

    env = dev_env.load_env()
    platform_key = os.getenv("ECOFLEET_PLATFORM_KEY") or env.get("ECOFLEET_PLATFORM_KEY", "")
    admin_password = os.getenv("DENEME_PASSWORD") or env.get("DENEME_PASSWORD", "")
    if not platform_key or not admin_password:
        print("ECOFLEET_PLATFORM_KEY ve DENEME_PASSWORD gerekli (.devdata/dev.env). Önce: python scripts/dev_env.py")
        return 2
    try:
        summary = run(UrlHttp(args.base), load_data(), platform_key, admin_password)
    except RuntimeError as exc:
        print(f"Deneme projesi yüklenemedi: {exc}")
        return 1
    print(f"Deneme projesi hazır. Araç: {summary['vehicles']} | Kurum yeni açıldı: {summary['tenant_created']}")
    for module_key, count in summary["modules"].items():
        print(f"  {module_key:14s} {count:>5d} kayıt")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
