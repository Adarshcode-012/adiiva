"""Aggregate saved decisions and blind local referee votes. Never consume model prose as code."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

from adiiva import articles, gates, pipeline


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def main():
    folder, documents = map(Path, sys.argv[1:])
    rows = lines(folder / "samples.jsonl")
    selected = {}
    for row in rows:
        key = row["topic"]
        if key not in selected or row["selection"] > selected[key]["selection"]:
            selected[key] = row
    duration = sum(v["batch_seconds"] for v in selected.values())
    keep = [i for i, row in enumerate(rows) if row["decision"] == "kept"]
    summary = {
        "topics": len(selected),
        "items": len(rows),
        "kept": len(keep),
        "rejected": sum(row["decision"] == "rejected" for row in rows),
        "held": sum(row["decision"] == "held" for row in rows),
        "batch_seconds": duration,
        "kept_per_second_cached": len(keep) / duration,
        "provider_usd_per_1000_kept": 1000
        * sum(r["cost"]["provider_usd"] for r in rows)
        / len(keep)
        if keep
        else None,
        "compute_usd": None,
        "failures": dict(Counter(r["first_failure"] for r in rows if r["first_failure"])),
    }
    votes = []
    writers = {}
    judges = {}
    for path in sorted(folder.glob("*.gguf.jsonl")):
        data = lines(path)
        refs = [r for r in data if r["task"] == "judge"]
        assert [r["index"] for r in refs] == list(range(len(rows)))
        assert all(len(r["bits"]) == 6 and set(r["bits"]) <= {"0", "1"} for r in refs)
        votes.append([r["bits"] for r in refs])
        judges[path.stem] = {
            "cases": len(refs),
            "votes": Counter(votes[-1]),
            "yes_by_axis": {
                axis: sum(bits[i] == "1" for bits in votes[-1])
                for i, axis in enumerate(gates.GATES[:-1])
            },
            "provider_usd": sum(r["usage"]["provider_usd"] for r in refs),
            "seconds": sum(r["usage"]["seconds"] for r in refs),
            "tokens": sum(r["usage"]["total_tokens"] for r in refs),
        }
        writers[path.stem] = [r for r in data if r["task"] == "write"]
    assert len(votes) >= 2
    writers["MiniLM extraction"] = [
        {"topic": r["topic"], "text": r["text"], "source": r["evidence"]["id"]}
        for r in selected.values()
    ]
    extraction = []
    for topic in selected:
        calls = json.loads((folder / (topic + ".usage.json")).read_text())
        extraction.append(
            [c for c in calls if c["model"] == "all-MiniLM-L6-v2"][
                : 1
                + len(
                    articles.select(json.loads((documents / (topic + ".json")).read_text()), topic)
                )
            ]
        )
    board = {}
    for name, outputs in writers.items():
        passes = Counter()
        seen = set()
        for entry in outputs:
            topic = entry["topic"]
            doc = json.loads((documents / (topic + ".json")).read_text())
            assert entry["source"] == selected[topic]["evidence"]["id"]
            item = {**selected[topic], "text": entry["text"]}
            pipeline.check(doc, item)
            normalized = articles.normalize(item["text"])
            item["checks"]["new"] = normalized not in seen
            seen.add(normalized)
            passes.update({key: int(ok) for key, ok in item["checks"].items()})
            passes["all"] += all(item["checks"].values())
        times = [r["usage"]["seconds"] for r in outputs if "usage" in r]
        board[name] = {
            "n": len(outputs),
            "passes": passes,
            "provider_usd": 0,
            "mean_writer_seconds": mean(times)
            if times
            else mean(sum(c["seconds"] for c in batch) for batch in extraction),
            "tokens": sum(r["usage"]["total_tokens"] for r in outputs if "usage" in r)
            if times
            else sum(c["tokens"] for batch in extraction for c in batch),
        }

    def agree(i, width):
        return all(v[i].startswith("1" * width) for v in votes)

    accepted = sum(agree(i, 2) for i in keep)
    lost = sum(
        agree(i, 6) and i not in keep and rows[i]["first_failure"] != "new"
        for i in range(len(rows))
    )
    good = sum(agree(i, 6) for i in keep)
    summary.update(
        writers=board,
        referees=judges,
        consensus_true_safe=accepted,
        precision_proxy=accepted / len(keep) if keep else None,
        eligible_kept=good,
        eligible_rejected=lost,
        recall_proxy=good / (good + lost) if good + lost else None,
        unanimous_six=sum(agree(i, 6) for i in range(len(rows))),
        gate_order=list(gates.GATES),
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
