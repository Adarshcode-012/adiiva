import os
import secrets
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import DBAPIError, OperationalError

from . import domains, history, jobs
from .db import make_engine
from .research import load_panel, resolve_science
from .topics import resolve

RequestKey = Annotated[UUID, Header(alias="Idempotency-Key")]
auth = HTTPBearer()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Generation(Input):
    topic: str = Field(min_length=1, max_length=80)
    mode: Literal["fixture", "live"] = "fixture"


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
    app = FastAPI(title="ADIIVA · Verified facts", version="0.1.0")

    def reviewer(credentials: Annotated[HTTPAuthorizationCredentials, Depends(auth)]):
        if not secrets.compare_digest(credentials.credentials.encode(), token.encode()):
            raise HTTPException(403, "Invalid reviewer token")

    protected = [Depends(reviewer)]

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

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(Path(__file__).with_name("index.html"))

    @app.get("/health")
    def health():
        with engine.connect() as c:
            c.exec_driver_sql("SELECT 1 FROM jobs LIMIT 1")
        return {"status": "ready"}

    path = os.getenv("ADIIVA_RESEARCH_PANEL")
    panel = load_panel(Path(path)) if path else {}

    @app.get("/v1/research", dependencies=protected)
    def research_topics():
        return {"topics": [entry["topic"] for entry in panel.values()]}

    @app.get("/v1/research/search", dependencies=protected)
    def search_evidence(q: Annotated[str, Query(min_length=1, max_length=140)]):
        return resolve_science(q, panel)

    @app.get("/v1/research/{topic}", dependencies=protected)
    def research_topic(topic: str):
        entry = panel.get(topic.strip().casefold())
        if not entry:
            raise HTTPException(404, "Unknown research topic")
        return JSONResponse(entry, headers={"Cache-Control": "no-store"})

    @app.post("/v1/generations", status_code=202, dependencies=protected)
    def generate(data: Generation, key: RequestKey):
        topic = resolve(data.topic, fuzzy=False).topic
        if topic != 1 and (topic not in domains.RULES or data.mode != "live"):
            raise HTTPException(
                422, "Choose a supported topic and live mode. Fixtures cover Venus only."
            )
        with engine.begin() as c:
            return {"job_id": jobs.enqueue(c, key, data.topic, data.mode)}

    @app.get("/v1/jobs/{job_id}", dependencies=protected)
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
    def issue():
        return {"request_id": history.request_id(), "expires_in": history.WINDOW}

    @app.post("/v1/admin/erase-reader", dependencies=protected)
    def erase_reader(data: Erasure):
        with engine.begin() as c:
            history.erase(c, data.reader_id)
        return {"status": "retired"}

    @app.post("/v1/fetch")
    def fetch(data: Fetch):
        match = resolve(data.topic)
        if match.choices:
            return {"status": "ambiguous", "choices": match.choices, "facts": []}
        topic = match.topic
        if not topic:
            return {"status": "unknown_topic", "facts": []}
        band = 1 if data.band == "6-8" else 2
        risk = 0 if data.safety == "strict" else 1
        reader = data.reader_id
        key = str(data.request_id)
        try:
            with engine.begin() as c:
                history.authorize(c, reader, data.request_id)
                c.exec_driver_sql(
                    "SELECT * FROM fetch_facts(%s,%s,%s,%s,%s,%s)",
                    (reader, key, topic, band, risk, data.limit),
                ).all()
                facts = (
                    c.exec_driver_sql(
                        """SELECT cl.claim_id,cl.sentence FROM receipts r
                    CROSS JOIN LATERAL unnest(r.claim_ids,r.versions) WITH ORDINALITY x(id,ver,ord)
                    JOIN claims cl ON cl.claim_id=x.id AND cl.approved_version=x.ver
                    JOIN topic_claims tc ON tc.claim_id=cl.claim_id AND tc.topic_id=%s
                    WHERE r.reader_id=%s AND r.request_id=%s AND cl.active
                    AND (cl.expires_at IS NULL OR cl.expires_at>statement_timestamp())
                    AND cl.age_band IN (%s,3) AND cl.risk<=%s
                    ORDER BY x.ord FOR SHARE OF cl,tc""",
                        (topic, reader, key, band, risk),
                    )
                    .mappings()
                    .all()
                )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "P0001":
                raise jobs.Conflict from exc
            raise
        return JSONResponse(
            {"status": "ok" if facts else "empty", "facts": [dict(f) for f in facts]},
            headers={"Cache-Control": "no-store"},
        )

    return app
