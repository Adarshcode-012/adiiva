import logging
import os
import threading
import time
from uuid import uuid4

import httpx
from psycopg.types.json import Jsonb

from . import pipeline, usage
from .db import make_engine

MAX_ATTEMPTS = 3
logger = logging.getLogger(__name__)


class Conflict(Exception):
    pass


class Busy(Exception):
    pass


def enqueue(conn, request_id, topic, mode, parent=None):
    sql = conn.exec_driver_sql
    sql("SELECT pg_advisory_xact_lock(17,1)")
    row = (
        sql(
            """SELECT j.* FROM generation_keys g JOIN jobs j ON g.job_id=j.id
        WHERE request_id=%s""",
            (request_id,),
        )
        .mappings()
        .first()
    )
    if row:
        if (row["input"].strip().lower(), row["mode"], row["parent_id"]) != (
            topic.strip().lower(),
            mode,
            parent,
        ):
            raise Conflict
        return row["id"]
    job = sql(
        """SELECT id FROM jobs WHERE lower(trim(input))=lower(trim(%s)) AND mode=%s AND mode!='replay'
            AND status IN ('queued','running')""",
        (topic, mode),
    ).scalar()
    if not job and mode == "live":
        job = sql(
            """SELECT j.id FROM jobs j WHERE lower(trim(j.input))=lower(trim(%s))
            AND j.mode='live' AND j.status='complete' AND EXISTS (
                SELECT FROM jsonb_array_elements(j.report->'kept') item
                JOIN claims c ON c.claim_id=(item->>'claim_id')::bigint WHERE c.active
            ) ORDER BY j.created_at DESC LIMIT 1""",
            (topic,),
        ).scalar()
    if not job:
        if not os.getenv("ADIIVA_PRIVATE_GENERATION") == "1" and sql(
            "SELECT count(*) FROM jobs WHERE created_at>now()-interval '1 minute'"
        ).scalar_one() >= int(os.getenv("ADIIVA_JOBS_PER_MINUTE", "20")):
            raise Busy
        job = uuid4()
        sql(
            "INSERT INTO jobs(id,input,mode,parent_id) VALUES(%s,%s,%s,%s)",
            (job, topic, mode, parent),
        )
    sql("INSERT INTO generation_keys VALUES(%s,%s)", (request_id, job))
    return job


def reserve(engine):
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        job = (
            sql("""SELECT * FROM jobs WHERE (status='queued' AND ready_at<=now())
              OR (status='running' AND lease_until<=now())
              ORDER BY ready_at,created_at FOR UPDATE SKIP LOCKED LIMIT 1""")
            .mappings()
            .first()
        )
        if not job:
            return None
        key = job["id"]
        if job["status"] == "running":
            sql(
                """UPDATE attempts SET outcome='expired',ended_at=now()
            WHERE job_id=%s AND number=%s""",
                (key, job["attempts"]),
            )
        if job["attempts"] >= MAX_ATTEMPTS:
            sql(
                "UPDATE jobs SET status='failed',error='lease expired',lease_until=NULL WHERE id=%s",
                (key,),
            )
            return None
        attempt = sql(
            """UPDATE jobs SET status='running',attempts=attempts+1,
            lease_until=now()+interval '60 seconds' WHERE id=%s RETURNING attempts""",
            (key,),
        ).scalar_one()
        sql("INSERT INTO attempts(job_id,number) VALUES(%s,%s)", (key, attempt))
        return dict(job, attempts=attempt)


def adapter(handle):
    return handle.get_execution_options().get("fixture_schema", pipeline)


def run(engine, job):
    return adapter(engine).run(engine, job)


def publish(conn, *args):
    return adapter(conn).publish(conn, *args)


def finish(engine, job, report=None, error=None):
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        args = (job["id"], job["attempts"])
        locked = sql(
            """SELECT mode,input FROM jobs WHERE id=%s AND attempts=%s AND status='running'
                        AND lease_until>now() FOR UPDATE""",
            args,
        ).first()
        if not locked:
            return False
        mode = locked.mode
        if error:
            status = "queued" if job["attempts"] < MAX_ATTEMPTS else "failed"
        else:
            status = "complete"
            if mode == "replay":
                report["decision"] = "replay"
            else:
                adapter(conn).finish(conn, locked, mode, report, job)
        sql(
            """UPDATE jobs SET status=%s, report=%s, error=%s,lease_until=NULL,
            ready_at=now()+interval '2 seconds' * attempts WHERE id=%s""",
            (status, Jsonb(report) if report else None, error, job["id"]),
        )
        sql(
            """UPDATE attempts SET ended_at=clock_timestamp(),elapsed_s=extract(epoch FROM clock_timestamp()-started_at),model_calls=%s,outcome=%s WHERE job_id=%s AND number=%s""",
            (Jsonb(usage.calls.get() or []), error or status, *args),
        )
        return True


def renew(engine, job, stop):
    while not stop.wait(15):
        with engine.begin() as c:
            if not c.exec_driver_sql(
                """UPDATE jobs SET lease_until=now()+interval '60 seconds'
              WHERE id=%s AND status='running' AND attempts=%s AND lease_until>now()""",
                (job["id"], job["attempts"]),
            ).rowcount:
                return


def process_one(engine):
    job = reserve(engine)
    if not job:
        return False
    stop = threading.Event()
    heartbeat = threading.Thread(target=renew, args=(engine, job, stop), daemon=True)
    heartbeat.start()
    token = usage.calls.set([])
    try:
        report = run(engine, job)
        finish(engine, job, report)
    except (httpx.HTTPError, ValueError, RuntimeError, KeyError, OSError) as exc:
        finish(engine, job, error=type(exc).__name__)
    finally:
        stop.set()
        heartbeat.join()
        usage.calls.reset(token)
    return True


def main():
    engine = make_engine()
    while True:
        try:
            if not process_one(engine):
                time.sleep(0.5)
        except Exception:
            logger.exception("Job processing failed")
            time.sleep(2)


if __name__ == "__main__":
    main()
