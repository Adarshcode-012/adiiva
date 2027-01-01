"""Report reproducible source evidence at the reviewed revision. No live API calls."""

import subprocess
from functools import cache


@cache
def original(name):
    return subprocess.check_output(["git", "show", f"dfe7175:{name}"]).decode().splitlines()


def main():
    probes = {
        "C1": ("adiiva/domains.py", "RULES ="),
        "C2": ("adiiva/jobs.py", "max(rank)"),
        "C3": ("adiiva/domains.py", "if not extra"),
        "C4": ("adiiva/discovery.py", "UNSAFE ="),
        "C5": ("adiiva/api.py", '= "fixture"'),
        "C6": ("adiiva/jobs.py", "3,0,"),
        "C7": ("README.md", "no hosted"),
        "C8": ("scripts/evaluation.py", "def score"),
        "C9": ("scripts/evaluation.py", "seen |="),
        "M1": ("adiiva/domains.py", "32"),
        "M2": ("adiiva/jobs.py", "SELECT claim_id,active"),
        "M3": ("adiiva/api.py", "unknown_topic"),
        "M4": ("adiiva/topics.py", "for alias"),
        "M5": ("adiiva/jobs.py", "WHERE signature"),
        "M6": ("migrations/delivery.sql", "json_build_object('claim_id'"),
        "M7": ("adiiva/api.py", '@app.post("/v1/fetch")'),
        "M8": ("adiiva/discovery.py", "PATTERNS ="),
        "M9": ("gateway/main_test.go", "Solar System"),
        "M10": ("docs/engineering.md", "$550"),
        "M11": ("README.md", "slideshow"),
        "M12": ("README.md", "hidden text"),
        "m1": ("adiiva/jobs.py", "WHERE input="),
        "m2": ("adiiva/jobs.py", "finish(engine, job, report)"),
        "m3": ("scripts/runtime.sql", "GRANT EXECUTE ON FUNCTION fetch_facts"),
        "m4": ("adiiva/history.py", "substring"),
        "m5": ("adiiva/static/library.js", "const artwork"),
        "m6": ("Dockerfile", "CMD"),
        "m7": ("migrations/catalogue.sql", "api_usd"),
        "m8": ("adiiva/jobs.py", "17,2"),
        "m9": ("adiiva/topics.py", "scores[top]"),
        "m10": ("adiiva/api.py", "/v1/research"),
        "m11": ("docs/engineering.md", "67"),
    }
    for issue, (path, needle) in probes.items():
        hits = [(n, s.strip()[:100]) for n, s in enumerate(original(path), 1) if needle in s]
        print(issue, path, hits[:1] or "no matching text, inspect artifacts separately")


if __name__ == "__main__":
    main()
