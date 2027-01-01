"""Provision a dedicated Compose cluster. Only this process has owner credentials."""

import os
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql


def main():
    command.upgrade(Config("alembic.ini"), "head")
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        for role, key in (("adiiva_api", "API_SECRET"), ("adiiva_worker", "WORKER_SECRET")):
            password = os.environ[key]
            if len(password) < 32 or not password.isalnum():
                raise ValueError(f"Use a long random alphanumeric {key}")
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(role)))
            db.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                )
            )
        db.execute(Path("scripts/runtime.sql").read_text())


if __name__ == "__main__":
    main()
