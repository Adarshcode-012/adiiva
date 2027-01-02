"""Run a source-backed batch with independent public evidence. No publication."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

from adiiva import grounded, hosted


def main():
    doc = json.loads(Path(sys.argv[1]).read_text())
    other = Path(sys.argv[2]).read_text(encoding="utf8")
    assert len(other) > 500
    source = sys.argv[3]
    proposals = hosted.write(doc["title"], doc["sentences"][:10])
    doc["secondary"] = re.split(r"(?<=[.!?])\s+", other.strip())
    rows = []
    for item in proposals:
        row = grounded.packet(doc, item)
        row["previous"] = [r["candidate"] for r in rows]
        rows.append(row)
    if "--calibrate" in sys.argv:

        def corrupt(text):
            m = re.search(r"\b(?:is|are|can|has|have|do|does)\b", text, re.IGNORECASE)
            if not m or re.search(r"\b(?:not|never|no)\b", text, re.IGNORECASE):
                return None
            return text[: m.end()] + " not" + text[m.end() :]

        controls = [
            dict(r, candidate=corrupt(r["candidate"]), previous=[])
            for r in rows
            if corrupt(r["candidate"])
        ]
        assert controls
        changed = list(hosted.judge(controls))
        original = list(hosted.judge(rows))
        print(
            json.dumps(
                {
                    "pairs": len(controls),
                    "original_true_pass": sum(
                        "true" not in v["failures"]
                        for r, v in zip(rows, original, strict=True)
                        if corrupt(r["candidate"])
                    ),
                    "negation_true_fail": sum("true" in v["failures"] for v in changed),
                },
                indent=2,
            )
        )
        return
    votes = list(hosted.judge(rows))
    Path(".local/context_trial.json").write_text(
        json.dumps({"proposals": proposals, "rows": rows, "votes": votes})
    )
    print(
        json.dumps(
            {
                "topic": doc["title"],
                "revision": doc["revision"],
                "secondary": source,
                "digest": hashlib.sha256(other.encode()).hexdigest(),
                "candidates": len(rows),
                "eligible_before_catalogue": sum(not x["failures"] for x in votes),
                "failed_axes": Counter(k for x in votes for k in x["failures"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
