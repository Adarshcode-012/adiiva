"""Exercise a dedicated demo instance. Withdrawal permanently retires its Venus claim."""

import argparse
import time
from pathlib import Path
from uuid import uuid4

import httpx


def uid():
    return str(uuid4())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--discover", metavar="TOPIC", help="Also verify a live open topic")
    parser.add_argument("--withdraw", action="store_true", help="Only use on a disposable instance")
    args = parser.parse_args()
    home = Path(__file__).resolve().parents[1] / ".local" / str(args.port)
    token = (home / "review.token").read_text().strip()
    headers = {"Authorization": f"Bearer {token}"}

    def wait(job):
        for _ in range(180):
            info = client.get(f"/v1/jobs/{job}", headers=headers).raise_for_status().json()
            if info["status"] == "failed":
                raise RuntimeError(info["error"])
            if info["status"] == "complete":
                return info["report"]
            time.sleep(0.5)
        raise TimeoutError(job)

    def queue(path, payload):
        return (
            client.post(path, json=payload, headers={**headers, "Idempotency-Key": uid()})
            .raise_for_status()
            .json()["job_id"]
        )

    def fetch(params):
        return client.post("/v1/fetch", json=params).raise_for_status().json()["facts"]

    with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", trust_env=False) as client:
        client.get("/health").raise_for_status()
        mode = "live" if args.live else "fixture"
        job = queue("/v1/generations", {"topic": "Venus", "mode": mode})
        info = wait(job)
        print(mode, job, info["decision"], info["candidate"]["text"])
        if info["decision"] not in ("kept", "existing"):
            raise RuntimeError("Use a fresh database")
        replay = wait(queue(f"/v1/runs/{job}/replay", {}))
        assert replay["decision"] == "replay" and replay["candidate"] == info["candidate"]
        a = {
            "topic": "Venus",
            "reader_id": uid(),
            "request_id": uid(),
            "band": "6-8",
            "safety": "strict",
        }
        b = dict(a, topic="Solar System", request_id=uid())
        c = dict(b, reader_id=uid(), request_id=uid())
        first = fetch(a)
        assert len(first) == 1 and first[0]["claim_id"] == info["claim_id"]
        related, fresh = fetch(b), fetch(c)
        assert first[0] in fresh and all(f["claim_id"] != info["claim_id"] for f in related)
        assert fetch(a) == first
        print("PASS replay, cross-topic history, independent readers and request retry")
        if args.discover:
            job = queue("/v1/generations", {"topic": args.discover, "mode": "live"})
            report = wait(job)
            assert report["decision"] in ("kept", "existing"), report.get("reason")
            assert wait(queue(f"/v1/runs/{job}/replay", {}))["candidate"] == report["candidate"]
            facts = fetch(dict(a, topic=args.discover, reader_id=uid(), request_id=uid()))
            assert report["claim_id"] in {f["claim_id"] for f in facts}
            print("PASS discovery and replay", args.discover)
        if args.withdraw:
            client.post(
                f"/v1/admin/claims/{info['claim_id']}/withdraw",
                json={"reason": "smoke test"},
                headers=headers,
            ).raise_for_status()
            assert not fetch(a) and not fetch(dict(a, reader_id=uid(), request_id=uid()))
            print("PASS withdrawal on retry and fresh fetch")


if __name__ == "__main__":
    main()
