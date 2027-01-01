"""Retire prior approvals without erasing audit evidence or reader history."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""UPDATE claims SET active=false,withdrawn_at=now(),
        withdrawn_reason='Legacy approval requires re-verification'
        WHERE active AND EXISTS(SELECT 1 FROM publishable_claims p WHERE p.claim_id=claims.claim_id)""")


def downgrade():
    raise RuntimeError("Restoring legacy approvals is unsafe")
