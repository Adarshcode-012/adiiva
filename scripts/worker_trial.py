"""Run live jobs in an isolated PostgreSQL catalogue."""

import json
import sys
import time
from pathlib import Path
from uuid import uuid4

from adiiva import articles, history, jobs
from tests.conftest import database


def main():
    folder = Path(".local/quality" if "--quality" in sys.argv else ".local")
    folder.mkdir(exist_ok=True)
    schema = database.__wrapped__()
    db = next(schema)
    try:
        for topic in ("Octopus", "Moon", "Mercury", "Mercury (planet)", "Mercury (element)"):
            start = time.monotonic()
            with db.begin() as c:
                jid = jobs.enqueue(c, uuid4(), topic, "live")
            for attempt in range(3):
                assert jobs.process_one(db)
                with db.begin() as c:
                    status, error, report = c.exec_driver_sql(
                        "SELECT status,error,report FROM jobs WHERE id=%s", (jid,)
                    ).one()
                print(topic, status, error, flush=True)
                if status != "queued":
                    break
                time.sleep(2 * (attempt + 1) + 0.2)
            assert status == "complete"
            if report.get("kept"):
                with db.begin() as c:
                    tid = articles.resolve(topic, fuzzy=False).topic
                    delivered = c.exec_driver_sql(
                        "SELECT deliver(%s,%s,%s,2,1,10)", (uuid4(), history.request_id(), tid)
                    ).scalar_one()
                    assert [f["claim_id"] for f in delivered["facts"]] == [
                        x["claim_id"] for x in report["kept"]
                    ]
            report["elapsed_job"] = time.monotonic() - start
            (folder / (topic + ".json")).write_text(json.dumps(report))
            print(
                "kept",
                len(report.get("kept", [])),
                "candidates",
                len(report.get("items", [])),
                flush=True,
            )
    finally:
        next(schema, None)


if __name__ == "__main__":
    main()
