"""Uçtan uca testler için tek bir demo kurumu ve yönetici hesabı oluşturur (idempotent).

Kullanım (migration'dan sonra):
    python scripts/seed_e2e.py
Hesap bilgileri: E2E_USERNAME (varsayılan e2e_admin), E2E_PASSWORD (varsayılan E2eSifre2026).
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from core.security import hash_password  # noqa: E402
from database import SessionLocal  # noqa: E402
from services.tenant_service import TenantService  # noqa: E402

SLUG = "e2e"
USERNAME = os.getenv("E2E_USERNAME", "e2e_admin")
PASSWORD = os.getenv("E2E_PASSWORD", "E2eSifre2026")


def main() -> int:
    db = SessionLocal()
    try:
        if TenantService.get_by_slug(db, SLUG):
            print("E2E kurumu zaten var.")
            return 0
        TenantService.onboard_tenant(
            db=db,
            company_name="E2E Test Kurumu",
            slug=SLUG,
            admin_username=USERNAME,
            admin_email="e2e@example.com",
            admin_phone="",
            admin_password=PASSWORD,
            admin_full_name="E2E Yönetici",
            hash_password_fn=hash_password,
        )
        print("E2E kurumu oluşturuldu.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
