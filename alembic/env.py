import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from database import Base, engine as app_engine  # noqa: E402
import models  # noqa: E402,F401  (tüm tablolar metadata'ya yüklensin)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Migration'lar kendi bağlantısında çalışır: SQLite'ta tablo yeniden oluşturma sırasında
# yabancı anahtar denetimi kapalı tutulur (uygulama bağlantısındaki PRAGMA açılışından bağımsız).
migration_engine = create_engine(app_engine.url)
is_sqlite = migration_engine.dialect.name == "sqlite"


def run_migrations_offline() -> None:
    context.configure(
        url=str(migration_engine.url),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=is_sqlite,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with migration_engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=is_sqlite,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        if is_sqlite:
            violations = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise RuntimeError(f"Migration sonrası yabancı anahtar ihlali: {violations[:5]}")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
