"""Run the production worker on pinned live discovery snapshots and account for all model usage."""

import json
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from adiiva import articles, grounded, history, hosted, jobs
from scripts.discovery import TOPICS
from tests.conftest import database

DIR = Path(".local/discovery")


def pinned(topic):
    return json.loads((DIR / (topic + ".json")).read_text())


def run_topic(db, topic):
    with db.begin() as conn:
        jid = jobs.enqueue(conn, uuid4(), topic, "live")
    for attempt in range(3):
        with patch.object(grounded, "collect", pinned):
            assert jobs.process_one(db)
        with db.begin() as conn:
            status, error, report = conn.exec_driver_sql(
                "SELECT status,error,report FROM jobs WHERE id=%s", (jid,)
            ).one()
        print(topic, status, error, flush=True)
        if status != "queued":
            break
        time.sleep(2 * (attempt + 1) + 0.25)
    if status != "complete" or "items" not in report:
        raise RuntimeError(f"Worker incomplete for {topic}")
    with db.begin() as conn:
        calls = conn.exec_driver_sql(
            "SELECT model_calls FROM attempts WHERE job_id=%s", (jid,)
        ).scalars()
        report["usage"] = {
            call["call"]: call for batch in calls for call in batch if "call" in call
        }
        if report["kept"]:
            tid = conn.exec_driver_sql(
                "SELECT subject_id FROM subject_names WHERE name=%s", (articles.normalize(topic),)
            ).scalar_one()
            response = conn.exec_driver_sql(
                "SELECT deliver(%s,%s,%s,2,1,10)", (uuid4(), history.request_id(), tid)
            ).scalar_one()
            assert [x["claim_id"] for x in response["facts"]] == [
                x["claim_id"] for x in report["kept"]
            ]
    assert len(report["items"]) > 10 and len(report["kept"]) <= 10
    assert [x["score"] for x in report["kept"]] == sorted(
        (x["score"] for x in report["kept"]), reverse=True
    )
    for item in report["items"]:
        assert all(c["call"] in report["usage"] for c in item["usage"].values())
    (DIR / (topic + ".report")).write_text(json.dumps(report))
    return report


def export(reports):
    totals = {}
    calls = {}
    rows = []
    output = ["# Published in the isolated worker trial"]
    for topic, r in zip(TOPICS, reports, strict=True):
        calls.update(r["usage"])
        doc = r["snapshot"]
        totals[topic] = {
            "candidates": len(r["items"]),
            "kept": len(r["kept"]),
            "independent_kept": sum(bool(x["evidence"]["independent"]) for x in r["kept"]),
        }
        output.append("## " + topic)
        for item in r["kept"]:
            proof = item["evidence"]
            assert all(item["checks"].values())
            assert proof["support"] == doc["body"][proof["start"] : proof["end"]]
            if proof["independent"]:
                assert doc["origins"][proof["independent"]] == proof["secondary_url"]
            output.append(
                f"{item['rank']}. {item['text']} [Primary source]({proof['url']})"
                + (f" · [Second source]({proof['secondary_url']})" if proof["independent"] else "")
            )
        rows.extend({"topic": topic, **x} for x in r["items"])
    kept = sum(t["kept"] for t in totals.values())
    usd = sum(c["list_usd"] for c in calls.values())
    by_model = {}
    for model in (hosted.WRITER, hosted.JUDGE):
        counts = {
            key: sum(c[key] for c in calls.values() if c["model"] == model)
            for key in ("input_tokens", "output_tokens")
        }
        by_model[model] = {**counts, "list_rates_per_million": hosted.RATES[model]}
    aggregate = {
        "topics": totals,
        "usage": by_model,
        "calls": len(calls),
        "kept": kept,
        "list_usd": usd,
        "per_thousand": 1000 * usd / kept if kept else None,
    }
    Path("results/catalogue.json").write_text(json.dumps(aggregate, indent=2) + "\n")
    folder = Path("../ADIIVA-corrected/catalogue")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "kept.md").write_text("\n\n".join(output) + "\n", encoding="utf8")
    (folder / "decisions.json").write_text(json.dumps(rows, indent=2))
    (folder / "calls.json").write_text(json.dumps(calls, indent=2))
    print(json.dumps(aggregate), flush=True)


def main():
    fixture = database.__wrapped__()
    db = next(fixture)
    try:
        export([run_topic(db, t) for t in TOPICS])
    finally:
        next(fixture, None)


if __name__ == "__main__":
    main()
