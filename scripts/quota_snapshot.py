"""Read only saved Groq headers and the response ledger. No live inference."""

import json
import sqlite3
from pathlib import Path

from adiiva import hosted


def main():
    report = {}
    with sqlite3.connect(hosted.CACHE) as db:
        for model in (hosted.WRITER, hosted.JUDGE):
            headers = json.loads(Path(".local", model.split("/")[-1] + ".quota").read_text())[0]
            avg = db.execute(
                "SELECT round(avg(json_extract(response,'$.usage.total_tokens'))) FROM (SELECT response FROM calls WHERE status=200 AND model=? ORDER BY created DESC LIMIT 12)",
                (model,),
            ).fetchone()[0]
            requests = (
                {"gate": 5, "unseen": 5, "ten_topics": 40, "comparison": 0}
                if model == hosted.JUDGE
                else {"gate": 0, "unseen": 0, "ten_topics": 20, "comparison": 32}
            )
            report[model] = {
                "headers": headers,
                "mean_last_12": avg,
                "estimates_before_cache": {
                    k: {"calls": v, "tokens": v * avg} for k, v in requests.items()
                },
            }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
