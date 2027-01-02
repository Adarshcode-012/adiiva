# Reproducing the checks

Run from the repository root with uv, PostgreSQL and Go installed. Set TEST_DATABASE_URL to a disposable PostgreSQL database with permission to create schemas and extensions. Keep credentials out of logs.

```sh
uv sync --frozen --extra evaluation
uv run --extra evaluation ruff check .
uv run --extra evaluation ruff format --check .
uv run --extra evaluation pytest -q
uv run --extra evaluation python -m scripts.gateway_bench --rate 2050 --seconds 15 --mixed
uv run python -m scripts.monthly
uv run python -m scripts.site_check https://adiiva.13.201.4.79.sslip.io
uv run python -m scripts.check_tiles https://adiiva.13.201.4.79.sslip.io
```

The mixed run uses synthetic data. Compare with [server load](submission-load.txt). Live checks create fresh reader histories and do not request generation. Space the probes apart to respect reader creation limits. [Monthly arithmetic](monthly.json) uses the [price snapshot](mumbai.json) and [completed job totals](live-summary.json).

For the hosted gate, configure GROQ_API_KEY privately and run `uv run --extra evaluation python -m scripts.assignment` or select **Actions → Live assignment gate → Run workflow** with the repository secret set. The failed [assignment run](production-gate.json) stays visible. The extended `scripts.audit_gate` run includes [automated controls](audit.json). Both use provider quota.

The production export comes from completed live PostgreSQL jobs in creation order. Each JSONL line preserves one report item with topic and version. Group by topic and decision to verify totals. Deduplicate the completed attempts' model calls by request hash before summing tokens and list cost. The response cache, reader histories and authentication data stay private. The historical paired benchmark uses saved decisions and private timing records. Its exporter requires the original worker snapshots and local response cache.
