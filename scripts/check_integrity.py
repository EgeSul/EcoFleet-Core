"""Mevcut bir veritabanında Faz 3 bütünlük kurallarını ihlal eden kayıtları raporlar.

create_all yalnızca yeni tabloları oluşturur; mevcut tablolara yeni kısıt eklemez. Bu yüzden
eski bir kurulumu geçirmeden önce bu scripti çalıştırıp raporlanan ihlalleri temizleyin.

Kullanım:
    python scripts/check_integrity.py --url "sqlite:///C:/veri/ecofleet.db"
    python scripts/check_integrity.py          (DATABASE_URL ortam değişkeni kullanılır)

Çıkış kodu: ihlal yoksa 0, ihlal varsa 1, URL verilmemişse 2.
"""
import argparse
import os
import sys

from sqlalchemy import create_engine, text

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))
from models import APPROVAL_STATUSES, TENANT_PLANS, USER_ROLES  # noqa: E402

TENANT_SCOPED_TABLES = [
    "users", "vehicles", "daily_km_logs", "module_records", "fuel_records",
    "notifications", "audit_logs", "user_sessions", "user_invitations",
]


def _in_list(values):
    return ", ".join(f"'{v}'" for v in values)


CHECKS = [
    ("aynı kurumda aynı telefon (boş olmayan)",
     "SELECT COUNT(*) FROM (SELECT tenant_id, phone FROM users WHERE phone <> '' "
     "GROUP BY tenant_id, phone HAVING COUNT(*) > 1) d"),
    ("aynı plaka için aynı gün birden fazla KM kaydı",
     "SELECT COUNT(*) FROM (SELECT tenant_id, plate, date_str FROM daily_km_logs "
     "GROUP BY tenant_id, plate, date_str HAVING COUNT(*) > 1) d"),
    ("günlük KM: negatif değer, son KM < ilk KM veya edit_count < 1",
     "SELECT COUNT(*) FROM daily_km_logs WHERE first_km < 0 OR last_km < 0 OR daily_km_diff < 0 "
     "OR last_km < first_km OR edit_count < 1"),
    ("yakıt kaydında negatif değer",
     "SELECT COUNT(*) FROM fuel_records WHERE unit_price < 0 OR liters < 0 OR total_amount < 0 OR km < 0"),
    ("geçersiz kullanıcı rolü", f"SELECT COUNT(*) FROM users WHERE role NOT IN ({_in_list(USER_ROLES)})"),
    ("geçersiz onay durumu",
     f"SELECT COUNT(*) FROM users WHERE approval_status NOT IN ({_in_list(APPROVAL_STATUSES)})"),
    ("geçersiz kurum planı", f"SELECT COUNT(*) FROM tenants WHERE plan NOT IN ({_in_list(TENANT_PLANS)})"),
    ("kurumu uyuşmayan oturum",
     "SELECT COUNT(*) FROM user_sessions s LEFT JOIN users u ON u.id = s.user_id AND u.tenant_id = s.tenant_id "
     "WHERE u.id IS NULL"),
    ("bitiş zamanı oluşturma zamanından önce veya eşit",
     "SELECT COUNT(*) FROM user_sessions WHERE expires_at <= created_at"),
] + [
    (f"{table}: kurum alanı boş (NULL)", f"SELECT COUNT(*) FROM {table} WHERE tenant_id IS NULL")
    for table in TENANT_SCOPED_TABLES
]


def run_checks(engine):
    """Her kuralı ayrı bağlantıda çalıştırır. Dönüş: (etiket, ihlal_sayısı veya None, hata_mesajı)."""
    results = []
    for label, query in CHECKS:
        try:
            with engine.connect() as connection:
                count = connection.execute(text(query)).scalar() or 0
            results.append((label, int(count), None))
        except Exception as exc:  # tablo yoksa (eski şema) kural atlanır, ihlal sayılmaz
            results.append((label, None, str(exc).splitlines()[0][:120]))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description="EcoFleet veritabanı bütünlük kontrolü")
    parser.add_argument("--url", default=os.getenv("DATABASE_URL", ""), help="SQLAlchemy veritabanı URL'si")
    args = parser.parse_args(argv)
    if not args.url:
        print("Veritabanı URL'si gerekli: --url veya DATABASE_URL ortam değişkeni.")
        return 2

    engine = create_engine(args.url)
    violations = 0
    for label, count, error in run_checks(engine):
        if error is not None:
            print(f"[ATLANDI] {label}: {error}")
        elif count:
            violations += count
            print(f"[İHLAL]   {label}: {count} kayıt")
        else:
            print(f"[TAMAM]   {label}")
    print(f"\nToplam ihlal: {violations}")
    return 1 if violations else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Türkçe çıktı Windows konsolunda da yazılabilsin
    sys.exit(main())
