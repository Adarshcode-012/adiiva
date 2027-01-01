import re

from . import evidence, quality
from .evidence import SOURCES, EvidenceError

VERSION = "venus-template-v2"
CLAIM = "venus:rotation-longer-than-orbit"
ROTATE = "spin once"
ORBIT = "go around the Sun"
PHRASE = f"({ROTATE}|{ORBIT})"
PATTERN = re.compile(rf"Venus takes (longer|less time) to {PHRASE} than to {PHRASE}[.!]")


def periods(snapshots: list[dict]) -> dict[str, int]:
    if len(snapshots) != 2 or {s["source"] for s in snapshots} != set(SOURCES):
        raise EvidenceError("Both sources required")
    for snapshot in snapshots:
        evidence.validate(snapshot)
    records = [{v["attribute"]: v["days"] for v in s["observations"]} for s in snapshots]
    if records[0] != records[1] or records[0] != {"rotation": 243, "orbit": 225}:
        raise EvidenceError("Source values disagree or changed")
    return {ROTATE: records[0]["rotation"], ORBIT: records[0]["orbit"]}


def compare(text: str, values: dict[str, int]) -> str:
    match = PATTERN.fullmatch(text.strip())
    if not match:
        return "unparsed"
    direction, left, right = match.groups()
    if left == right:
        return "invalid_comparison"
    if left not in values or right not in values:
        return "insufficient_evidence"
    correct = (
        values[left] > values[right] if direction == "longer" else values[left] < values[right]
    )
    return "supported" if correct else "contradicted"


def evaluate(text: str, snapshots: list[dict]) -> dict:
    values = periods(snapshots)
    text = quality.normalize(text)
    reasons = quality.style(text)
    truth = compare(text, values)
    candidate = {
        "text": text,
        "truth": truth,
        "reasons": dict(reasons, true=truth),
        "subject": "Venus",
        "relation": "rotation_longer_than_orbit",
        "values": [values[ROTATE], values[ORBIT]],
        "unit": "Earth days",
        "scope": "sidereal rotation versus orbital period",
        "reference_date": None,
        "parent_rewrite": None,
        "evidence_ids": [s["source"] + ":" + s["revision"] for s in snapshots],
    }
    quality.record(candidate)
    return candidate


def controls(snapshots: list[dict]) -> dict:
    values = periods(snapshots)
    paraphrase = compare("Venus takes less time to go around the Sun than to spin once.", values)
    reversal = compare("Venus takes less time to spin once than to go around the Sun.", values)
    return {
        "paraphrase": paraphrase,
        "reversal": reversal,
        "cleared": paraphrase == "supported" and reversal == "contradicted",
    }


def render(snapshots: list[dict]) -> str:
    values = periods(snapshots)
    direction = "longer" if values[ROTATE] > values[ORBIT] else "less time"
    return f"Venus takes {direction} to {ROTATE} than to {ORBIT}!"


def generate(snapshots: list[dict]) -> dict:
    return evaluate(render(snapshots), snapshots)
