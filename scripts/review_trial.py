"""Compare the two judges on identical worker inputs without sharing a catalogue."""

import json
import time
from pathlib import Path
from uuid import uuid4

from adiiva import grounded, hosted, jobs
from scripts.compare_hosted import TOPICS
from tests.conftest import database


def main():
    fixture = database.__wrapped__()
    db = next(fixture)
    results = []
    try:
        for topic in TOPICS:
            path = Path(".local/quality", topic + ".json")
            for _ in range(360):
                if path.is_file():
                    try:
                        report = json.loads(path.read_text())
                        if report.get("choices") or "origins" in report.get("snapshot", {}):
                            break
                    except json.JSONDecodeError:
                        pass
                time.sleep(5)
            else:
                raise RuntimeError("Waiting for current worker trial: " + topic)
            if report.get("choices"):
                continue
            doc = report["snapshot"]
            trial = grounded.generate(doc, hosted.WRITER)
            assert sorted(x["signature"] for x in trial["items"]) == sorted(
                x["signature"] for x in report["items"]
            )
            with db.begin() as conn:
                jobs.enqueue(conn, uuid4(), doc["title"], "live")
            assert jobs.finish(db, jobs.reserve(db), trial)
            results.append(trial)
            print(topic, len(trial["items"]), len(trial["kept"]), flush=True)
            Path(".local/quality/review.json").write_text(json.dumps(results))
    finally:
        next(fixture, None)


if __name__ == "__main__":
    main()
