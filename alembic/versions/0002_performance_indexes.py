"""Performans indeksleri: liste ve oturum sorgularının kurum bazlı erişimi.

Yalnızca indeks eklenir; veri değişmez. Geri alma indeksleri kaldırır.
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_performance_indexes"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_users_tenant_approval", "users", ["tenant_id", "approval_status"]),
    ("ix_vehicles_tenant_id_id", "vehicles", ["tenant_id", "id"]),
    ("ix_daily_km_tenant_id_id", "daily_km_logs", ["tenant_id", "id"]),
    ("ix_module_records_tenant_key_id", "module_records", ["tenant_id", "module_key", "id"]),
    ("ix_notifications_tenant_id_id", "notifications", ["tenant_id", "id"]),
    ("ix_audit_logs_tenant_id_id", "audit_logs", ["tenant_id", "id"]),
    ("ix_user_sessions_tenant_user", "user_sessions", ["tenant_id", "user_id"]),
]


def upgrade() -> None:
    # Eski kurulumlarda indeks create_all ile zaten oluşmuş olabilir: varsa atlanır
    existing = {
        (table, index["name"])
        for table in {t for _n, t, _c in INDEXES}
        for index in sa.inspect(op.get_bind()).get_indexes(table)
    }
    for name, table, columns in INDEXES:
        if (table, name) not in existing:
            op.create_index(name, table, columns, unique=False)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table)
