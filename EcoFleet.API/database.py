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


def backup_database(backup_dir: str, retention_days: int = 30) -> Path:
    """Create a portable JSON export for PostgreSQL/SQLite SaaS backups."""
    import json
    from datetime import datetime, timedelta
    from sqlalchemy import text

    target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"ecofleet-{stamp}.json"

    table_names = [
        "users", "vehicles", "daily_km_logs", "module_records",
        "notifications", "audit_logs", "tenants", "login_challenges",
        "security_events"
    ]
    payload = {"format": "ecofleet-json-backup", "created_at": datetime.now().isoformat(), "tables": {}}

    with engine.connect() as connection:
        for table_name in table_names:
            try:
                result = connection.execute(text(f'SELECT * FROM {table_name}'))
                payload["tables"][table_name] = [dict(row._mapping) for row in result]
            except Exception:
                payload["tables"][table_name] = []

    def json_default(value):
        return str(value) if hasattr(value, "isoformat") else repr(value)

    target.write_text(json.dumps(payload, ensure_ascii=False, default=json_default, indent=2), encoding="utf-8")

    cutoff = datetime.now() - timedelta(days=max(1, retention_days))
    for old_file in target_dir.glob("ecofleet-*.json"):
        try:
            if datetime.fromtimestamp(old_file.stat().st_mtime) < cutoff:
                old_file.unlink()
        except OSError:
            pass

    return target