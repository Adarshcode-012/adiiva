"""Summarize recorded usage, including malformed paid-equivalent responses."""

import json
import sqlite3
from collections import Counter, defaultdict

from adiiva.hosted import CACHE, RATES


def report():
    totals = defaultdict(Counter)
    with sqlite3.connect(CACHE) as db:
        for model, status, body, elapsed in db.execute(
            "select model,status,response,elapsed from calls"
        ):
            v = totals[model]
            v[str(status)] += 1
            v["seconds"] += elapsed
            usage = json.loads(body).get("usage")
            if usage:
                v["prompt"] += usage["prompt_tokens"]
                v["completion"] += usage["completion_tokens"]
            else:
                v["unmetered_responses"] += 1
    for model, v in totals.items():
        a, b = RATES[model]
        v["list_usd"] = (a * v["prompt"] + b * v["completion"]) / 1e6
    return totals


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
