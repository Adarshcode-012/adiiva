import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config

from adiiva.db import make_engine


@pytest.fixture
def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set TEST_DATABASE_URL to a disposable PostgreSQL database")
    admin = make_engine(url)
    schema = "test_" + uuid4().hex
    with admin.begin() as conn:
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
    db = make_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        with db.begin() as conn:
            cfg = Config("alembic.ini")
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
        yield db

    finally:
        db.dispose()
        with admin.begin() as conn:
            conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin.dispose()


@pytest.fixture
def engine(database):
    from tests.legacy import adapter

    return database.execution_options(fixture_schema=adapter)
