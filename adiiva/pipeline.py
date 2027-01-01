"""Build an extractive batch, with a pinned sentence and cost trace per proposal."""

import hashlib
import os
import re
import time
from functools import cache
from pathlib import Path

from . import articles, policy, publication
from .articles import EvidenceError, normalize

VERSION = "article-v1"


@cache
def model(name):
    from .models import load

    return load(Path(os.getenv("ADIIVA_MODELS", ".local/models")), name, False)


def encode(text):
    import numpy as np

    vector = model("all-MiniLM-L6-v2")(text).mean(axis=0)
    return vector / np.linalg.norm(vector)


def draft(doc, writer=None):
    topic = doc["title"]
    work = []
    rows = articles.select(doc, topic)
    if not rows:
        return []
    vector = encode(topic)
    for row in rows:
        quoted = row["quote"]
        similarity = float(vector @ encode(quoted))
        priority = articles.salience(row, topic) + similarity
        work.append((priority, row))
    candidates = []
    for score, row in sorted(work, key=lambda r: -r[0])[:15]:
        quote = row["quote"]
        if writer is None:
            text = quote
            usage = {"writer": "all-MiniLM-L6-v2 (extractive)"}
        else:
            text, usage = writer(topic, quote)
        canonical = " ".join(re.findall(r"\w+", normalize(text)))
        candidate = {
            "text": text,
            "claim": {
                "subject": topic,
                "source_sentence": row["id"],
                "predicate": canonical,
                "quantities": re.findall(r"\b\d+(?:\.\d+)?\b", text),
            },
            "signature": hashlib.sha256(canonical.encode()).hexdigest(),
            "evidence": {
                **row,
                **{k: doc[k] for k in ("url", "publisher", "license", "revision", "sha256")},
            },
            "selection": round(score, 5),
            "usage": usage,
        }
        candidates.append(candidate)
    return candidates


def check(doc, candidate):
    candidate.update(
        decision="rejected", first_failure="true", reasons={"true": "verification_pending"}
    )


def generate(doc, writer=None):
    started = time.perf_counter()
    items = draft(doc, writer)
    for item in items:
        check(doc, item)
    items.sort(key=lambda c: -c.get("score", 0))
    elapsed = time.perf_counter() - started
    for item in items:
        item["cost"] = {
            "provider_usd": 0,
            "elapsed_share_s": elapsed / len(items),
            "compute_usd": None,
        }
    return {
        "version": VERSION,
        "snapshot": doc,
        "items": items,
        "source_requests": doc["requests"],
        "api_usd": 0,
        "elapsed_s": elapsed,
        "decision": "abstained" if not items else "checked",
        "reason": "no_candidates" if not items else None,
    }


def run(engine, job):
    if job["mode"] == "replay":
        with engine.connect() as conn:
            prior = conn.exec_driver_sql(
                "SELECT report FROM jobs WHERE id=%s", (job["parent_id"],)
            ).scalar_one()
        if prior.get("version") != VERSION:
            return policy.abstain()
        result = generate(prior["snapshot"])
        result["source_requests"] = 0
        return result
    raw = job["input"]
    if job["mode"] != "live" or policy.RESTRICTED.search(raw) or not articles.appropriate(raw):
        return policy.abstain()
    try:
        return generate(articles.collect(raw))
    except EvidenceError as exc:
        return {**policy.abstain(), "reason": str(exc)}


def finish(conn, locked, mode, report, job):
    if report.get("decision") == "abstained":
        return
    if mode != "live" or report["version"] != VERSION:
        raise EvidenceError("Unexpected source")
    sql = conn.exec_driver_sql
    kept = []
    rejected = []
    topic = None
    for item in report["items"]:
        if item.get("first_failure") or len(kept) >= 10:
            if not item.get("first_failure"):
                item.update(decision="rejected", first_failure="rank", reason="below_top_ten")
            rejected.append(item)
            continue
        if not topic:
            topic = publication.topic_for(sql, locked.input, report["snapshot"]["title"])
        item["claim_id"] = publication.add(sql, job["id"], topic, item)
        item.update(decision="kept", rank=len(kept) + 1)
        kept.append(item)
    report.update(kept=kept, rejected=rejected, decision="kept" if kept else "rejected")
