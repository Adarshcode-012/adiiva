"""Test the gateway over TCP with a temporary schema and synthetic data."""

import argparse
import os
import subprocess
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from adiiva.db import make_engine
from scripts.load_test import SEED


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rate", type=int, default=2000)
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--mixed", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.rate <= 5000 or not 1 <= args.seconds <= 60:
        parser.error("Use 1-5000 requests/s for 1-60 seconds")
    url = os.environ["TEST_DATABASE_URL"]
    schema = "bench_" + uuid4().hex
    engine = make_engine(url)
    with engine.begin() as c:
        c.exec_driver_sql(f"CREATE SCHEMA {schema}")
    try:
        with engine.begin() as c:
            c.exec_driver_sql(f"SET LOCAL search_path={schema}")
            cfg = Config("alembic.ini")
            cfg.attributes["connection"] = c
            command.upgrade(cfg, "head")
            c.connection.driver_connection.execute(SEED)
        dsn = (
            make_url(url)
            .set(drivername="postgresql")
            .update_query_dict({"search_path": schema, "pool_max_conns": "8"})
        )
        env = dict(
            os.environ,
            BENCH_DATABASE_URL=dsn.render_as_string(hide_password=False),
            BENCH_MIXED="1" if args.mixed else "",
            BENCH_RATE=str(args.rate),
            BENCH_SECONDS=str(args.seconds),
        )
        subprocess.run(["go", "test", "-count=1", "-v", "."], cwd="gateway", env=env, check=True)
    finally:
        with engine.begin() as c:
            c.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        engine.dispose()


if __name__ == "__main__":
    main()
