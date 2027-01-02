from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from adiiva import jobs
from adiiva.api import create_app

TOKEN = "local-integration-test-token"


def key():
    return str(uuid4())


def headers():
    return {"Authorization": f"Bearer {TOKEN}", "Idempotency-Key": key()}


def request(topic="Venus"):
    return {
        "reader_id": key(),
        "request_id": key(),
        "topic": topic,
        "band": "6-8",
        "safety": "strict",
    }


@pytest.fixture
def api(engine):
    with TestClient(create_app(engine, TOKEN)) as client:
        client.headers["X-Reader-Token"] = TOKEN
        yield client


def publish(api, engine):
    response = api.post(
        "/v1/generations", headers=headers(), json={"topic": "Venus", "mode": "fixture"}
    )
    assert response.status_code == 202
    assert jobs.process_one(engine)
    job = response.json()["job_id"]
    result = api.get(f"/v1/jobs/{job}", headers=headers()).json()
    assert result["report"]["decision"] == "kept"
    assert result["ledger"][0]["outcome"] == "complete"
    return job, result["report"]["claim_id"]


def test_delivery_and_withdrawal(engine, api):
    job, claim = publish(api, engine)
    first = request()

    def read(data):
        result = api.post("/v1/fetch", json=data)
        assert result.status_code == 200
        return result.json()["facts"]

    fact = read(first)
    assert len(fact) == 1 and fact[0]["claim_id"] == claim
    assert read(first) == fact
    assert not read(dict(first, request_id=key(), topic="Solar System", band="9-12"))
    assert read(request("Solar System")) == fact
    assert api.post("/v1/fetch", json=dict(first, limit=1)).status_code == 409
    replay = api.post(f"/v1/runs/{job}/replay", headers=headers()).json()["job_id"]
    assert jobs.process_one(engine)
    report = api.get(f"/v1/jobs/{replay}", headers=headers()).json()["report"]
    assert report["decision"] == "replay" and report["source_requests"] == 0
    path = f"/v1/admin/claims/{claim}/withdraw"
    assert api.post(path, json={"reason": "test"}).status_code in (401, 403)
    assert api.post(path, headers=headers(), json={"reason": "test"}).status_code == 200
    assert not read(first) and not read(request())
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT withdrawn_reason FROM claims").scalar_one() == "test"


def test_races(api, engine):
    publish(api, engine)
    a = request()

    def count(i):
        res = api.post(
            "/v1/fetch", json=dict(a, request_id=key(), topic=["Venus", "solar system"][i % 2])
        )
        return len(res.json()["facts"])

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(count, range(8))) == 1


def test_input_boundaries(api):
    assert api.get("/health").status_code == 200
    assert api.post("/v1/generations", json={"topic": "Venus"}).status_code in (401, 403)
    assert (
        api.post("/v1/generations", headers=headers(), json={"topic": "unknown"}).status_code == 422
    )
    assert api.post("/v1/fetch", json=request("other")).json()["status"] == "unknown_topic"
    assert api.post("/v1/fetch", json=dict(request(), limit=11)).status_code == 422


def test_ambiguous_topic_does_not_consume_history(engine, api):
    payload = request("Mercury")
    result = api.post("/v1/fetch", json=payload).json()
    assert result == {
        "status": "ambiguous",
        "choices": ["Mercury (planet)", "Mercury (element)"],
        "facts": [],
    }
    with engine.connect() as c:
        assert c.exec_driver_sql("SELECT count(*) FROM receipts").scalar_one() == 0
    response = api.post("/v1/fetch", json=dict(payload, topic=result["choices"][0]))
    assert response.json()["status"] == "empty"
    for topic in ["Mercury", "Venu", "Venus!", "Venusian", "Venuss"]:
        assert (
            api.post("/v1/generations", headers=headers(), json={"topic": topic}).status_code == 422
        )


def seed_ranked_topic(engine):
    with engine.begin() as c:
        c.exec_driver_sql("""
        INSERT INTO verification_batches(batch_id,state) VALUES (100,'cleared');
        INSERT INTO candidates(candidate_id,batch_id,origin,approved)
        SELECT n,100,'live',true FROM generate_series(1,16) n;
        INSERT INTO claims(claim_id,age_band,risk,sentence,active,expires_at)
        SELECT n, CASE n WHEN 1 THEN 1 WHEN 2 THEN 2 ELSE 3 END,
          CASE n WHEN 3 THEN 1 WHEN 4 THEN 2 ELSE 0 END, 'Test ' || n,
          n!=5, CASE WHEN n=6 THEN now()-interval '1 minute' END
        FROM generate_series(1,16) n;
        INSERT INTO publishable_claims(claim_id,candidate_id,batch_id)
        SELECT n,n,100 FROM generate_series(1,16) n;
        INSERT INTO topic_claims SELECT 1,n,n FROM generate_series(1,16) n;""")


def test_rank_filter_and_exhaustion(engine, api):
    seed_ranked_topic(engine)
    young = request()
    older = dict(request(), band="9-12", safety="standard")

    def ids(payload):
        response = api.post("/v1/fetch", json=payload)
        assert response.status_code == 200
        return [f["claim_id"] for f in response.json()["facts"]]

    assert ids(young) == [1, *range(7, 16)]
    assert ids(dict(young, request_id=key())) == [16]
    assert ids(dict(young, request_id=key())) == []
    assert ids(older) == [2, 3, *range(7, 15)]
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE claims SET approved_version=2 WHERE claim_id=1")
        c.exec_driver_sql("UPDATE claims SET expires_at=now() WHERE claim_id=7")
        c.exec_driver_sql("DELETE FROM topic_claims WHERE claim_id=8")
    assert ids(young) == list(range(9, 16))
    assert ids(dict(young, request_id=key())) == []


def test_reviewer_key_and_job_limits(api, engine):
    job, _ = publish(api, engine)
    assert api.get(f"/v1/jobs/{job}").status_code == 401
    assert api.get(f"/v1/jobs/{job}", headers={"Authorization": "Bearer wrong"}).status_code == 403
    path = f"/v1/runs/{job}/replay"
    for _ in range(19):
        assert api.post(path, headers=headers()).status_code == 202
    assert api.post(path, headers=headers()).status_code == 429


def test_research_panel(engine, tmp_path, monkeypatch):
    import json

    from tests.legacy.research import load_panel
    from tests.legacy.science import URLS

    sources = {}
    groups = {}
    for group, url in URLS.items():
        rows = [
            {
                "topic": f"{group}-{i}",
                "values": ["2", "3"],
                "labels": ["left", "right"],
                "unit": "days",
                "source_row": "test",
            }
            for i in range(30)
        ]
        sources[group] = {"url": url, "pairs": rows, "sha256": "a" * 64}
        groups[group] = {
            "trials": {
                row["topic"]: {
                    "forward": {"expected": "B", "answer": "A", "correct": False},
                    "reverse": {"expected": "A", "answer": "A", "correct": True},
                }
                for row in rows
            }
        }
    payload = {"sources": sources, "models": {"local": groups}, "collected": "2026-01-01"}
    path = tmp_path / "panel.json"
    path.write_text(json.dumps(payload))
    monkeypatch.setenv("ADIIVA_RESEARCH_PANEL", str(path))
    with TestClient(create_app(engine, TOKEN)) as client:
        assert client.get("/v1/research").status_code == 401
        client.headers["X-Reader-Token"] = TOKEN
        assert len(client.get("/v1/research", headers=headers()).json()["topics"]) == 60
        assert client.get("/v1/research/moons-0").status_code == 401
        entry = client.get("/v1/research/Moons-0", headers=headers()).json()
        assert entry["larger"] == "right"
        assert not entry["models"]["local"]["passed_both"]
        assert client.get("/v1/research/unknown", headers=headers()).status_code == 404
        assert client.post("/v1/fetch", json=request("moons-0")).json()["facts"] == []
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT count(*) FROM claims").scalar_one() == 0
    groups["moons"]["trials"]["moons-0"]["forward"]["correct"] = True
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="Inconsistent trial"):
        load_panel(path)


def test_erasure_races(engine, api):
    publish(api, engine)
    payload = request()
    admin = "/v1/admin/erase-reader"
    body = {"reader_id": payload["reader_id"]}
    assert api.post(admin, json=body).status_code == 401
    assert api.post("/v1/fetch", json=payload).json()["facts"]
    with ThreadPoolExecutor(5) as workers:
        pending = [
            workers.submit(api.post, "/v1/fetch", json=dict(payload, request_id=key()))
            for _ in range(8)
        ]
        assert api.post(admin, json=body, headers=headers()).status_code == 200
        assert all(f.result().status_code in (200, 410) for f in pending)
    assert api.post(admin, json=body, headers=headers()).status_code == 200
    assert api.post("/v1/fetch", json=payload).status_code == 410
    with engine.begin() as c:
        for table in ["receipts", "reader_seen"]:
            assert c.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one() == 0
    assert api.post("/v1/fetch", json=request()).json()["facts"]


def test_receipt_expiry(engine, api):
    from uuid import UUID

    publish(api, engine)
    value = api.post("/v1/request-id").json()["request_id"]
    assert UUID(value).version == 7
    data = dict(request(), request_id=value)
    assert api.post("/v1/fetch", json=data).json()["facts"]
    with engine.begin() as c:
        c.exec_driver_sql("UPDATE receipts SET created=now()-interval '1 hour'")
    assert api.post("/v1/fetch", json=data).status_code == 410
    assert api.post("/v1/admin/prune-receipts", headers=headers()).json() == {"removed": 1}
    old = str(UUID(int=UUID(value).int - (3600000 << 80)))
    assert api.post("/v1/fetch", json=dict(data, request_id=old)).status_code == 410
    assert api.post("/v1/fetch", json=dict(data, request_id=key())).json()["facts"] == []


def test_library(api):
    page = api.get("/")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert TOKEN not in page.text
    assert "Reviewer" in page.text and "Reader" in page.text
    for asset in ("library.css", "library.js", "compass.svg"):
        assert f"/static/{asset}" in page.text
        assert api.get(f"/static/{asset}").status_code == 200
    for name in (
        "valley",
        "mobile",
        "animals",
        "space",
        "history",
        "geography",
        "moon",
        "octopus",
        "volcanoes",
        "diwali",
    ):
        image = api.get(f"/static/{name}.webp")
        assert image.status_code == 200 and image.content[8:12] == b"WEBP"
    assert api.get("/static/api.py").status_code == 404
    assert api.get("/v1/research/search", params={"q": "13C"}).status_code == 401
    assert (
        api.post(
            "/v1/generations", headers=headers(), json={"topic": "cattle", "mode": "live"}
        ).status_code
        == 202
    )


def test_private_discovery_and_reader_isolation(engine, monkeypatch):
    monkeypatch.setenv("ADIIVA_PRIVATE_GENERATION", "1")
    monkeypatch.setenv("DEMO_TOKEN", "a-private-test-invite")
    with TestClient(create_app(engine, TOKEN)) as client:
        a, b = [client.post("/v1/readers").json() for _ in range(2)]

        def submit(reader):
            return client.post(
                "/v1/generations",
                json={"topic": "Tiger"},
                headers={
                    "Authorization": "Bearer a-private-test-invite",
                    "X-Reader-Token": reader["token"],
                    "Idempotency-Key": key(),
                },
            )

        h = {"X-Reader-Token": a["token"]}
        payload = request("Neverheardofplace")
        payload["reader_id"] = a["reader_id"]
        payload["request_id"] = client.post("/v1/request-id", headers=h).json()["request_id"]
        assert client.post("/v1/fetch", headers=h, json=payload).json().get("state") != "preparing"
        with engine.connect() as conn:
            assert conn.exec_driver_sql("select count(*) from jobs").scalar_one() == 0
        assert submit(a).status_code == 202
        assert submit(a).status_code == 202
        assert submit(a).status_code == 429
        assert submit(b).status_code == 202
        assert (
            client.post(
                "/v1/admin/prune-receipts",
                headers={"Authorization": "Bearer a-private-test-invite"},
            ).status_code
            == 403
        )


def test_public_topic_list(api, engine):
    def topics(**params):
        reply = api.get("/v1/topics", params=params)
        assert reply.status_code == 200
        return set(reply.json()["topics"])

    assert not topics()
    _, claim = publish(api, engine)
    assert topics() == {"Venus", "Solar System"}
    assert topics(band="6-8", safety="strict") == topics()
    assert api.get("/v1/topics?band=invalid").status_code == 422
    assert api.post(
        f"/v1/admin/claims/{claim}/withdraw", headers=headers(), json={"reason": "test"}
    ).is_success
    assert not topics()
