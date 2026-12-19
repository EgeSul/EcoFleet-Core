"""Şifreli tam veritabanı yedeği alır (dış kopya ve saklama politikası dahil).

Kullanım:
    python scripts/backup.py

Çıkış kodu: 0 başarılı, 1 hata. Zamanlanmış görevlerden (cron, Görev Zamanlayıcı) çalıştırılabilir.
ECOFLEET_BACKUP_KEY tanımlı olmalıdır.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from core.backup import write_backup  # noqa: E402
from core.config import BACKUP_DIR, OFFSITE_DIR  # noqa: E402
from database import DATABASE_URL  # noqa: E402


def main() -> int:
    try:
        manifest = write_backup(DATABASE_URL, BACKUP_DIR, OFFSITE_DIR)
    except Exception as exc:  # yedek hatası sessiz kalmaz
        print(f"Yedek alınamadı: {exc}")
        return 1
    print(f"Yedek tamam: {manifest['file']} | dış kopya: {manifest['offsite']['status']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Türkçe çıktı Windows konsolunda da yazılabilsin
    sys.exit(main())
