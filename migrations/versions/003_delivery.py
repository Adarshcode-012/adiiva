from pathlib import Path

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    sql = Path(__file__).parents[1].joinpath("delivery.sql").read_text(encoding="utf-8")
    op.get_bind().connection.driver_connection.execute(sql)


def downgrade():
    raise RuntimeError("Restore a backup to preserve discovered topics")
