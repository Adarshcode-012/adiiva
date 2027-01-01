import re
import unicodedata
from dataclasses import dataclass

LABELS = {1: "Venus", 2: "Solar System", 3: "Mercury (planet)", 4: "Mercury (element)"}
ALIASES = {
    "venus": 1,
    "planet venus": 1,
    "venus planet": 1,
    "solar system": 2,
    "the solar system": 2,
    "mercury planet": 3,
    "planet mercury": 3,
    "mercury element": 4,
    "element mercury": 4,
}


LABELS.update(
    {
        5: "Octopus",
        6: "Cow",
        7: "Volcanoes",
        8: "Lake Baikal",
        9: "Wright brothers",
        10: "Apollo 11",
        11: "Moon",
        12: "Diwali",
        43: "Festivals",
        44: "Nature",
        45: "Chemistry",
        40: "Animals",
        41: "Geography",
        42: "History",
    }
)
ALIASES.update({label.casefold(): key for key, label in LABELS.items() if key >= 5})
ALIASES.update(
    {
        "octopuses": 5,
        "cows": 6,
        "cattle": 6,
        "octupus": 5,
        "volcanos": 7,
        "deepavali": 12,
        "volcano": 7,
        "baikal": 8,
        "the wright brothers": 9,
        "the moon": 11,
        "earth's moon": 11,
        "apollo eleven": 10,
    }
)


@dataclass(frozen=True)
class Resolution:
    topic: int | None = None
    choices: tuple[str, ...] = ()


def trigrams(text: str) -> set[str]:
    padded = f"  {text} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def resolve(raw: str, *, fuzzy: bool = True) -> Resolution:
    name = unicodedata.normalize("NFKC", raw).casefold()
    name = " ".join(re.sub(r"[()-]", " ", name).split())
    if name == "mercury":
        return Resolution(choices=(LABELS[3], LABELS[4]))
    if name == "solar systems":
        name = "solar system"
    if name in ALIASES:
        return Resolution(ALIASES[name])
    if not fuzzy or not re.fullmatch("[a-z ]{5,80}", name):
        return Resolution()
    terms = trigrams(name)
    scores = dict.fromkeys(LABELS, 0.0)
    for alias, key in ALIASES.items():
        other = trigrams(alias)
        scores[key] = max(scores[key], 2 * len(terms & other) / (len(terms) + len(other)))
    ranked = sorted(scores, key=scores.get, reverse=True)
    top, second = ranked[:2]
    if scores[top] >= 0.72 and scores[top] - scores[second] >= 0.15:
        return Resolution(top)
    return Resolution()
