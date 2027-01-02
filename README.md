# ADIIVA

A local prototype that writes short claims from public passages with GPT-OSS on Groq, checks source quotations and serves a ranked catalogue with per-reader history. See the [source-backed evaluation](results/quality.md) for current checks and the [earlier worker trial](results/worker.md) for historical measurements. The extractive design note and earlier results describe the previous baseline.

**Review status** Experimental. Source support can be wrong and the automated referees failed calibration. Keep this service private. See [the design and limitations](docs/engineering.md) and [measurement commands](results/commands.md).

## Run locally

Use Python, uv, PostgreSQL with pg_trgm and optionally Go. The Python and Go versions are specified in pyproject.toml and gateway/go.mod. Put PostgreSQL tools on PATH or set PG_BIN to their directory. Configure GROQ_API_KEY in your shell for a free Groq organization. Keep it out of source control. From the checkout run

```sh
uv sync --frozen --extra evaluation
uv run --extra evaluation python -m scripts.cache_models
uv run --extra evaluation python scripts/local.py --gateway
```

For a larger local queue, set ADIIVA_JOBS_PER_MINUTE and pass --workers to the launcher. Compose also supports scaling the worker service. Open the loopback URL printed by the launcher (use the gateway port when enabled). For API-only delivery omit the gateway flag. The launcher creates a private cluster and separate application roles under .local. Use the review.token file inside the port directory for Reviewer. Keep it out of logs and recordings. Select a fresh subject, inspect the rejected candidates and open the cited revision. Change to Reader and choose the older age band and standard safety for the broadest results. A new profile starts independent history. Use server-issued request keys so expired retries can be recognized after cleanup. Legacy random keys can be treated as fresh after pruning. A missing topic can take several seconds or yield nothing. Create an empty file named stop in the port directory for graceful shutdown.

For Compose, provision independent long random alphanumeric DB_SECRET, API_SECRET, WORKER_SECRET and REVIEW_TOKEN values in the environment. Cache weights first, set MODEL_DIR if using another directory and run `docker compose up --build --wait`. The database volume persists. Back up existing data first. Migrations retire earlier approvals, preserving history. Compose configuration was checked locally. Local restart and signed reads passed against the existing PostgreSQL catalogue. The container build was interrupted by host memory pressure. Image startup and hosted persistence remain unverified.

Read the interactive API schema at /docs. Reader sessions come from POST /v1/readers. Send the token as X-Reader-Token to POST /v1/request-id and POST /v1/fetch with the returned reader_id. Retry the identical request with the same request_id. Use a fresh key for the next page. Review operations require bearer authorization and generation needs a UUID Idempotency-Key. See scripts/smoke.py for an executable example.

## Verify

Set TEST_DATABASE_URL to an isolated PostgreSQL database with schema and extension privileges. Run the commands in [results](results/commands.md). The bundled regression fixtures live under tests and must never seed a running service. Offline unit tests do not require credentials. Live generation requires GROQ_API_KEY in the worker environment.
