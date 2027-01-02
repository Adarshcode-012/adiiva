"""Score only completed production votes and retain partial coverage on rate limits."""

import json
import os
from pathlib import Path

from adiiva import hosted
from scripts.assignment import examples, negatives
from scripts.unseen import controls


def main():
    os.environ["ADIIVA_STOP_ON_LIMIT"] = "1"
    groups = {
        "pass": [("all", True, row) for row in examples()],
        "fail": [
            (case["expected"], False, row)
            for case, row in zip(negatives(), examples(True), strict=True)
        ],
        "controls": list(controls()),
    }
    report = {"model": hosted.JUDGE, "groups": {}}
    for name, cases in groups.items():
        out = report["groups"][name] = {"total": len(cases), "votes": [], "errors": []}
        for start in range(0, len(cases), 5):
            batch = cases[start : start + 5]
            try:
                for (axis, wanted, row), v in zip(
                    batch, hosted.judge([x[2] for x in batch]), strict=True
                ):
                    passed = not v["failures"] if axis == "all" else axis not in v["failures"]
                    out["votes"].append(
                        {
                            "candidate": row["candidate"],
                            "axis": axis,
                            "expected": wanted,
                            "correct": passed == wanted,
                            "failures": v["failures"],
                            "reasons": v["reasons"],
                            "usage": v["usage"],
                        }
                    )
            except RuntimeError as e:
                if str(e) == "Quota limited":
                    os.environ["ADIIVA_CACHE_ONLY"] = "1"
                out["errors"].append(
                    [
                        start,
                        str(e) if str(e) in ("Cache miss", "Quota limited") else type(e).__name__,
                    ]
                )
            out["correct"] = sum(x["correct"] for x in out["votes"])
            Path("results/audit.json").write_text(json.dumps(report, indent=2) + "\n")
            print(name, out["correct"], len(out["votes"]), out["total"], out["errors"], flush=True)
    if any(x["correct"] != x["total"] for x in report["groups"].values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
