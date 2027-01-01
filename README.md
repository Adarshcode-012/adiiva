# ADIIVA

ADIIVA turns public records into short facts for readers aged 6–12. Reviewers can inspect the supporting evidence, repeat a decision and withdraw a claim. Readers get up to ten eligible facts with no repeats across topics.

**Try it locally.** Follow [setup](#run-locally), open the [library](http://127.0.0.1:8765/) and choose Reviewer. Enter the local token, select Live sources and type Water. After publication, switch to Reader and fetch Water, then Chemistry. The same fact appears once for that reader. Switch readers to see it again. For an offline walkthrough use Venus and the fixture option.

Reader mode supports keyword search, illustrated topics and a random subject with **Surprise me**. Use the profile menu to switch demo readers. Each reader keeps separate history in the same tab. Reviewer mode includes evidence, seven check results, replay and a downloadable audit record. Artwork, styles and scripts are served locally from `adiiva/static`. The layout follows system dark mode, motion and transparency preferences.

## How it works

1. FastAPI queues reviewer requests in PostgreSQL. A worker resolves the topic, collects two records, checks agreement and writes a constrained sentence. All model experiments run locally. Serving requires no model weights or API keys.
2. Every candidate has seven decisions covering clarity, safety, age, neutrality, interest, truth and novelty. The catalogue keeps the evidence and decision history. Unsupported topics can return zero. The system currently attempts one claim per generation.
3. A single database function checks eligibility, records history and saves a retry receipt. The optional Go gateway batches concurrent exact alias requests. New subjects, ambiguous names and fuzzy searches go through FastAPI. Reader requests never launch internet searches.

## What was measured

| Local test | Result |
| --- | --- |
| Live subjects outside the original ten | 11 supported out of 12, including water, Japan, giraffe and Albert Einstein |
| Offline verification and publication | 11 new facts in 0.24 s from saved responses, excluding collection |
| Go gateway on 100,000 synthetic claims | 123,000 requests in 60.007 s, 2,049.8/s, server p99 39.64 ms, client p99 43.90 ms |
| Delivery integrity in that run | Zero errors, short responses or duplicate deliveries |
| Model provider charges | $0 |

The peak test used two hot aliases on loopback. The full 50 million fact catalogue, five million readers, mixed traffic, sustained 100,000 daily keeps and all-in costs remain unverified. A public source repository is available for review. The application runs locally. Use synthetic reader IDs and adult review for this prototype. Vocabulary and style rules cannot establish child safety or enjoyment.

[Engineering notes](docs/engineering.md) cover source selection, model comparisons, failure cases, measurement methods, cost estimates and deployment.

## Run locally

Install Python 3.13, uv and PostgreSQL 16. Put PostgreSQL's bin directory on PATH or set PG_BIN to that directory. Use a non-administrator account. The following commands run from the repository root.

~~~powershell
uv sync --frozen
uv run python scripts/local.py
# For the fast fetch path, use this instead with Go 1.26.1 or later
uv run python scripts/local.py --gateway
~~~

The launcher initializes PostgreSQL on loopback port 55431, applies Alembic migrations, and starts a worker and the API. Open [interactive API docs](http://127.0.0.1:8765/docs). The reviewer bearer token is in the ignored file `.local/8765/review.token`. In Swagger's Authorize dialog enter the token without the Bearer prefix. Do not share that file or the database password. Stop with Ctrl+C or create `.local/8765/stop`. Restart with the same command to reuse the database. This is persistent local storage while the host is available. There is no hosted public endpoint or boot service.

From a second terminal run the smoke test. Use a separate port and DB port for destructive withdrawal exercises. Never withdraw a claim on a demo instance you intend to keep using.

~~~powershell
uv run python scripts/smoke.py --live
# Alternative offline run
uv run python scripts/smoke.py
# On a separate, fresh instance running scripts/local.py --port 8766 --db-port 55432
uv run python scripts/smoke.py --port 8766 --live --withdraw
~~~

To run against an existing dedicated empty database set DATABASE_URL to a PostgreSQL URL and REVIEW_TOKEN to an unpredictable ASCII secret of at least 24 characters. Apply `uv run alembic upgrade head`. Run `uv run python -m adiiva.jobs` and `uv run uvicorn adiiva.api:create_app --factory` in separate processes. For managed hosting keep migration privileges separate from runtime roles, use TLS, restrict access, add backups and check database durability. The local launcher uses the owner for provisioning and migrations. It creates two login roles and applies scripts/runtime.sql on its own cluster. The API can queue work, deliver facts and withdraw them. The worker can publish but cannot read or write reader history. The API has a column grant on topic rank for row locking. The two roles are a development baseline. Only the API receives the reviewer token. Keep .local private, including all three database passwords.

## Reproduce the tests

Set TEST_DATABASE_URL to a disposable PostgreSQL database with schema creation privileges. The suite creates a random schema for each integration test and removes that schema afterwards. On a running local instance you can use a separate database or let the tests isolate schemas on the local development cluster.

~~~powershell
$pw = (Get-Content -Raw .local/8765/db.password).Trim()
$env:TEST_DATABASE_URL = "postgresql://adiiva:${pw}@127.0.0.1:55431/postgres"
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run python scripts/smoke.py --discover Water
# With Go installed
go -C gateway test ./...
go -C gateway vet ./...
uv run python -m scripts.gateway_bench --rate 2050 --seconds 60
~~~

## HTTP contract

- POST /v1/generations with a reviewer token, a UUID Idempotency-Key header and `{"topic":"Venus","mode":"live"}`. Fixture mode is the offline default. Poll GET /v1/jobs/{id} with the token. Live mode combines ten curated subjects with open discovery. Only Venus supports offline fixtures. The cap is 20 new jobs per minute for the local demo.
- POST /v1/runs/{id}/replay with a token and fresh Idempotency-Key recomputes the sentence decision from stored evidence. The original novelty result is historical. It makes no network request and cannot publish.
- POST /v1/fetch with a JSON body as below. Use a fresh request_id for each new delivery. Reusing a receipt is a retry. Changing the topic, age, limit or safety of an issued receipt returns 409. Unknown topics return an empty result immediately.
- POST /v1/admin/claims/{id}/withdraw takes a reviewer token and `{"reason":"Source correction"}`. The first reason and timestamp persist. Re-running generation cannot revive a withdrawn signature. The historical reviewer report remains intact.

~~~json
{
  "topic": "Solar System",
  "reader_id": "b242bfaf-dc76-4343-adeb-bd20f4290ff1",
  "request_id": "65015a5c-3b89-43ab-9285-98393dbbeaae",
  "band": "6-8",
  "safety": "strict",
  "limit": 10
}
~~~
