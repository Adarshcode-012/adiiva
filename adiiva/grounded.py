"""Source-bound hosted generation and adjudication."""

import hashlib
import re
import time

import httpx
from bs4 import BeautifulSoup

from . import articles, gates, hosted, policy

SOURCES = {
    "octopus": "https://www.nhm.ac.uk/discover/octopuses-keep-surprising-us-here-are-eight-examples-how.html",
    "moon": "https://science.nasa.gov/moon/facts/",
    "mercury (planet)": "https://science.nasa.gov/mercury/facts/",
}


def collect(topic):
    doc = articles.collect(topic)
    url = SOURCES.get(articles.normalize(topic)) or SOURCES.get(articles.normalize(doc["title"]))
    doc["secondary"] = []
    if url:
        doc["requests"] += 1
        response = httpx.get(url, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, "html.parser")
        for tag in soup.select(
            "script,style,nav,footer,template,[hidden],[aria-hidden=true],[style],sup"
        ):
            tag.decompose()
        for tag in soup.select("p,li"):
            text = " ".join(tag.get_text(" ", strip=True).split())
            doc["secondary"].extend(
                x
                for x in re.split(r"(?<=[.!?]) +", text)
                if 25 < len(x) < 350 and x.endswith((".", "!", "?"))
            )
        doc["publisher_url"] = url
    return doc


def terms(text):
    return {w[:5] for w in re.findall("[a-z0-9]+", text.lower()) if len(w) > 3}


def retrieve(doc, quote):
    keys = terms(quote)

    def relevance(s):
        return len(terms(s) & keys) / (1 + len(terms(s))) ** 0.5

    return sorted(dict.fromkeys(doc["secondary"]), key=relevance, reverse=True)[:2]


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
            sum(len(terms(s) & terms(p["quote"])) for s in retrieve(doc, p["quote"])),
            articles.focus(p["quote"], doc["title"]),
        )

    selected = sorted(rows, key=priority, reverse=True)[:10]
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
            "secondary_url": doc.get("publisher_url"),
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
