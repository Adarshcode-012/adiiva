"""Compare list-price costs on the saved worker snapshots and decisions on the development set."""

import json
from pathlib import Path
from uuid import uuid4

from adiiva import grounded, hosted, jobs
from scripts.decisions import cases
from tests.conftest import database

TOPICS = ("Octopus", "Moon", "Mercury", "Mercury (planet)", "Mercury (element)")


def cost(reports):
    calls = {}
    kept = 0
    for report in reports:
        kept += len(report.get("kept", []))
        for item in report.get("items", []):
            for call in item["usage"].values():
                calls[call["call"]] = call
    usd = sum(c["list_usd"] for c in calls.values())
    return {
        "kept": kept,
        "cost_usd": usd,
        "per_thousand": 1000 * usd / kept if kept else None,
        "input": sum(c["input_tokens"] for c in calls.values()),
        "output": sum(c["output_tokens"] for c in calls.values()),
    }


def diagnostic(rows, model):
    votes = []
    for i in range(0, len(rows), 5):
        batch = rows[i : i + 5]
        try:
            group = list(hosted.judge(batch, model, evaluation=True))
        except ValueError:
            if len(batch) == 1:
                raise
            mid = len(batch) // 2
            group = diagnostic(batch[:mid], model) + diagnostic(batch[mid:], model)
        votes.extend(group)
    return votes


def regression(model):
    rows = [r for r in cases() if r["set"] == "brief"]
    history = {}
    packets = []
    for r in rows:
        previous = history.setdefault(r["topic"], [])
        packets.append(
            {"topic": r["topic"], "candidate": r["sentence"], "previous": previous.copy()}
        )
        previous.append(r["sentence"])
    votes = diagnostic(packets, model)
    pairs = list(zip(rows, votes, strict=True))
    errors = [r["sentence"] for r, v in pairs if (not v["failures"]) != (r["expected"] == "pass")]
    old = (
        json.loads(Path(".local/votes.json").read_text())
        if Path(".local/votes.json").exists()
        else []
    )
    misses = [r for r, v in zip(cases(), old) if r["expected"] != "pass" and not v["failures"]]
    retest = diagnostic(
        [{"topic": r["topic"], "candidate": r["sentence"], "previous": []} for r in misses], model
    )
    audit = [
        {
            "sentence": r["sentence"],
            "axis": r["expected"],
            "failed": r["expected"] in v["failures"],
            "reason": v["reasons"][r["expected"]],
        }
        for r, v in zip(misses, retest, strict=True)
    ]
    return {
        "old_misses": audit,
        "correct": len(rows) - len(errors),
        "n": len(rows),
        "errors": errors,
    }


def variant(reports):
    schema = database.__wrapped__()
    db = next(schema)
    out = []
    try:
        for r in reports:
            if "snapshot" not in r:
                continue
            doc = r["snapshot"]
            trial = grounded.generate(doc, hosted.WRITER)
            assert {x["signature"] for x in trial["items"]} == {x["signature"] for x in r["items"]}
            with db.begin() as c:
                jobs.enqueue(c, uuid4(), doc["title"], "live")
            assert jobs.finish(db, jobs.reserve(db), trial)
            out.append(trial)
        Path(".local/variant.json").write_text(json.dumps(out))
        return cost(out)
    finally:
        next(schema, None)


def main():
    reports = [json.loads(Path(".local", t + ".json").read_text()) for t in TOPICS]
    print("baseline", cost(reports), flush=True)
    rows = {}
    for model in [hosted.JUDGE, hosted.WRITER]:
        rows[model] = {
            "cost": cost(reports) if model == hosted.JUDGE else variant(reports),
            "development": regression(model),
        }
        print(model, rows[model]["cost"], rows[model]["development"]["correct"], flush=True)
        Path("results/comparison.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
