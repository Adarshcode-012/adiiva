from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.execute("""ALTER TABLE attempts ADD COLUMN elapsed_s double precision,
       ADD COLUMN model_calls jsonb NOT NULL DEFAULT '[]'::jsonb""")


def downgrade():
    raise RuntimeError("Retain measured usage")
