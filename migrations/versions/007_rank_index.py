from pathlib import Path

from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.execute("ALTER TABLE topic_claims ADD COLUMN priority real DEFAULT 0 NOT NULL")
    op.execute(
        "UPDATE topic_claims t SET priority=c.score FROM claims c WHERE t.claim_id=c.claim_id"
    )
    op.execute("CREATE INDEX best_first ON topic_claims(topic_id,priority DESC,rank)")
    sql = Path(__file__).parents[1].joinpath("ranked.sql").read_text()
    op.get_bind().connection.driver_connection.execute(
        sql.replace("c.score DESC", "tc.priority DESC")
    )


def downgrade():
    raise RuntimeError("Restore from backup")
