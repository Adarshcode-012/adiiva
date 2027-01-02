"""Export trial decisions and historical comparisons outside the repository."""

import json
from collections import Counter
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from scripts.compare_hosted import TOPICS

DIR = Path(".local/quality")
OUT = Path("../ADIIVA-corrected/quality")


def read(p):
    return json.loads(p.read_text())


def render(label, reports, archive=False):
    rows = []
    stats = {}
    for report in reports:
        if "snapshot" not in report:
            continue
        doc = report["snapshot"]
        topic = doc["title"]
        items = report["items"]
        counts = {
            "candidates": len(items),
            "kept": 0,
            "corroborated": 0,
            "kept_corroborated": 0,
            "publisher_pages": len(set(doc.get("origins", {}).values())),
        }
        stats[topic] = counts
        for item in items:
            proof = item["evidence"]
            kept = item["decision"] == "kept"
            assert not kept or all(item["checks"].values())
            assert not kept or proof["support"] == doc["body"][proof["start"] : proof["end"]]
            assert all(item["reasons"][axis].strip() for axis in item["checks"])
            if kept:
                counts["kept"] += 1
            confirmed = bool(
                proof["independent"]
                and proof["independent"] in doc["secondary"]
                and proof["secondary_url"]
                and item["checks"]["true"]
            )
            if confirmed and not archive:
                assert doc["origins"][proof["independent"]] == proof["secondary_url"]
                counts["corroborated"] += 1
                counts["kept_corroborated"] += int(kept)
            rows.append(
                {
                    "topic": topic,
                    "model": label,
                    "decision": item["decision"],
                    "text": item["text"],
                    "checks": item["checks"],
                    "reasons": item["reasons"],
                    "source": proof["url"],
                    "passage": proof["quote"],
                    "second": proof["secondary_url"] if confirmed else None,
                    "quote": proof["independent"] if confirmed else None,
                }
            )
    return rows, stats


def explain(axis, reason):
    if axis == "fun" and reason.lower() == "none":
        return "No qualifying discovery identified (raw Fun reason: none)"
    return reason


def card(row):
    kind = row["decision"]
    title = f'<article class="{kind}"><small>{escape(row["topic"])} · {escape(row["model"])} · {kind.upper()}</small><h3>{escape(row["text"])}</h3>'
    checks = "".join(
        f"<li><b>{'Pass' if passed else 'Fail'} · {k.title()}</b> {escape(explain(k, row['reasons'][k]))}</li>"
        for k, passed in sorted(row["checks"].items(), key=lambda pair: pair[1])
    )
    sources = ""
    for field, quote in [("source", "passage"), ("second", "quote")]:
        if row.get(field):
            url = row[field]
            assert url.startswith("https://")
            sources += f'<blockquote>{escape(row[quote])}<br><a href="{escape(url)}">{escape(urlsplit(url).hostname)}</a></blockquote>'
    return title + "<ul>" + checks + "</ul>" + sources + "</article>"


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    base = [read(DIR / (t + ".json")) for t in TOPICS]
    assert base[2]["choices"]
    review = read(DIR / "review.json")
    a, stats = render("120B", base)
    b, small = render("20B", review)
    assert sorted((r["topic"], r["text"]) for r in a) == sorted((r["topic"], r["text"]) for r in b)
    old, _ = render("Previous 20B", read(Path(".local/before/variant.json")), True)
    old = [r for r in old if r["decision"] == "kept"]
    replay = read(Path(".local/rechecked-final.json"))
    original = []
    for t in TOPICS:
        for x in read(Path(".local/before", t + ".json")).get("items", []):
            original.append((t, x))
    replay_rows = []
    for (topic, x), entry in zip(original, replay, strict=True):
        v = entry["vote"]
        assert x["text"] == entry["text"]
        replay_rows.append(
            {
                "text": x["text"],
                "topic": topic,
                "model": "120B replay",
                "decision": "rejected" if v["failures"] else "eligible",
                "checks": {k: c["passed"] for k, c in v["checks"].items()},
                "reasons": v["reasons"],
                "source": x["evidence"]["url"],
                "passage": x["evidence"]["quote"],
            }
        )
    old_kept = {r["text"] for r in old}
    assert old_kept <= {r["text"] for r in replay_rows}
    for r in replay_rows:
        if r["text"] in old_kept:
            r["model"] += " · previously kept by 20B"
    groups = [
        ("Production judge", a),
        ("20B comparison", b),
        ("Original proposals rechecked before publication", replay_rows),
        ("Archive of earlier 20B approvals", old),
    ]
    html = """<!doctype html><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1"><title>ADIIVA decision audit</title>
    <style>body{font:16px/1.52 system-ui;background:#f4f6fa;color:#182739;max-width:900px;margin:auto;padding:24px}article{background:white;border-radius:12px;padding:20px;margin:14px 0;border-left:5px solid #a85832}article.kept,article.eligible{border-color:#147c62}h3{margin:6px 0}small{font-weight:700}blockquote{margin:8px 0;padding:10px;background:#f4f6fa}a{color:#185283}summary{cursor:pointer;font-size:20px;font-weight:600;padding:14px 0}</style>
    <h1>ADIIVA decision audit</h1><p>Mercury requested clarification. Both senses ran separately. Reasons are automated judgments. Source excerpts link to Wikipedia contributors (CC BY-SA 4.0) and independent publishers. The archive includes earlier decisions superseded by this review.</p>"""
    html += "<p><a href='#small'>Jump to 20B</a> · <a href='#replay'>Original replay</a> · <a href='#archive'>Earlier approvals</a></p>"
    for anchor, (name, rows) in zip(
        ("production", "small", "replay", "archive"), groups, strict=True
    ):
        html += (
            f"<details open id={anchor}><summary>{name} ({len(rows)})</summary>"
            + "".join(map(card, rows))
            + "</details>"
        )
    (OUT / "decisions.html").write_text(html, encoding="utf8")
    (OUT / "decisions.json").write_text(json.dumps(dict(groups), indent=2))
    result = {
        "120B": stats,
        "20B": small,
        "previous_20B_kept": len(old),
        "first_failures_20B": dict(
            Counter(x["first_failure"] for r in review for x in r["items"] if x["first_failure"])
        ),
        "first_failures_120B": dict(
            Counter(
                x["first_failure"] for r in base for x in r.get("items", []) if x["first_failure"]
            )
        ),
        "replayed": len(replay_rows),
        "original_corroborated": sum(bool(x["evidence"]["independent"]) for _, x in original),
        "original_failures": {
            axis: sum(not x["checks"][axis] for _, x in original)
            for axis in replay_rows[0]["checks"]
        },
        "replay_transitions": [
            {
                "index": i,
                "failed": [k for k, ok in row["checks"].items() if not ok],
                "reasons": {k: row["reasons"][k] for k, ok in row["checks"].items() if not ok},
            }
            for i, row in enumerate(replay_rows, 1)
            if not row["checks"]["safe"] or not row["checks"]["age"]
        ],
        "replay_failures": {
            axis: sum(not r["checks"][axis] for r in replay_rows)
            for axis in replay_rows[0]["checks"]
        },
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
