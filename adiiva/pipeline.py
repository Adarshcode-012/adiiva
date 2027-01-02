"""Hosted worker and publication checks. Legacy extractive routines support offline comparisons."""

import hashlib
import os
import re
import time
from functools import cache
from pathlib import Path

from . import articles, gates, policy, publication
from .articles import EvidenceError, normalize

VERSION = "groq-v2"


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


def check(doc, item):
    import numpy as np

    from . import gates

    text = item["text"]
    proof = item["evidence"]
    quote = proof["quote"]
    if not text or len(text) > 320:
        text = text[:320]
    entail = model("mobilebert-uncased-mnli")(quote, text)
    probabilities = np.exp(entail - entail.max())
    nli = float(probabilities[0] / probabilities.sum())
    toxicity = float((1 / (1 + np.exp(-model("toxic-bert")(text)))).max())
    age, risk = policy.audience(text)
    interest, difficulty = gates.features(text)

    def numbers(value):
        return re.findall(r"\b\d+(?:\.\d+)?\b", value)

    aligned = (
        doc["body"][proof["start"] : proof["end"]] == quote
        and proof["revision"] == doc["revision"]
        and numbers(text) == numbers(quote)
        and nli >= 0.72
    )
    errors = gates.rules(doc["title"], text, doc["kind"], aligned, True)
    if toxicity >= 0.10 or gates.unsafe(quote) or gates.unsafe(doc["title"]):
        errors["safe"] = "toxicity_or_source_risk"
    if len(item["text"]) > 140:
        errors["clear"] = "too_long"
    item.update(
        age_band=age,
        risk=risk,
        embedding=encode(text).tolist(),
        score=round(interest + nli - toxicity - difficulty / 5 + item["selection"] / 20, 5),
        metrics={
            "entailment": nli,
            "toxicity": toxicity,
            "interest": interest,
            "difficulty": difficulty,
        },
        reasons={
            "true": "pinned_span_numbers_and_mobilebert",
            "safe": "topic_rules_and_toxic_bert",
            "new": "pending_catalogue_check",
            "age": "word_and_length_profile",
            "fun": "multiple_interest_signals",
            "clear": "single_named_sentence",
            "neutral": "attribution_and_scope",
        },
    )
    gates.record(item, errors)
    item["states"]["new"] = "pending"
    item["checks"]["new"] = False


def novelty(sql, item):
    import numpy as np

    from .gates import conflict

    key = item["signature"]
    existing = sql("SELECT claim_id,active FROM claims WHERE signature=%s", (key,)).first()
    if existing:
        item["previous_claim_id"] = existing.claim_id
        return "existing" if existing.active else "withdrawn"
    vector = np.asarray(item["embedding"])
    for cid, other, embedding in sql(
        "SELECT claim_id,sentence,embedding FROM claims WHERE embedding IS NOT NULL"
    ):
        cosine = float(vector @ embedding)
        if conflict(other, item["text"]) or (
            cosine >= 0.87 and re.findall(r"\d+", other) != re.findall(r"\d+", item["text"])
        ):
            item["previous_claim_id"] = cid
            return "changed_value_review"
        if cosine >= 0.85:
            item["previous_claim_id"] = cid
            return "near_duplicate"
    return None


def generate(doc, writer=None):
    started = time.perf_counter()
    if (
        gates.unsafe(doc["title"])
        or policy.RESTRICTED.search(doc["body"][:350])
        or gates.POLITICAL.search(doc["body"][:350])
    ):
        return policy.abstain()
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
    from . import grounded

    if job["mode"] == "replay":
        with engine.connect() as c:
            prior = c.exec_driver_sql(
                "SELECT report FROM jobs WHERE id=%s", (job["parent_id"],)
            ).scalar_one()
        if prior.get("version") != VERSION or not prior.get("snapshot"):
            return policy.abstain()
        doc = prior["snapshot"]
    else:
        raw = job["input"]
        if job["mode"] != "live" or policy.RESTRICTED.search(raw) or not articles.appropriate(raw):
            return policy.abstain()
        match = articles.resolve(raw, fuzzy=False)
        if match.choices:
            return {**policy.abstain(), "choices": match.choices}
        doc = grounded.collect(raw)
    if job["mode"] == "replay":
        previous = prior.get("previous", [])
    else:
        with engine.connect() as c:
            previous = list(
                c.exec_driver_sql(
                    "SELECT sentence FROM claims WHERE subject_key=%s ORDER BY claim_id",
                    (normalize(doc["title"]),),
                ).scalars()
            )
    report = grounded.generate(doc, previous=previous)
    report["previous"] = previous
    if job["mode"] == "replay":
        report["source_requests"] = 0
    return report


def finish(conn, locked, mode, report, job):
    if report.get("decision") == "abstained":
        return
    if mode != "live" or report["version"] != VERSION:
        raise EvidenceError("Unexpected source")
    from . import gates

    sql = conn.exec_driver_sql
    doc = report["snapshot"]
    if hashlib.sha256(doc["body"].encode()).hexdigest() != doc["sha256"]:
        raise EvidenceError("Changed source")
    sql("SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (normalize(doc["title"]),))
    kept = []
    rejected = []
    topic = None
    for item in report["items"]:
        if not item.get("first_failure"):
            if set(item["checks"]) != set(gates.GATES) or not all(
                item["checks"][k] for k in gates.GATES if k != "new"
            ):
                raise EvidenceError("Incomplete approval")
            proof = item["evidence"]
            if (
                not all(item["checks"].values())
                or not proof.get("support")
                or proof["support"] != proof["quote"]
                or proof["revision"] != doc["revision"]
                or len(item["text"]) > 140
                or (item["metrics"]["surprising"] and not proof["independent"])
                or (
                    proof["independent"]
                    and (
                        proof["independent"] not in doc["secondary"]
                        or not proof["secondary_url"]
                        or doc.get("origins", {}).get(proof["independent"])
                        != proof["secondary_url"]
                    )
                )
            ):
                raise EvidenceError("Missing evidence")
        if item.get("first_failure") or len(kept) >= 10:
            if not item.get("first_failure"):
                item.update(decision="rejected", first_failure="rank", reason="below_top_ten")
            rejected.append(item)
            continue
        proof = item["evidence"]
        if (
            proof["quote"] != doc["body"][proof["start"] : proof["end"]]
            or proof["sha256"] != doc["sha256"]
        ):
            raise EvidenceError("Changed candidate")
        reason = novelty(sql, item)
        if reason:
            gates.record(item, {"new": reason})
            if reason == "changed_value_review":
                item["decision"] = "held"
            rejected.append(item)
            continue
        item["reasons"]["new"] = "unique_signature_and_embedding"
        gates.record(item, {})
        if not topic:
            topic = publication.topic_for(sql, locked.input, doc["title"], doc["body"][:300])
        item["claim_id"] = publication.add(sql, job["id"], topic, item)
        item.update(decision="kept", rank=len(kept) + 1)
        kept.append(item)
    for item in report["items"]:
        item.pop("embedding", None)
    report.update(kept=kept, rejected=rejected, decision="kept" if kept else "rejected")
