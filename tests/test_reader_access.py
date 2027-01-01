from uuid import uuid4

from fastapi.testclient import TestClient

from adiiva.api import create_app


def test_bound_reader_and_unknown(database):
    with TestClient(create_app(database, uuid4().hex)) as c:
        assert c.post("/v1/request-id").status_code == 401
        session = c.post("/v1/readers").json()
        headers = {"X-Reader-Token": session["token"]}
        body = {
            "reader_id": str(uuid4()),
            "request_id": str(uuid4()),
            "topic": "Penguin",
            "band": "6-8",
            "safety": "strict",
        }
        assert c.post("/v1/fetch", json=body, headers=headers).status_code == 403
        body["reader_id"] = session["reader_id"]
        assert c.post("/v1/fetch", json=body, headers=headers).json()["state"] == "preparing"
        with database.begin() as conn:
            assert conn.exec_driver_sql("SELECT count(*) FROM jobs").scalar_one() == 1
        assert (
            c.post("/v1/fetch", json=dict(body, topic="Apollo"), headers=headers).json()["status"]
            == "ambiguous"
        )


def test_dynamic_aliases(database):
    from adiiva.publication import topic_for
    from adiiva.topics import lookup

    with database.begin() as conn:
        key = topic_for(conn.exec_driver_sql, "giraffe", "Giraffe")
        for label in ("Giraffes", "girafe", "giraffe"):
            assert lookup(conn, label).topic == key


def test_reader_rate_limit(database):
    with TestClient(create_app(database, uuid4().hex)) as c:
        responses = [c.post("/v1/readers") for _ in range(35)]
        assert responses[0].status_code == 200 and responses[-1].status_code == 429


def test_shared_alternate_name(database):
    from adiiva.publication import topic_for
    from adiiva.topics import lookup

    with database.begin() as c:
        for name in ("Alpha", "Beta"):
            key = topic_for(c.exec_driver_sql, name, name, name + ", also known as Gamma,")
            assert lookup(c, name).topic == key
            if name == "Alpha":
                assert lookup(c, "Gamma").topic == key
        assert lookup(c, "Gamma").choices == ("Alpha", "Beta")
