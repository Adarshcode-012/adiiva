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
    if name == "apollo":
        return Resolution(choices=("Apollo 11", "Apollo (god)", "Apollo program"))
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


def lookup(conn, raw):
    normalized = unicodedata.normalize("NFKC", raw).casefold().strip()
    match = resolve(normalized, fuzzy=False)
    if match.topic or match.choices:
        return match
    names = [normalized]
    if normalized.startswith("the "):
        names.append(normalized[4:])
    for name in tuple(names):
        if name.endswith("s"):
            names.extend([name[:-1], name.removesuffix("es")])
        if name.endswith("ies"):
            names.append(name[:-3] + "y")
    direct = conn.exec_driver_sql(
        """
    SELECT n.name,s.id,s.label FROM (SELECT * FROM subject_names UNION ALL SELECT * FROM alternate_names) n
    JOIN subjects s ON s.id=n.subject_id WHERE n.name=ANY(%s)
    ORDER BY array_position(%s::text[],n.name),s.id""",
        (names, names),
    ).all()
    if direct:
        options = {r.id: r.label for r in direct if r.name == direct[0].name}
        if len(options) > 1:
            return Resolution(choices=tuple(options.values()))
        return Resolution(direct[0].id)
    rows = conn.exec_driver_sql(
        """SELECT s.id,s.label,max(public.similarity(n.name,%s)) AS score
        FROM (SELECT * FROM subject_names UNION ALL SELECT * FROM alternate_names) n JOIN subjects s ON n.subject_id=s.id
        WHERE n.name OPERATOR(public.%%) %s GROUP BY s.id,s.label ORDER BY score DESC,s.id LIMIT 3""",
        (normalized, normalized),
    ).all()
    if rows and rows[0].score >= 0.55:
        choices = [r.label for r in rows if r.score > rows[0].score - 0.12]
        if len(choices) > 1:
            return Resolution(choices=tuple(choices))
        return Resolution(rows[0].id)
    return resolve(raw)
