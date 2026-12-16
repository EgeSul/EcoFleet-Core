from datetime import datetime, timezone


def utcnow() -> datetime:
    """Saat dilimi bilgisi olmayan UTC zamanı (veritabanında kullanılan biçimle aynı).

    utcnow() Python 3.12'den itibaren kullanımdan kaldırılmıştır; bu, aynı değeri uyarı üretmeden verir.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
