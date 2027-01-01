"""Measure concurrent leased workers over pinned articles with a fresh catalogue."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from adiiva import articles, jobs, models, pipeline
from scripts.measure import TOPICS
from tests.conftest import database


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("articles", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--workers", type=int, required=True)
    args = parser.parse_args()
    expected = {
        (r["topic"], r["signature"], r["decision"])
        for r in map(json.loads, args.samples.read_text(encoding="utf8").splitlines())
    }
    for name in models.MODELS:
        pipeline.model(name)
    schema = database.__wrapped__()
    engine = next(schema)

    def collect(topic):
        return json.loads((args.articles / (topic + ".json")).read_text())

    try:
        start = time.perf_counter()
        for topic in TOPICS:
            with engine.begin() as conn:
                jobs.enqueue(conn, uuid4(), topic, "live")
        with patch.object(articles, "collect", collect), ThreadPoolExecutor(args.workers) as pool:
            assert all(pool.map(lambda _: jobs.process_one(engine), TOPICS))
        elapsed = time.perf_counter() - start
        with engine.connect() as conn:
            rows = conn.exec_driver_sql(
                "SELECT input,report FROM jobs WHERE status='complete'"
            ).all()
            actual = {
                (topic, i["signature"], i["decision"])
                for topic, report in rows
                for i in report["items"]
            }
            kept = conn.exec_driver_sql("SELECT count(*) FROM claims WHERE active").scalar_one()
        print(
            json.dumps(
                {
                    "workers": args.workers,
                    "jobs": len(rows),
                    "candidates": len(actual),
                    "kept": kept,
                    "elapsed_s": elapsed,
                    "kept_s": kept / elapsed,
                    "same_decisions": expected == actual,
                }
            )
        )
        assert expected == actual and len(rows) == len(TOPICS)
    finally:
        next(schema, None)


if __name__ == "__main__":
    main()
