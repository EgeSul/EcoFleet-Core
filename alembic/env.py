import os
import sys
from logging.config import fileConfig

from alembic import context

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from database import Base, engine as app_engine  # noqa: E402
import models  # noqa: E402,F401  (tüm tablolar metadata'ya yüklensin)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

migration_engine = app_engine  # yalnızca PostgreSQL; migration'lar uygulama motoruyla aynı bağlantı ayarlarını kullanır


def run_migrations_offline() -> None:
    context.configure(
        url=str(migration_engine.url),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with migration_engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
