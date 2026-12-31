from pathlib import Path

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    sql = Path(__file__).parents[1].joinpath("catalogue.sql").read_text(encoding="utf-8")
    op.get_bind().connection.driver_connection.execute(sql)


def downgrade():
    raise RuntimeError("Restore a backup to avoid deleting reader history")
