from uuid import uuid4

import httpx
import pytest

from adiiva import jobs
from tests.legacy import evidence, quality, venus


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

    monkeypatch.setattr(evidence, "collect", fail)
    submit(engine, "live")
    for _ in range(3):
        with engine.begin() as c:
            c.exec_driver_sql("UPDATE jobs SET ready_at=now()")
        assert jobs.process_one(engine)
    assert not jobs.process_one(engine)
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT status,attempts FROM jobs").one() == ("failed", 3)
        assert c.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == 0


def test_broken_verifier_holds_batch(engine, monkeypatch):
    monkeypatch.setattr(venus, "compare", lambda *_: "supported")
    submit(engine)
    assert jobs.process_one(engine)
    with engine.connect() as c:
        report = c.exec_driver_sql("SELECT report FROM jobs").scalar_one()
        assert all(report["candidate"]["checks"].values())
        assert report["decision"] == "held" and not report["controls"]["cleared"]
        assert c.exec_driver_sql("SELECT state FROM verification_batches").scalar_one() == "held"
        assert c.exec_driver_sql("SELECT count(*) FROM topic_claims").scalar_one() == 0
        assert c.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == 0


def test_changed_wording_is_held(engine):
    submit(engine)
    job = jobs.reserve(engine)
    report = jobs.run(engine, job)
    candidate = report["candidate"]
    candidate["text"] = candidate["text"].replace("longer", "less time")
    assert jobs.finish(engine, job, report)
    assert report["decision"] == "held"


def test_reconstruct_approved_fact(engine):
    submit(engine)
    jobs.process_one(engine)
    with engine.connect() as c:
        text, report, cost = c.exec_driver_sql("""SELECT cl.sentence,j.report,a.api_usd
          FROM claims cl JOIN publishable_claims p USING(claim_id)
          JOIN candidates ca USING(candidate_id)
          JOIN jobs j ON j.id=ca.job_id
          JOIN attempts a ON a.job_id=j.id AND a.number=j.attempts""").one()
    verified = venus.evaluate(text, report["evidence"])
    quality.record(verified, "unseen")
    assert verified == report["candidate"]
    assert all(verified["checks"].values())
    assert report["api_usd"] == cost == 0 and report["compute_usd"] is None


def test_replayed_fixture_cannot_be_used_as_live_evidence(engine, monkeypatch):
    submit(engine, "live")
    monkeypatch.setattr(evidence, "collect", lambda _: evidence.fixture())
    assert jobs.process_one(engine)
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT status,error FROM jobs").one() == (
            "queued",
            "EvidenceError",
        )
        assert c.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == 0


def test_tampered_control_report(engine):
    submit(engine)
    job = jobs.reserve(engine)
    report = jobs.run(engine, job)
    report["controls"]["reversal"] = "supported"
    assert jobs.finish(engine, job, report)
    assert report["decision"] == "held"


def test_replay_mode_cannot_be_changed_by_worker(engine):
    parent = submit(engine)
    jobs.process_one(engine)
    with engine.begin() as c:
        jobs.enqueue(c, uuid4(), "venus", "replay", parent)
    job = jobs.reserve(engine)
    report = jobs.run(engine, job)
    assert jobs.finish(engine, dict(job, mode="fixture"), report)
    assert report["decision"] == "replay"
