from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from adiiva import jobs
from adiiva.api import create_app


def test_generation_is_live_and_cannot_serve_fixtures(database):
    token = uuid4().hex
    with TestClient(create_app(database, token)) as app:
        headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid4())}
        response = app.post("/v1/generations", headers=headers, json={"topic": "Venus"})
        assert response.status_code == 202
        with database.connect() as c:
            assert c.exec_driver_sql("SELECT mode FROM jobs").scalar_one() == "live"
        headers["Idempotency-Key"] = str(uuid4())
        assert (
            app.post(
                "/v1/generations", headers=headers, json={"topic": "Venus", "mode": "fixture"}
            ).status_code
            == 422
        )


@pytest.mark.parametrize("topic", ["Sarin", "methamphetamine", "heroin", "arsenic trioxide"])
def test_compounds_cannot_reach_publication(database, topic, monkeypatch):
    from adiiva import discovery

    def unexpected(*_):
        pytest.fail("unsafe subject reached source collection")

    monkeypatch.setattr(discovery, "report", unexpected)
    with database.begin() as c:
        jobs.enqueue(c, uuid4(), topic, "live")
    assert jobs.process_one(database)
    with database.connect() as c:
        assert c.exec_driver_sql("SELECT report->>'decision' FROM jobs").scalar_one() == "abstained"
        assert c.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == 0


def test_reading_level_and_caution_are_persisted(database):
    from adiiva import policy

    with database.begin() as c:
        row = c.exec_driver_sql(
            "SELECT %s::int,%s::int", policy.audience("A " + "longword " * 14 + "caution.")
        ).one()
        assert row == (2, 1)
