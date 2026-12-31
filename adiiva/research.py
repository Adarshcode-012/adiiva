"""Read local experiment artifacts without granting them catalogue privileges."""

import json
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
