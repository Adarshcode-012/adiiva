"""Capture public records or ingest a trusted, local response archive."""

import argparse
import hashlib
import json
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from psycopg.types.json import Jsonb

from adiiva import jobs
from adiiva.db import make_engine
from adiiva.topics import resolve
from tests.legacy import discovery


class Archive:
    def __init__(self, records):
        self.records = records
        self.calls = 0

    def get(self, url, **params):
        target = str(httpx.Request("GET", url, params=params).url)
        self.calls += 1
        if self.calls > 5 or target not in self.records:
            raise discovery.Abstain("missing_record")
        row = self.records[target]
        data = row["body"].encode()
        if len(data) > 8_000_000 or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise discovery.Abstain("damaged_record")
        return httpx.Response(200, content=data, request=httpx.Request("GET", target))


def capture(topics, output):
    def record(response):
        response.read()
        records[str(response.url)] = {
            "body": response.content.decode(),
            "sha256": hashlib.sha256(response.content).hexdigest(),
            "retrieved_at": datetime.now(UTC).isoformat(),
        }

    with httpx.Client(
        timeout=10,
        headers={"User-Agent": "ADIIVA/1 (https://github.com/Adarshcode-012/adiiva)"},
        event_hooks={"response": [record]},
    ) as http:
        client = discovery.Client(http)
        for topic in topics:
            client.calls = 0
            records = {}
            try:
                discovery.discover(client, topic)
            except discovery.Abstain as exc:
                print(topic, exc)
                continue
            print(json.dumps({"topic": topic, "records": records}), file=output, flush=True)


def ingest(engine, row):
    topic = row["topic"]
    if resolve(topic, fuzzy=False).topic or resolve(topic, fuzzy=False).choices:
        raise discovery.Abstain("reserved_topic")
    archive = Archive(row["records"])
    packet = discovery.discover(archive, topic)
    for proof in packet:
        stamp = datetime.fromisoformat(row["records"][proof["url"]]["retrieved_at"])
        if not 0 <= (datetime.now(UTC) - stamp).total_seconds() <= 86400 * 30:
            raise discovery.Abstain("stale_snapshot")
        proof["retrieved_at"] = stamp.isoformat()
    report = discovery.verify(packet)
    report["archive_reads"] = archive.calls
    key = uuid4()
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql(
            "INSERT INTO jobs(id,input,mode,status,attempts) VALUES(%s,%s,'live','complete',1)",
            (key, topic),
        )
        sql("INSERT INTO attempts(job_id,number) VALUES(%s,1)", (key,))
        report.update(jobs.publish(conn, key, report, None, topic))
        sql("UPDATE jobs SET report=%s WHERE id=%s", (Jsonb(report), key))
        sql(
            "UPDATE attempts SET outcome='complete',ended_at=clock_timestamp() WHERE job_id=%s",
            (key,),
        )
    return report["decision"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--capture", nargs="+", metavar="TOPIC")
    args = parser.parse_args()
    if args.capture:
        with args.archive.open("x", encoding="utf8") as f:
            capture(args.capture, f)
        return
    counts = Counter()
    start = time.monotonic()
    engine = make_engine()
    with args.archive.open(encoding="utf8") as f:
        for line in f:
            try:
                counts[ingest(engine, json.loads(line))] += 1
            except discovery.Abstain as exc:
                counts[str(exc)] += 1
    elapsed = time.monotonic() - start
    print(dict(counts), f"{elapsed:.2f}s, {counts['kept'] / elapsed:.2f} new facts/s")


if __name__ == "__main__":
    main()
