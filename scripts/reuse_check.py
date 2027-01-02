"""Re-publish a recorded pipeline run inside a disposable migrated test schema."""

import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi.testclient import TestClient

from adiiva import jobs, pipeline
from adiiva.api import create_app
from tests.conftest import database


def main():
    db = database.__wrapped__()
    engine = next(db)
    try:
        for file in sorted(Path(".local/quality").glob("*.json")):
            report = json.loads(file.read_text())
            if isinstance(report, dict) and len(report.get("kept", [])) > 1:
                break
        topic = report["snapshot"]["title"]
        for item in report["items"]:
            if not item.get("first_failure"):
                item["embedding"] = pipeline.encode(item["text"]).tolist()
        with engine.begin() as c:
            run = jobs.enqueue(c, uuid4(), topic, "live")
        assert jobs.finish(engine, jobs.reserve(engine), report)
        token = uuid4().hex
        with TestClient(create_app(engine, token)) as client:
            client.headers["Authorization"] = "Bearer " + token

            def again():
                response = client.post(
                    "/v1/generations",
                    json={"topic": topic.swapcase()},
                    headers={"Idempotency-Key": str(uuid4())},
                )
                assert response.json()["job_id"] == str(run), "rerun created another job"
                data = client.get(f"/v1/jobs/{run}").json()
                assert len(data["ledger"]) == 1
                return [x["claim_id"] for x in data["report"]["kept"]]

            ids = again()
            assert ids == [x["claim_id"] for x in report["kept"]]
            start = perf_counter()
            pulled = client.post(
                f"/v1/admin/claims/{ids[0]}/withdraw", json={"reason": "withdrawal test"}
            )
            assert pulled.json()["withdrawn_reason"] == "withdrawal test"
            assert again() == ids[1:]
            print(
                topic,
                "stored",
                len(ids),
                "attempts 1, after withdrawal",
                len(ids) - 1,
                "elapsed_ms",
                round((perf_counter() - start) * 1000, 2),
            )
    finally:
        db.close()


if __name__ == "__main__":
    main()
