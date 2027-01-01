"""Measure the real HTTP route in an isolated disposable PostgreSQL schema."""

import argparse
import asyncio
import json
import os
import secrets
import socket
import threading
import time
from collections import Counter
from uuid import uuid4

import httpx
import uvicorn
from alembic import command
from alembic.config import Config

from adiiva.api import create_app
from adiiva.db import make_engine
from adiiva.history import request_id

SEED = """
INSERT INTO verification_batches(batch_id,state) VALUES (1,'cleared');
INSERT INTO candidates(candidate_id,batch_id,origin,approved)
 SELECT n,1,'live',true FROM generate_series(1,100000) n;
INSERT INTO claims(claim_id,age_band,risk,sentence)
 SELECT n,3,0,'Synthetic fact '||n FROM generate_series(1,100000) n;
INSERT INTO publishable_claims(claim_id,candidate_id,batch_id)
 SELECT n,n,1 FROM generate_series(1,100000) n;
INSERT INTO topic_claims SELECT 1+(n-1)/100,1+(n-1)%100,n FROM generate_series(1,100000) n;
INSERT INTO topic_claims SELECT 2,100+n,n FROM generate_series(1,50) n;
ANALYZE claims; ANALYZE topic_claims;
"""


def percentiles(times):
    times = sorted(times)
    return {
        str(q): round(times[(q * len(times) - 1) // 100], 2) if times else None
        for q in (50, 95, 99)
    }


class TimedApp:
    def __init__(self, app):
        self.app = app
        self.times = []

    async def __call__(self, scope, receive, send):
        start = time.perf_counter()
        await self.app(scope, receive, send)
        if scope["type"] == "http":
            self.times.append((time.perf_counter() - start) * 1000)


async def exercise(url, rate, duration, app):
    app.times.clear()
    limits = httpx.Limits(max_connections=32, max_keepalive_connections=32)
    readers = [str(uuid4()) for _ in range(100)]
    seen = set()
    times = []
    status = Counter()
    duplicates = 0
    pending = set()
    async with httpx.AsyncClient(base_url=url, trust_env=False, limits=limits, timeout=5) as client:

        async def fetch(i, due):
            nonlocal duplicates
            reader = readers[i % 100]
            payload = {
                "reader_id": reader,
                "request_id": str(request_id()),
                "topic": "Venus" if i // 100 % 2 == 0 else "Solar System",
                "safety": "strict",
                "band": "6-8",
                "limit": 3,
            }
            try:
                response = await client.post(
                    "/v1/fetch", json=payload, headers={"X-Reader-Token": app.reader_key}
                )
                times.append((time.perf_counter() - due) * 1000)
                if not response.is_success:
                    status[str(response.status_code)] += 1
                    return
                body = response.json()
                status[body["status"]] += 1
                for fact in body["facts"]:
                    key = reader, fact["claim_id"]
                    duplicates += int(key in seen)
                    seen.add(key)
            except httpx.HTTPError:
                status["transport_error"] += 1

        start = time.perf_counter()
        for i in range(rate * duration):
            due = start + i / rate
            await asyncio.sleep(max(0, due - time.perf_counter()))
            if len(pending) >= 32 or time.perf_counter() - due > 0.05:
                status["dropped"] += 1
                continue
            task = asyncio.create_task(fetch(i, due))
            pending.add(task)
            task.add_done_callback(pending.discard)
        await asyncio.gather(*pending)
        elapsed = time.perf_counter() - start
    if sum(status.values()) != rate * duration:
        raise RuntimeError("Unaccounted requests")
    return {
        "target": rate,
        "duration": duration,
        "elapsed": round(elapsed, 3),
        "successful_per_second": round((status["ok"] + status["empty"]) / elapsed, 1),
        "outcomes": dict(status),
        "duplicates": duplicates,
        "facts": len(seen),
        "ms": percentiles(times),
        "server_ms": percentiles(app.times),
        "server_count": len(app.times),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 60:
        parser.error("Choose a duration of 1 to 60 seconds")
    url = os.environ["TEST_DATABASE_URL"]
    schema = "bench_" + uuid4().hex
    admin = make_engine(url)
    with admin.begin() as c:
        c.exec_driver_sql(f"CREATE SCHEMA {schema}")
    db = make_engine(
        url, connect_args={"options": f"-csearch_path={schema}"}, pool_size=6, max_overflow=4
    )
    try:
        with db.begin() as c:
            cfg = Config("alembic.ini")
            cfg.attributes["connection"] = c
            command.upgrade(cfg, "head")
            c.connection.driver_connection.execute(SEED)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            secret = secrets.token_hex(24)
            app = TimedApp(create_app(db, secret))
            app.reader_key = secret
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.1)
                if not server.started:
                    raise RuntimeError("Server failed to start")
                endpoint = f"http://127.0.0.1:{sock.getsockname()[1]}"
                asyncio.run(exercise(endpoint, 10, 1, app))
                results = [
                    asyncio.run(exercise(endpoint, r, args.seconds, app))
                    for r in (10, 25, 50, 100, 250, 2000)
                ]
                print(json.dumps(results, indent=2))
            finally:
                server.should_exit = True
                thread.join(timeout=15)
    finally:
        db.dispose()
        with admin.begin() as c:
            c.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin.dispose()


if __name__ == "__main__":
    main()
