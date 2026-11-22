import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Yerel kullanım ve Docker için ortam değişkenleri desteklenir.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = Path(os.getenv("ECOFLEET_DATABASE_PATH", str(PROJECT_ROOT / "ecofleet.db"))).resolve()
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
SQLALCHEMY_DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

# Motoru (Engine) Başlat
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)

# Oturum (Session) Fabrikası
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Modellerin (Tabloların) Türeyeceği Ana Sınıf
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def backup_database(backup_dir: str, retention_days: int = 30) -> Path:
    """SQLite'un canlı yedeğini tutarlı biçimde alır ve eski yedeleri temizler."""
    import sqlite3
    from datetime import datetime, timedelta

    target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"ecofleet-{stamp}.db"

    source = sqlite3.connect(str(DATABASE_PATH))
    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    cutoff = datetime.now() - timedelta(days=max(1, retention_days))
    for old_file in target_dir.glob("ecofleet-*.db"):
        try:
            modified = datetime.fromtimestamp(old_file.stat().st_mtime)
            if modified < cutoff:
                old_file.unlink()
        except OSError:
            pass

    return target