from alembic import op

revision = "009"
down_revision = "008"


def upgrade():
    op.execute("DROP FUNCTION fetch_facts(uuid,text,int,int,int,int)")
    op.execute("CREATE INDEX IF NOT EXISTS receipt_pruning ON receipts(created)")


def downgrade():
    raise RuntimeError("The old function bypassed retirement checks")
