import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Uygulama yalnızca PostgreSQL ile çalışır. SQLite geliştirme/üretim yolu Faz 12'de kaldırıldı:
# iki motor desteği, yabancı anahtar ve kısmi indeks gibi farklılıklar nedeniyle sürekli risk üretiyordu.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL tanımlı değil. Örnek: postgresql://kullanici:parola@127.0.0.1:5432/ecofleet")
if not DATABASE_URL.startswith("postgresql"):
    raise RuntimeError("DATABASE_URL PostgreSQL olmalı (postgresql://...). SQLite artık desteklenmiyor.")

engine = create_engine(
    DATABASE_URL,
    pool_size=int(os.getenv("ECOFLEET_DB_POOL_SIZE", "10")),
    max_overflow=int(os.getenv("ECOFLEET_DB_MAX_OVERFLOW", "20")),
    pool_pre_ping=True,  # kopuk bağlantıyı istek anında değil, kullanmadan önce yakalar
    pool_recycle=int(os.getenv("ECOFLEET_DB_POOL_RECYCLE", "1800")),
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
