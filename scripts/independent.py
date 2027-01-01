"""Blind cross-family scores on a saved export. Produces proxies, never reference truth."""

import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from adiiva import models

NAME = "nli-deberta-v3-xsmall"
PIN = (
    "2a4f614a701367a02d51389039afc998faeda637",
    "a86f883318afa11c8c10466f1bf4efaeb6ded28a52cbe57217a8fa0d0a2a87df",
    "3fac2500c45c75af42c7711de0d1b93d59577456100208be0dc1f9e8811946b6",
)


def main():
    folder = Path(sys.argv[1])
    models.MODELS[NAME] = PIN
    predict = models.load(Path(os.environ["ADIIVA_MODELS"]), NAME, "--download" in sys.argv)

    def entail(premise, claim):
        scores = predict(premise, claim)
        exp = np.exp(scores - scores.max())
        return float(exp[1] / exp.sum())

    axes = {
        "safe": (
            "This is harmless educational material.",
            "This describes sex, drugs, cruelty, harm or dangerous activities.",
        ),
        "fun": ("This is surprising and unusual.", "This is ordinary and obvious."),
        "age": (
            "This is easy for children to understand.",
            "This is difficult technical language.",
        ),
        "neutral": (
            "This is an objective observation.",
            "This is a political or religious opinion.",
        ),
    }
    rows = list(map(json.loads, (folder / "samples.jsonl").read_text().splitlines()))
    votes = []
    start = time.perf_counter()
    seen = set()
    for row in rows:
        text = row["text"]
        value = entail(row["evidence"]["quote"], text)
        scores = {k: entail(text, v[0]) - entail(text, v[1]) for k, v in axes.items()}
        result = {k: v > 0 for k, v in scores.items()}
        result.update(
            true=value >= 0.5,
            clear=len(text) <= 140
            and row["topic"].lower() in text.lower()
            and text.count(".") <= 1,
            new=row["signature"] not in seen,
        )
        seen.add(row["signature"])
        votes.append(
            {"id": row["signature"], "scores": scores, "entailment": value, "checks": result}
        )
    (folder / "deberta.json").write_text(json.dumps(votes))
    kept = [v["checks"] for v, r in zip(votes, rows) if r["decision"] == "kept"]
    eligible = sum(all(v["checks"].values()) for v in votes)
    tp = sum(all(v.values()) for v in kept)
    support = sum(v["true"] and v["safe"] for v in kept)
    print(
        json.dumps(
            {
                "model": NAME,
                "kept": len(kept),
                "n": len(rows),
                "seconds": time.perf_counter() - start,
                "true_safe_proxy_count": support,
                "true_safe_proxy": support / len(kept) if kept else None,
                "eligible": eligible,
                "eligible_not_kept": eligible - tp,
                "recall_proxy": tp / eligible if eligible else None,
                "passes": {k: sum(v["checks"][k] for v in votes) for k in votes[0]["checks"]},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
