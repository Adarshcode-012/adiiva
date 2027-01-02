import json
from pathlib import Path
from urllib.parse import urlsplit

from adiiva import grounded

TOPICS = ("Tiger", "Volcanoes", "Honey")


def main():
    folder = Path(".local/discovery")
    folder.mkdir(exist_ok=True, parents=True)
    for topic in TOPICS:
        try:
            doc = grounded.collect(topic)
            (folder / (topic + ".json")).write_text(json.dumps(doc))
            print(
                topic,
                doc["title"],
                len(doc["sentences"]),
                len(doc["secondary"]),
                sorted({urlsplit(u).hostname for u in doc["origins"].values()}),
                flush=True,
            )
        except Exception as exc:
            print(topic, type(exc).__name__, str(exc)[:140], flush=True)
            raise


if __name__ == "__main__":
    main()
