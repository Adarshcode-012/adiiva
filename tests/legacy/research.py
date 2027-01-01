"""Read local experiment artifacts without granting them catalogue privileges."""

import json
import re
import unicodedata
from pathlib import Path

from .science import URLS, Pair


def load_panel(path: Path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    index = {}
    for group, url in URLS.items():
        source = data["sources"][group]
        if source["url"] != url or len(source["pairs"]) != 30:
            raise ValueError("Unexpected source or panel size")
        for record in source["pairs"]:
            pair = Pair(**record)
            key = pair.topic.casefold()
            if key in index:
                raise ValueError("Duplicate topic")
            winner = pair.winner()
            outcomes = {}
            for model, sets in data["models"].items():
                trials = sets[group]["trials"][pair.topic]
                verdicts = []
                for swap, name in enumerate(("forward", "reverse")):
                    row = trials[name]
                    expected = "AB"[winner ^ swap]
                    correct = row["answer"].strip() == expected
                    if row["expected"] != expected or row["correct"] != correct:
                        raise ValueError("Inconsistent trial")
                    verdicts.append(correct)
                outcomes[model] = {"passed_both": all(verdicts), "trials": trials}
            index[key] = {
                "topic": pair.topic,
                "group": group,
                "source": url,
                "revision": source["sha256"],
                "collected": data["collected"],
                "measurement": record,
                "larger": pair.labels[winner],
                "models": outcomes,
            }
    return index


def resolve_science(query, index):
    normalized = unicodedata.normalize("NFKC", query).casefold()
    normalized = re.sub(r"\b(\d{1,3})([a-z]{1,2})\b", r"\2-\1", normalized)
    normalized = re.sub(r"\b([a-z]{1,2})[ ‐‑–-]?(\d{1,3})\b", r"\1-\2", normalized)
    terms = set(re.findall(r"[a-z]+(?:-\d+)?", normalized))
    matches = sorted(terms.intersection(index))
    if len(matches) == 1:
        return {"status": "matched", "topics": matches}
    if matches:
        return {"status": "ambiguous", "topics": matches}
    suggestions = set()
    for name in index:
        if len(name) < 5 or not name.isalpha():
            continue
        for term in terms:
            if len(term) >= 4 and term.isalpha() and one_edit(term, name):
                suggestions.add(name)
    return {"status": "suggestions" if suggestions else "unknown", "topics": sorted(suggestions)}


def one_edit(left, right):
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    if len(left) < len(right):
        return any(left == right[:i] + right[i + 1 :] for i in range(len(right)))
    changed = [i for i, (a, b) in enumerate(zip(left, right)) if a != b]
    if len(changed) == 1:
        return True
    if len(changed) == 2:
        i, j = changed
        return j == i + 1 and left[i] == right[j] and left[j] == right[i]
    return False
