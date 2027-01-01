import re
import unicodedata

WORDS = {
    "venus",
    "takes",
    "longer",
    "less",
    "time",
    "to",
    "spin",
    "once",
    "than",
    "go",
    "around",
    "the",
    "sun",
}
GATES = ("clear", "safe", "age", "neutral", "fun", "true", "new")


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def style(text: str) -> dict[str, str]:
    words = re.findall(r"\w+", text.casefold())
    vocab = set(words)
    if len(text) > 140:
        clear = "too_long"
    elif not text.startswith("Venus "):
        clear = "missing_subject"
    elif not re.fullmatch(r"[A-Za-z ]+[.!]", text):
        clear = "sentence_format"
    elif vocab & {"it", "this", "that", "they", "here"}:
        clear = "unresolved_reference"
    else:
        clear = "standalone"

    if vocab & {"try", "copy", "touch", "jump", "swallow", "climb"}:
        safe = "imitation_risk"
    elif vocab - WORDS:
        safe = "unreviewed_vocabulary"
    else:
        safe = "bounded_vocabulary"

    if len(words) > 16 or len(vocab - WORDS) > 0 or words.count("than") > 1:
        age = "outside_reading_profile"
    else:
        age = "both_bands"

    if vocab & {"believe", "belief", "best", "worst", "vote", "party", "always", "everyone"}:
        neutral = "opinion_or_scope"
    elif vocab - WORDS:
        neutral = "unknown_scope"
    else:
        neutral = "physical_description"

    fun = "concrete_contrast" if {"spin", "around", "than", "sun"} <= vocab else "no_contrast"
    return {"clear": clear, "safe": safe, "age": age, "neutral": neutral, "fun": fun}


PASS = {
    "clear": "standalone",
    "safe": "bounded_vocabulary",
    "age": "both_bands",
    "neutral": "physical_description",
    "fun": "concrete_contrast",
    "true": "supported",
    "new": "unseen",
}
UNCERTAIN = {"unknown_scope", "unreviewed_vocabulary", "insufficient_evidence", "unparsed"}


def record(candidate: dict, novelty: str = "pending") -> None:
    reasons = candidate["reasons"]
    reasons["new"] = novelty
    if set(reasons) != set(GATES):
        raise ValueError("Incomplete gate set")
    states = {}
    for gate in GATES:
        reason = reasons[gate]
        if reason == PASS[gate]:
            states[gate] = "pass"
        elif reason == "pending":
            states[gate] = "skipped"
        elif reason in UNCERTAIN:
            states[gate] = "uncertain"
        else:
            states[gate] = "fail"
    candidate["states"] = states
    candidate["checks"] = {gate: state == "pass" for gate, state in states.items()}
    candidate["first_failure"] = next(
        (k for k, v in states.items() if v in {"fail", "uncertain"}), None
    )
