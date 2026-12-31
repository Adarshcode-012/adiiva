import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


def make_engine(url=None, **kwargs):
    config = make_url(url or os.environ["DATABASE_URL"])
    if config.get_backend_name() != "postgresql":
        raise ValueError("PostgreSQL required")
    return create_engine(config.set(drivername="postgresql+psycopg"), pool_pre_ping=True, **kwargs)
