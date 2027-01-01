from pathlib import Path

from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.execute("ALTER TABLE candidates DROP CONSTRAINT candidates_job_id_key")
    op.execute("CREATE INDEX candidates_by_job ON candidates(job_id)")
    op.execute(
        "ALTER TABLE claims ADD COLUMN score real NOT NULL DEFAULT 0, ADD COLUMN proof jsonb, ADD COLUMN subject_key text, ADD COLUMN embedding real[]"
    )
    op.execute("CREATE INDEX claims_subject ON claims(subject_key)")
    sql = Path(__file__).parents[1].joinpath("ranked.sql").read_text()
    op.get_bind().connection.driver_connection.execute(sql)


def downgrade():
    raise RuntimeError("Batch decisions cannot be collapsed")
