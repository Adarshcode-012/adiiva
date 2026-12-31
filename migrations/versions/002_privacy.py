from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("CREATE TABLE revoked_handles (digest bytea PRIMARY KEY)")
    op.execute("CREATE INDEX receipt_created ON receipts(created)")


def downgrade():
    raise RuntimeError("Restore a backup to preserve revoked handles")
