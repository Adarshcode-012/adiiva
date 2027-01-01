from uuid import uuid4

from adiiva import history, jobs
from adiiva.api import create_app
from adiiva.articles import EvidenceError


def test_topic_case(database):
    with database.begin() as c:
        key = uuid4()
        job = jobs.enqueue(c, key, "Water", "live")
        assert jobs.enqueue(c, uuid4(), "water", "live") == job
        assert jobs.enqueue(c, key, "water", "live") == job


def test_failed_publication_releases_lease(database, monkeypatch):
    with database.begin() as c:
        jobs.enqueue(c, uuid4(), "Water", "live")

    def fail(*args):
        raise EvidenceError("Conflicting alias")

    monkeypatch.setattr(jobs, "run", lambda *_: {})
    monkeypatch.setattr(jobs.pipeline, "finish", fail)
    assert jobs.process_one(database)
    with database.connect() as c:
        assert c.exec_driver_sql("SELECT status,error,lease_until FROM jobs").one() == (
            "queued",
            "EvidenceError",
            None,
        )


def test_only_delivery(database):
    with database.begin() as c:
        assert (
            c.exec_driver_sql(
                "SELECT to_regprocedure('fetch_facts(uuid,text,int,int,int,int)')"
            ).scalar()
            is None
        )


def test_prune_opaque(database):
    with database.begin() as c:
        c.exec_driver_sql("SELECT deliver(%s,%s,1,1,0,1)", (uuid4(), uuid4()))
        c.exec_driver_sql("UPDATE receipts SET created=now()-interval '1 hour'")
        assert history.prune(c) == 1


def test_no_research_routes(database):
    assert not any(
        r.path.startswith("/v1/research") for r in create_app(database, uuid4().hex).routes
    )


def test_empty_tiles_start_generation(database):
    from fastapi.testclient import TestClient

    with TestClient(create_app(database, uuid4().hex)) as client:
        session = client.post("/v1/readers").json()
        response = client.post(
            "/v1/fetch",
            headers={"X-Reader-Token": session["token"]},
            json={
                "reader_id": session["reader_id"],
                "topic": "Animals",
                "request_id": str(uuid4()),
                "band": "6-8",
                "safety": "strict",
            },
        )
        assert response.json()["state"] == "preparing"
        with database.connect() as c:
            assert (
                c.exec_driver_sql("SELECT count(*) FROM jobs WHERE mode='live'").scalar_one() == 1
            )


def test_reuse_matching_legacy_subject(database):
    from adiiva.publication import topic_for

    with database.begin() as c:
        sql = c.exec_driver_sql
        old = sql(
            "INSERT INTO subjects(entity,label) VALUES('legacy-id','giraffe') RETURNING id"
        ).scalar_one()
        sql("INSERT INTO subject_names VALUES ('giraffe',%s)", (old,))
        assert topic_for(sql, "Giraffe", "Giraffe") == old
        assert sql("SELECT count(*) FROM subjects").scalar_one() == 1
