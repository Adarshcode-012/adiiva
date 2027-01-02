"""Probe published topics with independent readers and no generation requests."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

import httpx


def check(base):
    settings = [("6-8", "strict"), ("9-12", "standard")]
    with httpx.Client(base_url=base.rstrip("/") + "/v1/", timeout=25) as client:

        def listing(params):
            return set(client.get("topics", params=params).raise_for_status().json()["topics"])

        topics = sorted(listing({}))
        visible = {band: listing({"band": band, "safety": safety}) for band, safety in settings}

        def probe(args):
            topic, band, safety = args
            session = client.post("readers").raise_for_status().json()
            headers = {"X-Reader-Token": session["token"]}
            key = client.post("request-id", headers=headers).raise_for_status().json()["request_id"]
            payload = {
                "reader_id": session["reader_id"],
                "request_id": key,
                "topic": topic,
                "band": band,
                "safety": safety,
            }
            data = client.post("fetch", headers=headers, json=payload).raise_for_status().json()
            ids = [f["claim_id"] for f in data["facts"]]
            assert len(ids) == len(set(ids)) <= 10
            assert bool(ids) == (topic in visible[band]), (topic, band, data["status"])
            return topic, band, len(ids)

        counts = {topic: {} for topic in topics}
        with ThreadPoolExecutor(3) as pool:
            for topic, band, count in pool.map(
                probe, [(topic, *pair) for topic in topics for pair in settings]
            ):
                counts[topic][band] = count
        return {"site": base, "settings": dict(settings), "counts": counts}


if __name__ == "__main__":
    print(json.dumps(check(sys.argv[1]), indent=2))
