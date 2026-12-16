import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    legacy_path = os.getenv("ECOFLEET_DATABASE_PATH", "")
    if legacy_path:
        database_path = Path(legacy_path).resolve()
        database_path.parent.mkdir(parents=True, exist_ok=True)
        DATABASE_URL = f"sqlite:///{database_path.as_posix()}"
    else:
        project_root = Path(__file__).resolve().parent.parent
        database_path = project_root / "ecofleet.db"
        DATABASE_URL = f"sqlite:///{database_path.as_posix()}"

engine_options = {}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}

if not DATABASE_URL.startswith("sqlite"):
    # PostgreSQL: bağlantı havuzu; kopuk bağlantılar bağlantı öncesi denetlenir, eski bağlantılar yenilenir
    engine_options.update({
        "pool_size": int(os.getenv("ECOFLEET_DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("ECOFLEET_DB_MAX_OVERFLOW", "20")),
        "pool_pre_ping": True,
        "pool_recycle": int(os.getenv("ECOFLEET_DB_POOL_RECYCLE", "1800")),
    })

engine = create_engine(DATABASE_URL, **engine_options)


def enable_sqlite_foreign_keys(target_engine) -> None:
    """SQLite'ta yabanci anahtar denetimi varsayilan olarak kapalidir; her baglantida acilir."""
    if target_engine.dialect.name != "sqlite":
        return

    @event.listens_for(target_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


enable_sqlite_foreign_keys(engine)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
