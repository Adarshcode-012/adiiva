"""Export recorded candidate decisions and compare the same proposals across judges."""

import json
import sqlite3
from collections import Counter
from pathlib import Path

from adiiva.hosted import RATES

ROOT = Path("results")
SOURCE = Path(".local/quality")


def lines(name, rows):
    (ROOT / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf8")


def summarize(rows, db):
    calls = {}
    for stage in ("writer", "judge"):
        unique = {r["usage"][stage]["call"]: r["usage"][stage] for r in rows}
        times = []
        for key, record in unique.items():
            elapsed, response = db.execute(
                "SELECT elapsed,response FROM calls WHERE id=? AND status=200", (key,)
            ).fetchone()
            usage = json.loads(response)["usage"]
            assert usage["prompt_tokens"] == record["input_tokens"]
            assert usage["completion_tokens"] == record["output_tokens"]
            times.append(elapsed)
        (model,) = {r["model"] for r in unique.values()}
        data = {
            field: sum(r[field] for r in unique.values())
            for field in ("input_tokens", "output_tokens", "list_usd")
        }
        a, b = RATES[model]
        assert (
            abs(data["list_usd"] - (a * data["input_tokens"] + b * data["output_tokens"]) / 1e6)
            < 1e-8
        )
        calls[stage] = {
            **data,
            "model": model,
            "n": len(times),
            "mean_seconds": sum(times) / len(times),
        }
    kept = sum(r["decision"] == "kept" for r in rows)
    cost = sum(v["list_usd"] for v in calls.values())
    return {
        "calls": calls,
        "n": len(rows),
        "kept": kept,
        "pass_counts": Counter(k for r in rows for k, v in r["checks"].items() if v),
        "secondary": sum(
            bool(
                r["evidence"]["independent"]
                and r["evidence"]["secondary_url"]
                and r["checks"]["true"]
            )
            for r in rows
        ),
        "usd": cost,
        "usd_per_thousand": cost * 1000 / kept if kept else None,
    }


def main():
    archive = [
        json.loads(s) for s in Path("../ADIIVA-corrected/samples.jsonl").read_text().splitlines()
    ]
    assert len({r["topic"] for r in archive}) == 10
    assert all(r["cost"] and r["evidence"] and r["reasons"] for r in archive)
    lines("samples.jsonl", archive)
    paired = json.loads((SOURCE / "review.json").read_text())
    rows, other = [], []
    for second in paired:
        title = second["snapshot"]["title"]
        first = json.loads((SOURCE / (title + ".json")).read_text())
        assert first["snapshot"]["sha256"] == second["snapshot"]["sha256"]
        lookup = {r["text"]: r for r in second["items"]}
        assert len(lookup) == len(first["items"])
        for r in first["items"]:
            rows.append({"topic": title, **r})
            other.append({"topic": title, **lookup[r["text"]]})
    lines("hosted.jsonl", rows)
    lines("comparison.jsonl", other)
    accepted = [b for a, b in zip(rows, other, strict=True) if a["decision"] == "kept"]
    proxy = {
        "kept": len(accepted),
        "confirmed_both": sum(r["checks"]["true"] and r["checks"]["safe"] for r in accepted),
        "proxy_good": sum(r["decision"] == "kept" for r in other),
        "both_kept": sum(r["decision"] == "kept" for r in accepted),
    }
    with sqlite3.connect("file:.local/groq.sqlite3?mode=ro", uri=True) as db:
        summary = {
            "archive": Counter(r["decision"] for r in archive),
            "proxy": proxy,
            "120b": summarize(rows, db),
            "20b": summarize(other, db),
        }
    monthly = 730 * (0.0224 + 0.005) + 20 * 0.0912
    summary["scenario"] = {
        "hours": 730,
        "disk_gib": 20,
        "monthly_demo": monthly,
        "credit_months": 100 / monthly,
        "generation_monthly_floor": summary["120b"]["usd_per_thousand"] * 100 * 30,
        "generation_monthly_target": 0.50 * 100 * 30,
    }
    output = json.dumps(summary, indent=2)
    (ROOT / "submission.json").write_text(output + "\n")
    print(output)


if __name__ == "__main__":
    main()
