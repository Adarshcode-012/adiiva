from uuid import uuid4

import httpx
import pytest

from adiiva import jobs


def submit(engine, mode="fixture", key=None):
    with engine.begin() as conn:
        return jobs.enqueue(conn, key or uuid4(), "venus", mode)


def test_same_job(engine):
    key = uuid4()
    job = submit(engine, key=key)
    assert submit(engine) == job
    assert jobs.process_one(engine)
    assert submit(engine, key=key) == job
    with pytest.raises(jobs.Conflict):
        submit(engine, "live", key)
    assert not jobs.process_one(engine)
    assert submit(engine) != job
    assert jobs.process_one(engine)
    with engine.connect() as c:
        assert c.exec_driver_sql(
            "SELECT report->>'decision' FROM jobs ORDER BY created_at"
        ).scalars().all() == ["kept", "existing"]


def test_stale_worker(engine):
    submit(engine)
    first = jobs.reserve(engine)
    assert not jobs.reserve(engine)
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE jobs SET lease_until=now()-interval '1 hour'")
    second = jobs.reserve(engine)
    assert not jobs.finish(engine, first, jobs.run(engine, first))
    assert jobs.finish(engine, second, jobs.run(engine, second))
    with engine.connect() as c:
        assert c.exec_driver_sql(
            "SELECT outcome FROM attempts ORDER BY number"
        ).scalars().all() == ["expired", "complete"]


def test_failed_live_run(engine, monkeypatch):
    def fail(mode):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(jobs.evidence, "collect", fail)
    submit(engine, "live")
    for _ in range(3):
        with engine.begin() as c:
            c.exec_driver_sql("UPDATE jobs SET ready_at=now()")
        assert jobs.process_one(engine)
    assert not jobs.process_one(engine)
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT status,attempts FROM jobs").one() == ("failed", 3)
        assert c.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == 0
