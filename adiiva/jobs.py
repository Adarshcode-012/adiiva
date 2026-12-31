import logging
import time
from uuid import uuid4

import httpx
from psycopg.types.json import Jsonb

from . import evidence, venus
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
        if (row["input"], row["mode"], row["parent_id"]) != (topic, mode, parent):
            raise Conflict
        return row["id"]
    job = sql(
        """SELECT id FROM jobs WHERE input=%s AND mode=%s AND mode!='replay'
            AND status IN ('queued','running')""",
        (topic, mode),
    ).scalar()
    if not job:
        if (
            sql("SELECT count(*) FROM jobs WHERE created_at>now()-interval '1 minute'").scalar_one()
            >= 20
        ):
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


def run(engine, job):
    if job["mode"] == "replay":
        with engine.connect() as conn:
            parent = conn.exec_driver_sql(
                "SELECT report FROM jobs WHERE id=%s", (job["parent_id"],)
            ).scalar_one()
        snap = parent["evidence"]
        candidate = venus.evaluate(parent["candidate"]["text"], snap)
        candidate["checks"]["new"] = parent["candidate"]["checks"]["new"]
    else:
        snap = evidence.collect(job["mode"])
        candidate = venus.generate(snap)
    return {
        "candidate": candidate,
        "evidence": snap,
        "version": venus.VERSION,
        "provider_calls": 0,
        "source_requests": 2 if job["mode"] == "live" else 0,
        "api_usd": 0,
        "compute_usd": None,
        "formula": "243 Earth days > 225 Earth days",
    }


def publish(conn, job_id, report):
    sql = conn.exec_driver_sql
    sql("SELECT pg_advisory_xact_lock(17,2)")
    found = sql("SELECT claim_id,active FROM claims WHERE signature=%s", (venus.CLAIM,)).first()
    candidate = report["candidate"]
    candidate["checks"]["new"] = found is None
    if found:
        return {"decision": "existing" if found.active else "withdrawn", "claim_id": found.claim_id}
    if not all(candidate["checks"].values()):
        return {"decision": "rejected"}
    batch = sql(
        "INSERT INTO verification_batches(state) VALUES('cleared') RETURNING batch_id"
    ).scalar_one()
    cid = sql(
        """INSERT INTO candidates(batch_id,origin,approved,job_id)
         VALUES(%s,'live',true,%s) RETURNING candidate_id""",
        (batch, job_id),
    ).scalar_one()
    claim = sql(
        """INSERT INTO claims(claim_id,age_band,risk,sentence,signature)
        VALUES(new_claim_id(1),3,0,%s,%s) RETURNING claim_id""",
        (candidate["text"], venus.CLAIM),
    ).scalar_one()
    sql(
        "INSERT INTO publishable_claims(claim_id,candidate_id,batch_id) VALUES(%s,%s,%s)",
        (claim, cid, batch),
    )
    sql("INSERT INTO topic_claims VALUES(1,1,%s),(2,1,%s)", (claim, claim))
    return {"decision": "kept", "claim_id": claim}


def finish(engine, job, report=None, error=None):
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        args = (job["id"], job["attempts"])
        if not sql(
            """SELECT 1 FROM jobs WHERE id=%s AND attempts=%s AND status='running'
                        AND lease_until>now() FOR UPDATE""",
            args,
        ).first():
            return False
        if error:
            status = "queued" if job["attempts"] < MAX_ATTEMPTS else "failed"
        else:
            status = "complete"
            if job["mode"] == "replay":
                report["decision"] = "replay"
            else:
                report.update(publish(conn, job["id"], report))
        sql(
            """UPDATE jobs SET status=%s, report=%s, error=%s,lease_until=NULL,
            ready_at=now()+interval '2 seconds' * attempts WHERE id=%s""",
            (status, Jsonb(report) if report else None, error, job["id"]),
        )
        sql(
            """UPDATE attempts SET ended_at=now(),outcome=%s WHERE job_id=%s AND number=%s""",
            (error or status, *args),
        )
        return True


def process_one(engine):
    job = reserve(engine)
    if not job:
        return False
    try:
        report = run(engine, job)
    except (httpx.HTTPError, evidence.EvidenceError) as exc:
        finish(engine, job, error=type(exc).__name__)
    else:
        finish(engine, job, report)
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
