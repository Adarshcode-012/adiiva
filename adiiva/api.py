import os
import secrets
from difflib import get_close_matches
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import DBAPIError, OperationalError

from . import access, gates, history, jobs
from . import articles as discovery
from .db import make_engine
from .topics import ALIASES, LABELS, lookup, resolve

RequestKey = Annotated[UUID, Header(alias="Idempotency-Key")]
auth = HTTPBearer()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Generation(Input):
    topic: str = Field(min_length=1, max_length=80)
    mode: Literal["fixture", "live"] = "live"


class Fetch(Input):
    reader_id: UUID
    request_id: UUID
    topic: str = Field(min_length=1, max_length=80)
    band: Literal["6-8", "9-12"]
    safety: Literal["standard", "strict"]
    limit: int = Field(default=10, ge=1, le=10, strict=True)


class Erasure(Input):
    reader_id: UUID


class Withdrawal(Input):
    reason: str = Field(min_length=1, max_length=300)


def create_app(engine=None, token=None):
    engine = engine or make_engine()
    token = token or os.environ["REVIEW_TOKEN"]
    if len(token) < 24 or not token.isascii():
        raise ValueError("Use a random ASCII review token of at least 24 characters")
    import asyncio
    import logging
    from contextlib import asynccontextmanager

    def cleanup():
        with engine.begin() as conn:
            return history.prune(conn)

    async def maintain():
        while True:
            await asyncio.sleep(5)
            try:
                while await asyncio.to_thread(cleanup) == 10000:
                    await asyncio.sleep(0.05)
            except DBAPIError:
                logging.getLogger(__name__).warning("Receipt cleanup deferred")

    @asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(maintain())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    app = FastAPI(lifespan=lifespan, title="ADIIVA · Verified facts", version="0.1.0")

    sessions = access.Access(os.getenv("ADIIVA_READER_SECRET") or token)

    @app.post("/v1/readers")
    def reader_session(request: Request):
        sessions.limit(request.client.host if request.client else "unknown", 30)
        return JSONResponse(
            {k: str(v) for k, v in sessions.issue().items()}, headers={"Cache-Control": "no-store"}
        )

    def authorize(request, reader=None):
        credential = request.headers.get("X-Reader-Token")
        if credential and secrets.compare_digest(credential.encode(), token.encode()):
            sessions.limit(("app", reader), 6000)
            return
        sessions.verify(credential, reader)

    def reviewer(credentials: Annotated[HTTPAuthorizationCredentials, Depends(auth)]):
        if not secrets.compare_digest(credentials.credentials.encode(), token.encode()):
            raise HTTPException(403, "Invalid reviewer token")

    protected = [Depends(reviewer)]
    private = os.getenv("ADIIVA_PRIVATE_GENERATION") == "1"
    invite = os.getenv("DEMO_TOKEN", "")

    def demo(request: Request, credentials: Annotated[HTTPAuthorizationCredentials, Depends(auth)]):
        if secrets.compare_digest(credentials.credentials.encode(), token.encode()):
            return
        if not invite or not secrets.compare_digest(
            credentials.credentials.encode(), invite.encode()
        ):
            raise HTTPException(403, "Invalid demo invitation")
        reader = sessions.verify(request.headers.get("X-Reader-Token"))
        if request.method == "POST":
            sessions.limit(("generate", reader), 2)
        return reader

    demo_access = [Depends(demo)]

    @app.exception_handler(jobs.Conflict)
    def conflict(request, exc):
        return JSONResponse(
            {"detail": "Request ID was already used with different parameters"}, 409
        )

    @app.exception_handler(jobs.Busy)
    def busy(request, exc):
        return JSONResponse({"detail": "Generation limit reached"}, 429)

    @app.exception_handler(OperationalError)
    def unavailable(request, exc):
        return JSONResponse({"detail": "Database unavailable"}, 503)

    app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(Path(__file__).with_name("index.html"))

    @app.get("/health")
    def health():
        with engine.connect() as c:
            c.exec_driver_sql("SELECT 1 FROM jobs LIMIT 1")
        return {"status": "ready"}

    fixture = engine.get_execution_options().get("fixture_schema")
    if fixture:
        fixture.mount(app, protected)

    @app.post("/v1/generations", status_code=202, dependencies=demo_access)
    def generate(data: Generation, key: RequestKey):
        resolution = resolve(data.topic, fuzzy=False)
        if resolution.choices:
            raise HTTPException(422, "Choose a meaning from " + ", ".join(resolution.choices))
        topic = resolution.topic
        if data.mode == "fixture" and not engine.get_execution_options().get("fixture_schema"):
            raise HTTPException(422, "Fixtures are disabled")
        name = discovery.normalize(data.topic)
        can_discover = (
            topic is None
            and name not in {"unknown", "mercury"}
            and discovery.appropriate(name)
            and not get_close_matches(name, ALIASES, n=1, cutoff=0.76)
        )
        if topic != 1 and (
            data.mode != "live" or not (can_discover or topic is not None and topic < 40)
        ):
            raise HTTPException(
                422, "Choose a supported topic and live mode. Fixtures cover Venus only."
            )
        with engine.begin() as c:
            return {"job_id": jobs.enqueue(c, key, data.topic, data.mode)}

    @app.get("/v1/jobs/{job_id}", dependencies=demo_access)
    def review(job_id: UUID):
        with engine.connect() as c:
            row = c.exec_driver_sql("SELECT * FROM jobs WHERE id=%s", (job_id,)).mappings().first()
            if not row:
                raise HTTPException(404, "Unknown job")
            ledger = (
                c.exec_driver_sql(
                    "SELECT * FROM attempts WHERE job_id=%s ORDER BY number", (job_id,)
                )
                .mappings()
                .all()
            )
            report = row["report"]
            if report and report.get("kept") and row["mode"] == "live":
                active = set(
                    c.exec_driver_sql(
                        "SELECT claim_id FROM claims WHERE active AND claim_id=ANY(%s)",
                        ([x["claim_id"] for x in report["kept"]],),
                    ).scalars()
                )
                for field in ("items", "kept"):
                    report[field] = [
                        x
                        for x in report[field]
                        if x.get("decision") != "kept" or x["claim_id"] in active
                    ]
                if not report["kept"]:
                    report["decision"] = "withdrawn"
            return {**row, "ledger": [dict(e) for e in ledger]}

    @app.post("/v1/runs/{job_id}/replay", status_code=202, dependencies=protected)
    def replay(job_id: UUID, key: RequestKey):
        with engine.begin() as c:
            parent = c.exec_driver_sql(
                "SELECT input,status FROM jobs WHERE id=%s", (job_id,)
            ).first()
            if not parent:
                raise HTTPException(404, "Unknown job")
            if parent.status != "complete":
                raise HTTPException(409, "Run is incomplete")
            return {"job_id": jobs.enqueue(c, key, parent.input, "replay", job_id)}

    @app.post("/v1/admin/claims/{claim_id}/withdraw", dependencies=protected)
    def withdraw(claim_id: int, data: Withdrawal):
        with engine.begin() as c:
            row = (
                c.exec_driver_sql(
                    """UPDATE claims SET active=false,
                withdrawn_reason=coalesce(withdrawn_reason,%s),withdrawn_at=coalesce(withdrawn_at,now())
                WHERE claim_id=%s RETURNING claim_id,withdrawn_reason,withdrawn_at""",
                    (data.reason, claim_id),
                )
                .mappings()
                .first()
            )
            if not row:
                raise HTTPException(404, "Unknown claim")
            return dict(row)

    @app.post("/v1/admin/prune-receipts", dependencies=protected)
    def prune_receipts():
        with engine.begin() as c:
            return {"removed": history.prune(c)}

    @app.post("/v1/request-id")
    def issue(request: Request):
        authorize(request)
        return {"request_id": history.request_id(), "expires_in": history.WINDOW}

    @app.post("/v1/admin/erase-reader", dependencies=protected)
    def erase_reader(data: Erasure):
        with engine.begin() as c:
            history.erase(c, data.reader_id)
        return {"status": "retired"}

    def prepare(c, raw, status):
        reply = {"status": status, "facts": []}
        if private:
            return reply
        if not discovery.appropriate(raw) or gates.unsafe(raw):
            return reply
        name = discovery.normalize(raw)
        latest = c.exec_driver_sql(
            """SELECT status FROM jobs WHERE lower(trim(input))=%s AND mode='live'
            AND created_at>now()-interval '30 minutes' ORDER BY created_at DESC LIMIT 1""",
            (name,),
        ).scalar()
        if latest in ("complete", "failed"):
            return {**reply, "state": "unavailable"}
        if not latest:
            from uuid import uuid4

            jobs.enqueue(c, uuid4(), raw.strip(), "live")
        return {**reply, "state": "preparing", "retry_after": 5}

    @app.get("/v1/topics")
    def available_topics(
        band: Literal["6-8", "9-12"] | None = None,
        safety: Literal["strict", "standard"] = "standard",
    ):
        ages = {"6-8": [1, 3], "9-12": [2, 3], None: [1, 2, 3]}
        with engine.connect() as c:
            rows = c.exec_driver_sql(
                """SELECT DISTINCT t.topic_id, s.label FROM topic_claims t
                   JOIN claims c USING (claim_id)
                   LEFT JOIN subjects s ON s.id=t.topic_id
                   WHERE c.active AND (c.expires_at IS NULL OR c.expires_at>now())
                   AND c.age_band=ANY(%s) AND c.risk<=%s""",
                (ages[band], int(safety == "standard")),
            )
            names = {LABELS.get(key, label) for key, label in rows}
        return {"topics": sorted(filter(None, names), key=str.casefold)}

    @app.post("/v1/fetch")
    def fetch(data: Fetch, request: Request):
        authorize(request, data.reader_id)
        match = resolve(data.topic, fuzzy=False)
        if match.choices:
            return {"status": "ambiguous", "choices": match.choices, "facts": []}
        topic = match.topic
        band = 1 if data.band == "6-8" else 2
        risk = 0 if data.safety == "strict" else 1
        try:
            with engine.begin() as c:
                if not topic:
                    found = lookup(c, data.topic)
                    if found.choices:
                        return {"status": "ambiguous", "choices": found.choices, "facts": []}
                    topic = found.topic
                    if not topic:
                        return prepare(c, data.topic, "unknown_topic")
                result = c.exec_driver_sql(
                    "SELECT deliver(%s,%s,%s,%s,%s,%s)",
                    (data.reader_id, data.request_id, topic, band, risk, data.limit),
                ).scalar_one()
                if not result["facts"]:
                    status = c.exec_driver_sql(
                        """SELECT CASE WHEN count(*)=0 THEN 'missing'
                     WHEN bool_or(age_band IN (%s,3) AND risk<=%s) THEN 'exhausted' ELSE 'filtered' END
                     FROM topic_claims JOIN claims USING(claim_id)
                     WHERE topic_id=%s AND active AND (expires_at IS NULL OR expires_at>now())""",
                        (band, risk, topic),
                    ).scalar()
                    result["state"] = status
                    if status == "missing" and topic in LABELS:
                        from .publication import GROUPS

                        if topic < 40 and topic != 2:
                            return prepare(c, LABELS[topic], "empty")
                        for key, group in GROUPS.items():
                            if group == topic:
                                reply = prepare(c, LABELS[key], "empty")
                                if reply.get("state") == "preparing":
                                    return reply
        except DBAPIError as exc:
            code = getattr(exc.orig, "sqlstate", None)
            if code == "P0001":
                raise jobs.Conflict from exc
            if code in {"P0410", "P0422"}:
                raise HTTPException(int(code[2:]), exc.orig.diag.message_primary) from exc
            raise
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    return app
