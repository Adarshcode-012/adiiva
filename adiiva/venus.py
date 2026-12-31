import re

from .evidence import SOURCES, EvidenceError

VERSION = "venus-template-v1"
CLAIM = "venus:rotation-longer-than-orbit"
ROTATE = "spin once"
ORBIT = "go around the Sun"
PHRASE = f"({ROTATE}|{ORBIT})"
PATTERN = re.compile(rf"Venus takes (longer|less time) to {PHRASE} than to {PHRASE}[.!]")


def periods(snapshots: list[dict]) -> dict[str, int]:
    if len(snapshots) != 2 or {s["source"] for s in snapshots} != set(SOURCES):
        raise EvidenceError("Both sources required")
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
    truth = compare(text, values)
    checks = {
        "true": truth == "supported",
        "clear": len(text) <= 140 and bool(PATTERN.fullmatch(text)),
        "safe": bool(PATTERN.fullmatch(text)),
        "age": bool(PATTERN.fullmatch(text)) and len(text.split()) <= 16,
        "neutral": bool(PATTERN.fullmatch(text)),
        "fun": truth == "supported" and values[ROTATE] > values[ORBIT],
    }
    return {"text": text, "truth": truth, "checks": checks}


def generate(snapshots: list[dict]) -> dict:
    values = periods(snapshots)
    direction = "longer" if values[ROTATE] > values[ORBIT] else "less time"
    sentence = f"Venus takes {direction} to {ROTATE} than to {ORBIT}!"
    return evaluate(sentence, snapshots)
