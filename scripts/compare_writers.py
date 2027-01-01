"""Compare local writers on one frozen evidence packet, without a database."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from statistics import median

import httpx

from tests.legacy import evidence, quality, venus

WRITERS = {
    "SmolLM2-360M-Instruct-Q4_K_M.gguf": (
        "bartowski/SmolLM2-360M-Instruct-GGUF",
        "7be6f65f1db715fe5dc5a4634c0d459b4eed42ec",
        "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2",
    ),
    "qwen2.5-0.5b-instruct-q4_k_m.gguf": (
        "Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        "9217f5db79a29953eb74d5343926648285ec7e67",
        "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    ),
}


def verify(file, digest):
    with file.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError(f"Model checksum mismatch for {file.name}")


def weights(root, name, download):
    repo, rev, digest = WRITERS[name]
    path = root / name
    if not path.exists() and download:
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=root, delete_on_close=False) as temp:
            with httpx.stream(
                "GET",
                f"https://huggingface.co/{repo}/resolve/{rev}/{name}",
                timeout=120,
                follow_redirects=True,
            ) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    temp.write(chunk)
            temp.close()
            verify(Path(temp.name), digest)
            with Path(temp.name).open("rb") as src, path.open("xb") as dest:
                while chunk := src.read(1024 * 1024):
                    dest.write(chunk)
    verify(path, digest)
    return path


@contextmanager
def serve(binary, model, port):
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=60) as client:
        command = [
            str(binary),
            "-m",
            str(model),
            "--port",
            str(port),
            "--host",
            "127.0.0.1",
            "-c",
            "1024",
            "-t",
            "2",
            "-np",
            "1",
            "--no-webui",
        ]
        proc = subprocess.Popen(command, stdout=subprocess.DEVNULL)
        try:
            for _ in range(240):
                if proc.poll() is not None:
                    raise RuntimeError("llama-server failed to start")
                try:
                    if client.get("/health", timeout=1).is_success:
                        yield client
                        return
                except httpx.TransportError:
                    pass
                time.sleep(0.25)
            raise TimeoutError("Model did not load")
        finally:
            proc.terminate()
            proc.wait(timeout=20)


def prompt(packet):
    periods = venus.periods(packet)
    return (
        f"Venus takes {periods[venus.ROTATE]} Earth days to spin once. "
        f"Venus takes {periods[venus.ORBIT]} Earth days to go around the Sun. "
        "Write only one sentence for a child. Compare the times. "
        "Use this exact form, choosing longer or less time: "
        "Venus takes [longer or less time] to spin once than to go around the Sun!"
    )


def complete(client, text, seed, **options):
    reply = (
        client.post(
            "/v1/chat/completions",
            json={
                "model": "local",
                "messages": [{"role": "user", "content": text}],
                "max_tokens": 64,
                "temperature": 0.3,
                "seed": seed,
                "cache_prompt": False,
                **options,
            },
        )
        .raise_for_status()
        .json()
    )
    return reply["choices"][0]["message"]["content"], reply["usage"]


def write(client, packet, seed):
    return complete(client, prompt(packet), seed)


def choice_check(client, packet):
    values = venus.periods(packet)
    rows = []
    for first, second in [(venus.ROTATE, venus.ORBIT), (venus.ORBIT, venus.ROTATE)]:
        question = (
            f"On Venus, which takes longer? A: {first} ({values[first]} Earth days). "
            f"B: {second} ({values[second]} Earth days). Answer A or B."
        )
        raw, usage = complete(
            client, question, 0, temperature=0, max_tokens=4, grammar='root ::= "A" | "B"'
        )
        selected = {"A": first, "B": second}.get(raw.strip())
        rows.append(
            {
                "question": question,
                "raw": raw,
                "selected": selected,
                "correct": selected == max(values, key=values.get),
                "tokens": usage,
            }
        )
    return {"both_correct": all(x["correct"] for x in rows), "responses": rows}


def measure(packet, writer, runs):
    records = []
    for seed in range(runs):
        start = time.perf_counter()
        raw, usage = writer(packet, seed)
        candidate = venus.evaluate(raw, packet)
        quality.record(candidate, "unseen")
        records.append(
            {
                "raw": raw,
                "truth": candidate["truth"],
                "states": candidate["states"],
                "first_failure": candidate["first_failure"],
                "tokens": usage,
                "ms": round((time.perf_counter() - start) * 1000, 3),
            }
        )
    times = sorted(r["ms"] for r in records)
    return {
        "attempts": runs,
        "passed": sum(r["first_failure"] is None for r in records),
        "per_gate": {
            gate: sum(r["states"][gate] == "pass" for r in records) for gate in quality.GATES
        },
        "p50_ms": median(times),
        "p95_ms": times[(95 * runs - 1) // 100],
        "runs": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--runs", type=int, choices=range(1, 21), default=5)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    mode = "live" if args.live else "fixture"
    packet = evidence.collect(mode)
    evidence.verify_origin(packet, mode)
    if not venus.controls(packet)["cleared"]:
        raise RuntimeError("Verification controls failed")
    results = {
        "mode": mode,
        "policy": venus.VERSION,
        "assumptions": {
            "novelty": "fresh catalogue per trial",
            "threads": 2,
            "temperature": 0.3,
            "seeds": list(range(args.runs)),
        },
        "evidence_ids": [s["revision"] for s in packet],
        "provider_usd": 0,
        "compute_usd": None,
        "prompt": prompt(packet),
        "writers": {},
    }
    results["writers"]["template"] = measure(packet, lambda p, _: (venus.render(p), {}), args.runs)
    for name in WRITERS:
        path = weights(args.root, name, args.download)
        with serve(args.server, path, args.port) as client:
            results["writers"][name] = measure(packet, lambda p, i: write(client, p, i), args.runs)
            results["writers"][name]["order_check"] = choice_check(client, packet)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
