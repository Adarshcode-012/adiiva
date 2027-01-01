from pathlib import Path

from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
    op.execute("CREATE INDEX subject_typo ON subject_names USING gin(name public.gin_trgm_ops)")
    op.execute("CREATE INDEX job_topic ON jobs(lower(trim(input)),created_at DESC)")
    op.execute(
        "CREATE TABLE alternate_names(name text,subject_id integer REFERENCES subjects,PRIMARY KEY(name,subject_id))"
    )
    op.execute("CREATE INDEX alternate_typo ON alternate_names USING gin(name public.gin_trgm_ops)")
    statement = Path(__file__).parents[1].joinpath("ranked.sql").read_text()
    statement = statement.replace("c.score DESC", "tc.priority DESC").replace(
        "c.sentence", "c.sentence,c.proof"
    )
    statement = statement.replace(
        "'sentence',x.sentence",
        "'sentence',x.sentence,'source',x.proof->'url','license',x.proof->'license','credit',x.proof->'publisher'",
    )
    op.get_bind().connection.driver_connection.execute(statement)


def downgrade():
    raise RuntimeError("Preserve source attribution")
