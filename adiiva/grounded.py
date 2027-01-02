"""Source-bound hosted generation and adjudication."""

import hashlib
import re
import time

from . import articles, gates, hosted, policy, publishers
from .publishers import retrieve, terms


def collect(topic):
    return publishers.enrich(articles.collect(topic))


def packet(doc, proposal):
    p = proposal["evidence"]
    rows = doc["sentences"]
    i = p["id"]
    if rows[i] != p or doc["body"][p["start"] : p["end"]] != p["quote"]:
        raise articles.EvidenceError("Invalid passage")
    return {
        "topic": doc["title"],
        "candidate": proposal["text"],
        "previous": [],
        "sources": {
            "primary": p["quote"],
            "before": rows[i - 1]["quote"][-240:] if i else "",
            "after": rows[i + 1]["quote"][:300] if i + 1 < len(rows) else "",
            "secondary": retrieve(doc, proposal["text"]),
        },
    }


def generate(doc, judge_model=hosted.JUDGE):
    from .pipeline import VERSION, encode

    start = time.monotonic()
    rows = [p for p in doc["sentences"] if 25 <= len(p["quote"]) <= 280]

    def priority(p):
        return (
            max(
                (
                    len(terms(s) & terms(p["quote"])) / (1 + len(terms(s) | terms(p["quote"])))
                    for s in retrieve(doc, p["quote"])
                ),
                default=0,
            ),
            articles.focus(p["quote"], doc["title"]),
        )

    selected = sorted(rows, key=priority, reverse=True)[:10]
    selected = [{**p, "related": retrieve(doc, p["quote"])[:2]} for p in selected]
    proposals = hosted.write(doc["title"], selected) if selected else []
    packets = [packet(doc, p) for p in proposals]
    items = []
    for p, row, v in zip(proposals, packets, hosted.judge(packets, judge_model), strict=True):
        text = p["text"]
        meta = {k: doc[k] for k in ("revision", "sha256", "url", "license", "publisher")}
        proof = {
            **p["evidence"],
            **meta,
            "support": v["support"],
            "independent": v["independent"],
            "secondary_url": doc.get("origins", {}).get(v["independent"], doc.get("publisher_url")),
        }
        canonical = " ".join(re.findall(r"\w+", articles.normalize(text)))
        age, risk = policy.audience(text)
        item = {
            "text": text,
            "claim": {"subject": doc["title"], "predicate": canonical},
            "signature": hashlib.sha256(canonical.encode()).hexdigest(),
            "evidence": proof,
            "reasons": v["reasons"],
            "age_band": age,
            "risk": risk,
            "score": float(bool(v["independent"])) + 1 - len(text) / 200,
            "usage": {"writer": p["usage"], "judge": v["usage"]},
            "metrics": {"surprising": v["surprising"]},
            "cost": {
                "provider_usd": 0,
                "list_usd": p["usage"]["list_usd"] / len(proposals)
                + v["usage"]["list_usd"] / v["batch_size"],
            },
        }
        gates.record(item, {k: v["reasons"][k] for k in v["failures"]})
        if not item["first_failure"]:
            item["embedding"] = encode(text).tolist()
        items.append(item)
    items.sort(key=lambda x: -x["score"])
    return {
        "version": VERSION,
        "snapshot": doc,
        "items": items,
        "source_requests": doc["requests"],
        "elapsed_s": time.monotonic() - start,
        "api_usd": 0,
        "decision": "checked",
    }
