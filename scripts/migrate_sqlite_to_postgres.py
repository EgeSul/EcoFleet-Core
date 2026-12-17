"""SQLite'tan PostgreSQL'e tek seferlik veri taşıma (Faz 12).

Kullanım:
    python scripts/migrate_sqlite_to_postgres.py --sqlite C:/veri/ecofleet.db --target postgresql://kullanici:parola@127.0.0.1:5432/ecofleet

Ön koşullar (ihlalde hiçbir değişiklik yapılmaz, çıkış kodu 2):
  * Hedef PostgreSQL en son migration'a kadar yükseltilmiş olmalı (python scripts/migrate.py).
  * Hedef tablolar boş olmalı; mevcut veri üzerine yazılmaz.

Güvence: kopyalama tek transaction içindedir. Her tablo için kaynak ve hedef satır sayısı ile sıralı satır
içeriğinin sha256 özeti karşılaştırılır; herhangi bir uyuşmazlıkta ya da hedefin reddettiği bir satırda
transaction geri alınır (çıkış kodu 1). Başarıda kimlik sayaçları en büyük kimliğin ardına taşınır.
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "EcoFleet.API"))

from alembic.config import Config  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402
from sqlalchemy import create_engine, inspect, select, text  # noqa: E402


class MigrationRefused(RuntimeError):
    """Ön koşul sağlanmadı; hedefe hiçbir şey yazılmadı."""


class IntegrityMismatch(RuntimeError):
    """Kaynak ve hedef özetleri uyuşmadı; transaction geri alındı."""


def _metadata():
    import models  # noqa: E402  (tablo tanımları; database.py tarafından hedef URL'ye bağlanır)
    return models.Base.metadata


def _head_revision() -> str:
    config = Config()
    config.set_main_option("script_location", os.path.join(ROOT, "alembic"))
    return ScriptDirectory.from_config(config).get_current_head()


def _normalize(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec="microseconds")
    if isinstance(value, float):
        return repr(value)
    return value


def table_digest(connection, table, columns):
    """Tablonun sıralı satır içeriğinin özeti: (satır sayısı, sha256)."""
    key = list(table.primary_key.columns)
    rows = connection.execute(select(*[table.c[name] for name in columns]).order_by(*key)).fetchall()
    payload = json.dumps([[_normalize(value) for value in row] for row in rows], ensure_ascii=False, default=str)
    return len(rows), hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _check_target(target, metadata, head: str) -> None:
    with target.connect() as connection:
        tables = set(inspect(connection).get_table_names())
        if "alembic_version" not in tables:
            raise MigrationRefused("Hedef veritabanı migration ile oluşturulmamış. Önce: python scripts/migrate.py")
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if version != head:
            raise MigrationRefused(f"Hedef şema sürümü {version}; beklenen {head}. Önce: python scripts/migrate.py")
        non_empty = []
        for table in metadata.sorted_tables:
            if table.name not in tables:
                raise MigrationRefused(f"Hedef tablo eksik: {table.name}")
            if connection.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar():
                non_empty.append(table.name)
        if non_empty:
            raise MigrationRefused(f"Hedef veritabanı boş değil ({', '.join(non_empty)}). Yalnızca boş bir hedefe taşınır.")


def _sync_sequences(connection, tables) -> None:
    for table in tables:
        key = list(table.primary_key.columns)
        if len(key) == 1 and str(key[0].type) == "INTEGER":
            connection.execute(text(
                f"SELECT setval(pg_get_serial_sequence('{table.name}', '{key[0].name}'), "
                f"COALESCE((SELECT MAX({key[0].name}) FROM \"{table.name}\"), 0) + 1, false)"
            ))


def run(sqlite_path: str, target_url: str) -> dict:
    """Taşımayı yürütür ve tablo bazlı raporu döndürür. Hata durumunda istisna fırlatır."""
    if not os.path.exists(sqlite_path):
        raise MigrationRefused(f"Kaynak dosya bulunamadı: {sqlite_path}")
    metadata = _metadata()
    source = create_engine("sqlite:///" + os.path.abspath(sqlite_path).replace("\\", "/"))
    target = create_engine(target_url)
    report = {}
    try:
        _check_target(target, metadata, _head_revision())
        with source.connect() as src, target.connect() as dst:
            source_tables = set(inspect(src).get_table_names())
            with dst.begin():
                copied = []
                for table in metadata.sorted_tables:
                    if table.name not in source_tables:
                        report[table.name] = {"rows": 0, "sha256": None}
                        continue
                    source_names = {column["name"] for column in inspect(src).get_columns(table.name)}
                    columns = [column.name for column in table.columns if column.name in source_names]
                    rows = [dict(row) for row in src.execute(select(*[table.c[n] for n in columns])).mappings().all()]
                    for start in range(0, len(rows), 500):
                        dst.execute(table.insert(), rows[start:start + 500])
                    copied.append((table, columns))
                _sync_sequences(dst, metadata.sorted_tables)
                for table, columns in copied:
                    source_digest = table_digest(src, table, columns)
                    target_digest = table_digest(dst, table, columns)
                    if source_digest != target_digest:
                        raise IntegrityMismatch(
                            f"{table.name}: kaynak {source_digest[0]} satır, hedef {target_digest[0]} satır / özet uyuşmuyor")
                    report[table.name] = {"rows": source_digest[0], "sha256": source_digest[1][:12]}
    finally:
        source.dispose()
        target.dispose()
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="SQLite -> PostgreSQL tek seferlik veri taşıma")
    parser.add_argument("--sqlite", required=True, help="kaynak SQLite dosyası")
    parser.add_argument("--target", default=os.getenv("DATABASE_URL", ""), help="hedef PostgreSQL URL'si")
    args = parser.parse_args(argv)
    if not args.target.startswith("postgresql"):
        print("Hedef PostgreSQL URL'si gerekli (--target veya DATABASE_URL).")
        return 2
    os.environ.setdefault("DATABASE_URL", args.target)  # models/database içe aktarımı hedefe bağlanabilsin
    try:
        report = run(args.sqlite, args.target)
    except MigrationRefused as exc:
        print(f"Taşıma yapılmadı: {exc}")
        return 2
    except (IntegrityMismatch, Exception) as exc:  # noqa: BLE001 - tüm hatalarda transaction zaten geri alındı
        print(f"Taşıma geri alındı, hedef değişmedi: {exc}")
        return 1
    for name, info in report.items():
        print(f"{name:24s} {info['rows']:>8d} satır  sha256 {info['sha256'] or '-'}")
    print("Taşıma tamamlandı; kaynak ve hedef özetleri eşleşti.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Türkçe çıktı Windows konsolunda da yazılabilsin
    sys.exit(main())
