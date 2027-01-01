"""Evaluate real worker decisions on frozen documents in an isolated schema."""

import json
import sys
import time
from pathlib import Path
from uuid import uuid4

from adiiva import articles, jobs, pipeline, usage
from tests.conftest import database

TOPICS = (
    "Penguin",
    "Octopus",
    "Giraffe",
    "Elephant",
    "Tiger",
    "Dolphin",
    "Moon",
    "Venus",
    "Blue whale",
    "Giant panda",
)


def main():
    source, output = map(Path, sys.argv[1:])
    output.mkdir(parents=True, exist_ok=True)
    schema = database.__wrapped__()
    db = next(schema)
    started = time.perf_counter()
    try:
        with (output / "samples.jsonl").open("w", encoding="utf8") as stream:
            for topic in TOPICS:
                path = source / (topic + ".json")
                if not path.exists():
                    source.mkdir(exist_ok=True, parents=True)
                    path.write_text(json.dumps(articles.collect(topic)))
                doc = json.loads(path.read_text())
                with db.begin() as c:
                    jobs.enqueue(c, uuid4(), topic, "live")
                job = jobs.reserve(db)
                begin = time.perf_counter()
                calls = []
                token = usage.calls.set(calls)
                report = pipeline.generate(doc)
                before = {x["signature"] for x in report.get("items", [])}
                assert jobs.finish(db, job, report)
                usage.calls.reset(token)
                (output / (topic + ".usage.json")).write_text(json.dumps(calls))
                elapsed = time.perf_counter() - begin
                with db.connect() as c:
                    saved = c.exec_driver_sql(
                        "SELECT report FROM jobs WHERE id=%s", (job["id"],)
                    ).scalar_one()
                for row in saved.get("items", []):
                    print(
                        json.dumps(
                            {
                                "topic": topic,
                                "job": str(job["id"]),
                                "batch_seconds": elapsed,
                                "batch_input_tokens": sum(v["tokens"] for v in calls),
                                "version": saved["version"],
                                **row,
                            }
                        ),
                        file=stream,
                        flush=True,
                    )
                after = {x["signature"] for x in pipeline.generate(doc).get("items", [])}
                print(
                    json.dumps(
                        {
                            "topic": topic,
                            "revision": doc["revision"],
                            "kept": len(saved.get("kept", [])),
                            "count": len(before),
                            "overlap": len(before & after) / max(1, len(before | after)),
                            "elapsed": elapsed,
                        }
                    ),
                    flush=True,
                )
        print("evaluation_seconds", time.perf_counter() - started)
    finally:
        next(schema, None)


if __name__ == "__main__":
    main()
