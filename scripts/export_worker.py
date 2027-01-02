"""Export machine decisions without source documents or identifiers."""

import json
from pathlib import Path

from scripts.compare_hosted import TOPICS, cost


def main():
    reports = [json.loads(Path(".local", topic + ".json").read_text()) for topic in TOPICS]
    output = [
        "# Worker decisions",
        "The trial used an isolated PostgreSQL catalogue. Evidence links point to the retrieved revision and any independent publisher. Each reason below comes from the automated checks.",
    ]
    samples = []
    for name, report in zip(TOPICS, reports, strict=True):
        output.append(f"## {name}")
        if report.get("choices"):
            output.append("Requested clarification. Both meanings were then processed separately.")
            continue
        source = report["snapshot"]
        output.append(
            f"[Primary article]({source['url']})"
            + (
                f" · [Second publisher]({source['publisher_url']})"
                if source.get("publisher_url")
                else " · No second publisher available"
            )
        )
        for item in report["items"]:
            decision = item["decision"]
            is_kept = decision == "kept"
            samples.append({"topic": name, **item})
            output.append(f"### {decision.capitalize()} · {item['text']}")
            reasons = [
                f"- **{axis}** {item['reasons'][axis]}"
                for axis, passed in item["checks"].items()
                if is_kept or not passed
            ]
            output.append("\n".join(reasons) or item.get("reason", ""))
            if is_kept:
                assert all(item["checks"].values())
                proof = item["evidence"]
                assert proof["support"] == source["body"][proof["start"] : proof["end"]]
                output.append("> " + proof["support"])
                if proof["independent"]:
                    assert proof["independent"] in source["secondary"]
                    output.append("> " + proof["independent"])
    dest = Path("../ADIIVA-corrected")
    dest.mkdir(exist_ok=True)
    (dest / "decisions.md").write_bytes(("\n\n".join(output) + "\n").encode())
    (dest / "worker.jsonl").write_bytes("".join(json.dumps(r) + "\n" for r in samples).encode())
    print(len(samples), cost(reports))


if __name__ == "__main__":
    main()
