"""Geri yükleme provası: en son yedeği geçici bir yere açıp doğrular. Üretim veritabanına dokunmaz.

Kullanım:
    python scripts/restore_drill.py
    ECOFLEET_DRILL_DATABASE_URL=postgresql://... python scripts/restore_drill.py   (PostgreSQL yedeği için boş veritabanı)

Çıkış kodu: 0 başarılı, 1 başarısız.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from core.backup import run_restore_drill  # noqa: E402
from core.config import BACKUP_DIR  # noqa: E402


def main() -> int:
    report = run_restore_drill(BACKUP_DIR, os.getenv("ECOFLEET_DRILL_DATABASE_URL", "").strip())
    if report["ok"]:
        print(f"Prova başarılı: {report['file']} ({report.get('tables', '?')} tablo, {report.get('rows', '?')} satır)")
        return 0
    print(f"Prova başarısız: {report.get('reason', 'bilinmeyen hata')}")
    return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Türkçe çıktı Windows konsolunda da yazılabilsin
    sys.exit(main())
