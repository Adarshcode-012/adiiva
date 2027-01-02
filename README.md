# ADIIVA | Curious Minds Fact Library

ADIIVA turns public passages into short facts for children and serves each reader a ranked catalogue with delivery history.

**[Open ADIIVA](https://adiiva.13.201.4.79.sslip.io)** · [Health](https://adiiva.13.201.4.79.sslip.io/health) · [EC2 setup](deploy/README.md) · [Live API walkthrough](docs/demo.mp4) · [Video script](docs/video.md) · [Design PDF](docs/design.pdf)

**Review the evidence** in the [evaluation, benchmark and limitations](results/evaluation.md), [old ten-topic sample (article-v1)](results/samples.jsonl), [hosted decisions](results/hosted.jsonl) and [production gate](results/audit.json). The hosted gate fails and the measured cost exceeds the brief. The prototype needs supervised evaluation. Historical results under results/ describe earlier builds.

## Try the public demo

Anyone with the link can use Reader. Choose Ages 9–12 and Standard safety for the widest selection. A new search excludes delivered claims. Switch reader profiles for a separate history. Search Mercury to choose a meaning. An empty topic does not trigger model calls.

Reviewer requires a separate invitation sent privately. Enter it only on the HTTPS site. Select Live sources, type a topic and choose Generate and verify. Free-tier delays can exceed the page timeout. Resubmit the same name to retrieve its pending or published run. A rate limit can delay a pending job even while catalogue reads work. [Public access checks](results/public-check.txt) cover the reader, health, static assets and restricted routes.

## What doesn't work

- [Apollo 11 and its alias](results/apollo-check.json) returned no facts under either setting. The worker finished and rejected all 16 candidates. The first failed check was Fun for 15 and True for one. See the [recorded decisions](results/samples-current.jsonl). Moon and Mercury (planet) were generated live without an archive import.
- The public HTTPS link worked on a mobile hotspot. Another network resolved the hostname to a different address and failed certificate verification. Do not bypass certificate warnings.
- Reader searches never generate unknown topics. The [topic list](https://adiiva.13.201.4.79.sslip.io/v1/topics) shows published inventory. Tiles reflect the selected age and safety filters. A reader can exhaust a tile through another search because categories and individual topics share facts. See [fresh-reader results](results/tiles.json).
- Replay and withdrawal require server access. Generation needs a private Reviewer invitation. Groq rate limits can leave jobs waiting after the page times out.
- The free plan cannot demonstrate 100,000 facts a day. The hosted quality gate and list-price target remain unmet. The [evaluation](results/evaluation.md) separates earlier experiments from the live sample.

## Live measurements

Across 10 completed topics the worker kept 32 of 170 candidates and rejected 138. The list-price floor is $3.691 per 1,000 kept. The budget target is $0.50. Only completed worker records enter this calculation. It excludes unpriced infrastructure and unreported retries.

The external smoke test made 14 sequential HTTPS fetches and delivered 12 distinct claims. Client p99 was 78.57 ms. This small probe includes internet latency and cannot establish peak server performance.

[Current JSONL](results/samples-current.jsonl) · [Recorded usage](results/live-summary.json) · [External fetches](results/site-check.txt) · [Reader comparison](results/live-reads.json)

## Tools and assistance

Python, FastAPI, Uvicorn, HTTPX, Beautiful Soup, SQLAlchemy, psycopg, Alembic, PostgreSQL with pg_trgm, SQLite response caching, optional Go gateway, HTML, CSS and JavaScript. Groq Free runs GPT-OSS 20B for writing and GPT-OSS 120B for judging. MiniLM uses NumPy, tokenizers and ONNX Runtime for similarity. Wikipedia revisions and linked trusted publishers provide public evidence. Earlier experiments include local Qwen and SmolLM. See [dependencies](pyproject.toml), [Go modules](gateway/go.mod) and [measurement commands](results/commands.md).

Docker Compose and Caddy target AWS EC2. Development and reporting used uv, Ruff, pytest, Playwright, Chrome, FFmpeg, ReportLab, PyMuPDF, Git and GitHub Actions. OpenAI Codex assisted with implementation, tests, debugging, documentation and packaging. The automated pipeline produced catalogue decisions. No manual fact labelling was used.

## Run locally

Use Python, uv, PostgreSQL with pg_trgm and optionally Go. The Python and Go versions are specified in pyproject.toml and gateway/go.mod. Put PostgreSQL tools on PATH or set PG_BIN to their directory. Configure GROQ_API_KEY in your shell for a free Groq organization. Keep it out of source control. From the checkout run

```sh
uv sync --frozen --extra evaluation
uv run --extra evaluation python -m scripts.cache_models
uv run --extra evaluation python scripts/local.py --gateway
```

For a larger local queue, set ADIIVA_JOBS_PER_MINUTE and pass --workers to the launcher. Compose also supports scaling the worker service. Open the loopback URL printed by the launcher (use the gateway port when enabled). For API-only delivery omit the gateway flag. The launcher creates a private cluster and separate application roles under .local. Use the review.token file inside the port directory for Reviewer. Keep it out of logs and recordings. Select a fresh subject, inspect the rejected candidates and open the cited revision. Change to Reader and choose the older age band and standard safety for the broadest results. A new profile starts independent history. Use server-issued request keys so expired retries can be recognized after cleanup. Legacy random keys can be treated as fresh after pruning. A missing topic can take several seconds or yield nothing. Create an empty file named stop in the port directory for graceful shutdown.

For Compose, provision independent long random alphanumeric DB_SECRET, API_SECRET, WORKER_SECRET and REVIEW_TOKEN values in the environment. Set GROQ_API_KEY for the worker and a separate random DEMO_TOKEN for reviewers. The worker downloads its pinned embedding model on first start. Run `docker compose up --build --wait`. The database volume persists. Back up existing data first. Migrations retire earlier approvals, preserving history. Compose started successfully on EC2. [A graceful EC2 reboot](results/reboot.txt) restored all services and preserved the published claims. [External reader checks](results/post-reboot.txt) passed after startup.

Read the interactive API schema at /docs. Reader sessions come from POST /v1/readers. Send the token as X-Reader-Token to POST /v1/request-id and POST /v1/fetch with the returned reader_id. Retry the identical request with the same request_id. Use a fresh key for the next page. Review operations require bearer authorization and generation needs a UUID Idempotency-Key. See scripts/smoke.py for an executable example.

## Verify

Set TEST_DATABASE_URL to an isolated PostgreSQL database with schema and extension privileges. Run the commands in [results](results/commands.md). The bundled regression fixtures live under tests and must never seed a running service. Offline unit tests do not require credentials. Live generation requires GROQ_API_KEY in the worker environment.
