"""Exercise a dedicated demo instance. Withdrawal permanently retires a newly generated claim."""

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

    parser.add_argument("--discover", metavar="TOPIC", required=True)
    parser.add_argument("--withdraw", action="store_true", help="Only use on a disposable instance")
    parser.add_argument(
        "--existing", action="store_true", help="Check previously published data after restarting"
    )
    args = parser.parse_args()
    if args.withdraw and args.existing:
        parser.error("Only newly generated claims can be withdrawn by the smoke test")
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

    with httpx.Client(base_url=f"http://127.0.0.1:{args.port}", trust_env=False) as client:
        client.get("/health").raise_for_status()
        if not args.existing:
            job = queue("/v1/generations", {"topic": args.discover})
            info = wait(job)
            print(args.discover, len(info["kept"]), len(info["rejected"]), info.get("reason"))
            assert info["kept"], "Choose a fresh subject with eligible facts"
            replay = wait(queue(f"/v1/runs/{job}/replay", {}))
            assert replay["decision"] == "replay"
            assert [i["signature"] for i in replay["items"]] == [
                i["signature"] for i in info["items"]
            ]

        def read():
            session = client.post("/v1/readers").raise_for_status().json()
            auth = {"X-Reader-Token": session["token"]}

            def fetch(key):
                return (
                    client.post(
                        "/v1/fetch",
                        json={
                            "reader_id": session["reader_id"],
                            "topic": args.discover,
                            "band": "9-12",
                            "safety": "standard",
                            "request_id": key,
                        },
                        headers=auth,
                    )
                    .raise_for_status()
                    .json()["facts"]
                )

            key = (
                client.post("/v1/request-id", headers=auth).raise_for_status().json()["request_id"]
            )
            facts = fetch(key)
            assert facts == fetch(key)
            assert not fetch(uid())
            return facts

        facts = read()
        assert facts and all(f["source"] and f["license"] for f in facts)
        assert facts == read()
        print("Receipts, attribution, new reader and exhaustion passed")
        if args.withdraw:
            cid = facts[0]["claim_id"]
            client.post(
                f"/v1/admin/claims/{cid}/withdraw",
                headers=headers,
                json={"reason": "Disposable smoke test"},
            ).raise_for_status()
            assert read() == facts[1:]
            print("Withdrawal passed")


if __name__ == "__main__":
    main()
