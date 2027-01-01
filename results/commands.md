# Measurement record

Run from the checkout with the evaluation environment active. The files alongside this record are saved outputs. Paths below use articles and ledger as working directories. Set ADIIVA_MODELS to the model cache and LLAMA_SERVER to the local llama.cpp server executable. The optional comparison needs the pinned GGUF files in scripts/compare_writers.py. The independent run downloads its pinned ONNX file. Keep the source snapshots for stable reruns. A fresh download can change the results.

```sh
python -m scripts.audit_baseline > audit.txt
python -m scripts.measure articles ledger > topics.txt
python -m scripts.referee ledger
python -m scripts.summary ledger articles > summary.json
python -m scripts.independent ledger --download > independent.json
python -m scripts.history_size > history.txt
python -m scripts.capacity summary.json --days 30 --copies 1 --average-rps 2000 --facts-per-fetch 10 --history-bytes "$(cat history.txt)" > capacity.json
python -m pytest -q --tb=short > tests.txt
python -m scripts.gateway_bench --rate 100 --seconds 1 >> tests.txt
ruff check . >> tests.txt
ruff format --check . >> tests.txt
python -m scripts.gateway_bench --mixed --rate 2050 --seconds 20 > mixed.txt
python -m scripts.smoke --port 8790 --discover Giraffe --withdraw > smoke.txt
ffmpeg -i demo.mp4 -f null -
```

Use a disposable empty instance for the smoke command. The video duration and decode summary are in video.txt. The browser log records Playwright assertions. The baseline audit uses git history at dfe7175 and reports source matches, not proof of runtime failure. The saved mixed run used the priority index before reader authentication. Fetch load uses synthetic rows in an isolated schema, never a publication source. The local inference ledger and samples are distributed separately. Referee votes were reused across identical topic, evidence, signature and decision sequences. The capacity scenario assumes sustained peak traffic and full responses for a billing period, without replication. These are scenario inputs, not observed average demand.

## Release validation

```sh
ADIIVA_JOBS_PER_MINUTE=120 python -m scripts.parallel articles ledger/samples.jsonl --workers 3 > parallel.json
python -m scripts.gateway_bench --mixed --rate 2050 --seconds 20 > buffer.txt
python -m scripts.gateway_bench --mixed --rate 2050 --seconds 20 > repeat.txt
```

The parallel harness preloads the ONNX sessions, then uses threads with a shared engine. Only article collection is replaced by reading the saved revisions. Queueing, leasing, inference and publication are timed. The launcher runs separate worker processes. Memory and startup costs differ.

The same gateway command produced signed.txt with the original database buffers and eight.txt with double the dispatcher queues. The latter change was reverted. buffer.txt and repeat.txt used the larger shared buffer setting in scripts/local.py. Each run creates its own schema. Windows scheduling, database checkpoints and background disk traffic were uncontrolled. The benchmark measures the signed exact-name path. It does not exercise fuzzy searches or cold article downloads.

## Upgrade smoke test

```sh
python -m scripts.smoke --discover Penguin
# Restart the launcher with the same data directory.
python -m scripts.smoke --discover Penguin --existing
python -m scripts.smoke --discover Giraffe
```

The existing local catalogue had an older subject ID for Giraffe. Before the fix the same live publication returned EvidenceError. The regression in tests/test_cleanup.py recreates the identity collision. The successful post-restart reads and the new publication are recorded in upgrade.txt.
