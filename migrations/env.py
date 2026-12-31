from alembic import context

from adiiva.db import make_engine


def migrate(connection):
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


configured = context.config.attributes.get("connection")
if configured is not None:
    migrate(configured)
else:
    with make_engine().begin() as conn:
        migrate(conn)
