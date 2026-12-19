"""Şema migration yöneticisi.

Kullanım:
    python scripts/migrate.py                              # bekleyen migration'ları uygular (head)
    python scripts/migrate.py --check                      # yalnızca şema sapmasını raporlar
    python scripts/migrate.py --to 0001_baseline           # belirli sürüme yükseltir
    python scripts/migrate.py --to 0001_baseline --allow-downgrade   # geri alır

Sürümsüz bir mevcut kurulum (alembic_version yok): kolon/tablo/kısıt sapması varsa işaretleme yapılmaz
(sapmalar raporlanır). Yalnızca eksik indeksler varsa 0001 olarak işaretlenir ve migration'lar uygulanır.
"""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from alembic import command  # noqa: E402
from alembic.autogenerate import compare_metadata  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402
from sqlalchemy import inspect  # noqa: E402

from database import Base, engine  # noqa: E402
import models  # noqa: E402,F401

BASELINE = "0001_baseline"


def _config() -> Config:
    cfg = Config(os.path.join(ROOT, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(ROOT, "alembic"))
    return cfg


def schema_drift():
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        return compare_metadata(context, Base.metadata)


def _is_index_only(diff) -> bool:
    if isinstance(diff, list):
        return all(_is_index_only(item) for item in diff)
    return isinstance(diff, tuple) and diff[0] in ("add_index", "remove_index")


def _describe(diff) -> str:
    if isinstance(diff, list):
        return "; ".join(_describe(item) for item in diff)
    return str(diff)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="EcoFleet şema migration yöneticisi")
    parser.add_argument("--check", action="store_true", help="yalnızca şema sapmasını raporla")
    parser.add_argument("--to", dest="target", default="head", help="hedef sürüm (varsayılan: head)")
    parser.add_argument("--allow-downgrade", action="store_true", help="hedef sürüm mevcut sürümden eskiyse geri al")
    args = parser.parse_args(argv)

    if args.check:
        diffs = schema_drift()
        if diffs:
            print("Şema modellerden sapmış:")
            for diff in diffs:
                print(f"  - {_describe(diff)}")
            return 1
        print("Şema modellerle uyumlu.")
        return 0

    cfg = _config()
    tables = set(inspect(engine).get_table_names())
    if "users" in tables and "alembic_version" not in tables:
        blocking = [d for d in schema_drift() if not _is_index_only(d)]
        if blocking:
            print("Mevcut kurulum taban sürümle uyuşmuyor (kolon/tablo/kısıt sapması); işaretleme yapılmadı:")
            for diff in blocking:
                print(f"  - {_describe(diff)}")
            return 2
        command.stamp(cfg, BASELINE)
        print(f"Mevcut kurulum {BASELINE} olarak işaretlendi.")

    if args.allow_downgrade:
        command.downgrade(cfg, args.target)
    else:
        command.upgrade(cfg, args.target)
    print(f"Migration tamamlandı ({args.target}).")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Türkçe çıktı Windows konsolunda da yazılabilsin
    sys.exit(main())
