"""Low volume black-box fetch probe. Requires a populated catalogue for positive cases."""

import json
import sys
import time
from statistics import quantiles

import httpx


def main():
    with httpx.Client(base_url=sys.argv[1].rstrip("/") + "/v1/", timeout=10) as c:
        samples = []
        reader = c.post("readers").raise_for_status().json()
        c.headers["X-Reader-Token"] = reader["token"]
        seen = set()
        for topic in ("Octopuses", "Octupus", "Cattle", "Cow", "Mercury", "zzyyxxq", "Octopus"):
            for age, safety in (("6-8", "strict"), ("9-12", "standard")):
                key = c.post("request-id").raise_for_status().json()["request_id"]
                start = time.perf_counter()
                payload = (
                    c.post(
                        "fetch",
                        json={
                            "reader_id": reader["reader_id"],
                            "request_id": key,
                            "topic": topic,
                            "band": age,
                            "safety": safety,
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                samples.append((time.perf_counter() - start) * 1000)
                ids = [f["claim_id"] for f in payload["facts"]]
                assert not seen.intersection(ids) and len(ids) == len(set(ids))
                seen.update(ids)
                if topic == "Mercury":
                    assert len(payload["choices"]) >= 2
                if topic == "zzyyxxq":
                    assert not ids
                print(topic, age, safety, payload.get("state", payload.get("status")), len(ids))
        print(
            json.dumps(
                {
                    "requests": len(samples),
                    "distinct_claims": len(seen),
                    "client_p99_ms": quantiles(samples, n=100, method="inclusive")[-1],
                    "sequential_fetches_per_s": 1000 * len(samples) / sum(samples),
                }
            )
        )


if __name__ == "__main__":
    main()
