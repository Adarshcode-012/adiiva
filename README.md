# ADIIVA | Verified facts

[Open the local library](http://127.0.0.1:8765/) after starting the API. Ten English subjects have bounded two-source generators. Five categories link facts across subjects. Use synthetic reader UUIDs only.

**First walkthrough.** A fresh installation starts empty. Choose Reviewer and paste the token from the local file described below. Select Octopus and Live sources, then generate. Inspect the two links, hover over a check for its reason, download the audit JSON or replay. Switch to Reader and fetch Octopus as reader A. Try Animals with the same reader, then change to reader B. Try Mercury to select a sense. To prefill everything, generate each of the ten subjects in Reviewer. Unsupported names, including fictional and living-person subjects, never trigger arbitrary retrieval. Use the authenticated API reference for withdrawal, research panels, erasure and cleanup. The browser stores synthetic IDs in session storage and keeps the token in page memory until the tab reloads.

**Release status.** A working local prototype with $0 provider spend. The measured limits, restricted subject coverage, lack of independent population labels, and absence of a verified public host remain material. Earlier sections record interim experiments. The Phase 5 section reports the final writer and load measurements.

## Run locally

Install Python 3.13, uv and PostgreSQL 16. Put PostgreSQL's bin directory on PATH or set PG_BIN to that directory. Use a non-administrator account. The following commands run from the repository root.

~~~powershell
uv sync --frozen
uv run python scripts/local.py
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

### Hosted demo configuration

For a private Railway demo, create a persistent [PostgreSQL service](https://docs.railway.com/databases/postgresql) with backups, then deploy two services from the same Dockerfile. Use the private database URL through DATABASE_URL on both. Give REVIEW_TOKEN only to the API. Store the values in service secrets. Do not copy a development cluster into an image.

- Run `alembic upgrade head` once with the migration role before starting the services. Use a new database and keep migrations separate from the worker. Verify the schema before rollout.
- Let the API use the image default command and configure `/health` as its [deployment health check](https://docs.railway.com/guides/healthchecks).
- Set the private worker start command to `python -m adiiva.jobs`. It needs no public port. Start one replica and disable sleeping for both services.
- Restrict the demo to reviewers. Run the HTTP checks against the new host, restart the services and confirm the same job can be retrieved. Restore a backup into a separate database before relying on it. Keep a public launch gated on identity protection and rate limiting.

The image excludes tests, model files, local state and credentials. The verified environment is native Windows with PostgreSQL. A container build and remote deployment still require verification.

## Reproduce the tests

Set TEST_DATABASE_URL to a disposable PostgreSQL database with schema creation privileges. The suite creates a random schema for each integration test and removes that schema afterwards. On a running local instance you can use a separate database or let the tests isolate schemas on the local development cluster.

~~~powershell
$pw = (Get-Content -Raw .local/8765/db.password).Trim()
$env:TEST_DATABASE_URL = "postgresql://adiiva:${pw}@127.0.0.1:55431/postgres"
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
~~~

## HTTP contract

- POST /v1/generations with a reviewer token, a UUID Idempotency-Key header and `{"topic":"Venus","mode":"live"}`. Fixture mode is the offline default. Poll GET /v1/jobs/{id} with the token. Live mode supports the ten subjects below. Only Venus supports offline fixtures. The cap is 20 new jobs per minute for the local demo.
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

## Engineering decisions and interview notes

**Why this fixture?** [NASA](https://science.nasa.gov/venus/venus-facts/) and [ESA](https://www.esa.int/articles/about-us/directorates/science/venus-express/venusian-geography) report roughly 243 Earth days per rotation and 225 per orbit. The word “day” is ambiguous. The writer compares durations and the verifier separately parses the final text, so swapping “longer” and “less time” fails. The live adapter records retrieval time, normalized paragraph digest and zero-based Unicode offsets in whitespace-normalized paragraphs joined by line feeds. Only short quantity excerpts are retained. If the source pattern changes or published numbers disagree, the worker declines to publish. Fixture inputs are explicitly marked. Use fresh databases to compare modes because both refer to the same claim.

**Why a queue?** A database transaction reserves work with SKIP LOCKED. Source requests run outside the transaction. A 60-second lease plus attempt number prevents a stalled worker from committing after another worker takes over. Three attempts are allowed. The ledger records each outcome. The template writer makes zero model calls. API charges are zero and compute cost is unknown. This is not a measurement of all-in generation cost. No paid model credentials are needed for the fixture.

**Why PostgreSQL?** The row history, provenance foreign keys and bigint block allocator were adapted from the ADIIVA engineering kit. A single global claim ID links both topics. Per-reader transaction locks serialize competing deliveries. Receipts and seen rows commit together before the HTTP response. A retry checks current membership, withdrawal, expiry and approved version. A lost response can count as seen. A retry recovers the valid subset. A delivery already in flight can race withdrawal, so measure the last stale response in later load tests.

**Deliberate scope.** The Phase 1 writer has a controlled vocabulary and one comparison. Age, safety, neutrality and surprise are narrow template policies. They provide no general child-safety or enjoyment measurement. This is a local reviewer prototype. Public use needs authentication of reader identities, receipt expiry, abuse controls and a privacy review. No claim of production throughput, general precision, recall or model superiority is warranted.

**Verification record.** Phase 1 passed 21 tests including eight competing requests, ID boundary, stale leases, source failures and withdrawal. A live two-source HTTP run produced 1, 0, 1 for reader A, reader A through the other topic and reader B. After a full stop and restart, two seen entries remained and a fresh browser confirmed that both the old receipt and a new request omitted the withdrawn fact. The worker ran separately from the API. Codex assisted with design, source inspection, implementation, tests and documentation. The kit's sample comparisons and SQL informed the initial implementation.

## Phase 2 · Verification decisions

The API resolves English labels locally. An ambiguous Mercury request returns two choices before any receipt is written. Mercury (planet) has a live generator. Mercury (element) currently returns an empty catalogue. Exact aliases can start a job, while a cautious trigram fallback is confined to reads. Its thresholds are initial heuristics.

Trace a decision from a reviewer job to the reader as follows.

1. Inspect the two evidence records. Live offsets count Unicode code points from zero in the normalized paragraph stream, with an exclusive end. Subtract the passage start to recover a quantity inside the stored passage. The page digest identifies a capture, while the separate passage digest detects local changes. Keep excerpts internal. Fixture observations are synthetic. Archived v1 records lack full passage anchors and are marked legacy during replay.
2. Compare the period measurements in Earth days. The source-specific parsers must agree on both quantities and each source must match its configured URL. A changed measurement stops ingestion pending inspection. A solar day would be a different quantity.
3. Check the displayed wording independently. A closed grammar plus a small vocabulary confines approvals to one physical comparison. The standalone, imitation, reading profile, neutrality and contrast rules record separate reasons. Unrecognized language abstains. The two age bands share this conservative profile. A concrete comparison is a proxy for interest. The checks cannot certify arbitrary prose.
4. Inspect controls.reversal and controls.paraphrase. The worker tests both strings in an isolated function without publishing either. A verifier accepting both forces a held batch. The publication transaction checks the candidate again and resolves novelty using the canonical claim signature under a lock. Multiple links never create extra claims. A held batch does not automatically retract an older claim.
5. Join the candidate's job to its attempts to reconcile expenses. All attempts use zero billable model calls. Compute and hosting costs are unknown. Replay preserves historical novelty and runs the current rules. It is a regression check, not an independent accuracy measurement.

Tests exercise malformed claims, unit changes, shifted anchors, forged wording, paraphrase collisions and a verifier that always answers supported. The prototype runs all cheap checks on every candidate. It deliberately avoids a rejection cache while there is only one deterministic generator. Separate publisher credentials, broader sources, semantic duplicate detection and independent held-out evaluation remain open.

## Local model diagnostics

Run the optional CPU probe below. The first command installs the extra dependencies. The second fetches three public model snapshots from Xenova on Hugging Face and verifies SHA-256 digests for tokenizers and weights. Omit --download for offline runs. Models are never imported in the API or worker.

~~~powershell
uv sync --frozen --extra evaluation
uv run --extra evaluation python scripts/probe_models.py .local/models --download
~~~

| Controlled sentence | MobileBERT entailment | MiniLM cosine to original |
|---|---:|---:|
| Supported spin comparison | 0.1983 | 1.0000 |
| Equivalent orbit comparison | 0.1559 | 0.9516 |
| Reversed inequality | 0.0592 | 0.9830 |
| Unrelated detail absent from the passage | 0.0223 | 0.7683 |

These are individual scores from quantized ONNX inference. A 0.5 entailment cutoff would lose both supported phrasings. Cosine would merge a contradiction before a valid paraphrase. Use semantic similarity only to retrieve neighbours, then inspect quantities and direction. On a stove example, Toxic-BERT's maximum label scores were 0.0262 for the warning and 0.0260 for the imitation invitation. A toxicity threshold cannot establish child safety. The production grammar excludes both. These development controls measure specific failure modes. They provide no statistical estimate for unseen topics. Provider charges were zero and local compute was unpriced.

### Reproduce the local writer comparison

Use Python 3.13 and the CPU version of [llama.cpp b13863](https://github.com/ggml-org/llama.cpp/releases/tag/b13863). Set LLAMA_SERVER to the path of the extracted llama-server executable. The script fetches two pinned GGUF files only when --download is present. Allow about 800 MB for these files. After the first run, omit --download. Run from the repository root.

~~~powershell
uv run python -m scripts.compare_writers .local/models --server $env:LLAMA_SERVER --download --live
~~~

Omit --live to use the offline fixture. Each run freezes the packet before invoking the writers and keeps the experiments out of PostgreSQL. The models receive the same tightly specified sentence pattern, with a choice between longer and less time. Five seeds measure wording stability on one example. Each trial assumes an empty catalogue for novelty. Repetition across trials does not create new claims. Elapsed times cover rendering or local HTTP inference plus checks. They exclude model startup, download and evidence retrieval. With five runs p95 is the slowest sample.

A second probe asks which period is longer and exchanges A and B. It constrains the answer to a letter and scores both orders against the numeric evidence. Always selecting one position fails the pair. Neither probe estimates general factuality. Compare each model's raw responses and reasons before attributing a failure to factual error. A true observation can still miss the comparison or fall outside the grammar.

### Decision from the live Venus run

The two source adapters agreed on the two periods. All three writers received equivalent measurements. Each gate below counts passes out of five trials. Unknown and rejected outputs are both excluded from the pass count. The full run records a state per gate.

| Writer | Standalone | Safe | Age | Neutral | Contrast | Supported | Fresh | All | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Template | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 0.048 | 0.201 |
| SmolLM2 360M Q4_K_M | 0 | 0 | 0 | 0 | 4 | 0 | 5 | 0 | 1154 | 1213 |
| Qwen2.5 0.5B Q4_K_M | 3 | 3 | 3 | 3 | 4 | 0 | 5 | 0 | 1242 | 1749 |

SmolLM2 missed the comparison in all five trials. Qwen retained a placeholder once, gave both numbers without the required comparison once and reversed the inequality three times. The second Qwen output had the right numbers but failed the narrow sentence policy. Three reversals cleared every style gate. An independent numeric check caught each of them. In the separate order probe both models returned A twice, giving one correct answer per model.

Keep the deterministic renderer for this relation. The grammar favors template wording by construction and these trials share a single topic. The evidence supports a decision about this path only. The experiment incurred zero provider spend. Local CPU time has not been converted to money.

### Verification and remaining scope

The clean source export passed 67 tests on PostgreSQL 16. The live HTTP test ran separately with the two restricted database logins. Fresh and repeated delivery, withdrawal and restart were checked on local clusters. Negative permission tests confirmed that the API could not insert claims or publication links and the worker could not insert seen records or receipts. The Docker image and public hosting remain unverified.

The next evaluation needs grouped, independent topics and more source adapters. Keep derived examples and paraphrases with their parent topic. Compare full passages with a section-aware selector and a learned selector on a frozen validation panel before making claims about yield, safety, recall or throughput. No paid provider or hosted safety service is part of these experiments.

## Multi-topic research panel

The research track measures two questions separately. Can the system retrieve the correct measurement, and can a local model compare the two supplied quantities when the options change places? This is a numerical development panel. The reader catalogue remains restricted to the approved Venus comparison.

### Evidence and controls

- [JPL satellite elements](https://ssd.jpl.nasa.gov/sats/elem/) supply the named satellite, parent, epoch and period in days for 30 moons. Compare one orbit to one Earth day. Reject changed headers, missing or duplicate names, nonpositive periods and ties.
- [NIST isotopic compositions](https://physics.nist.gov/cgi-bin/Compositions/stand_alone.pl?ele=&ascii=ascii2&isotype=all) supply atomic number Z and mass number A. Compare Z protons with A minus Z neutrons. For each of the first 30 elements choose the highest reported fraction among non-tied isotopes with a composition value. Pin the selected identifiers so a change cannot silently shift the panel.
- Each capture records the source URL, response digest and compact evidence rows. The two NIST downloads differed at the byte level but yielded identical extracted measurements. The JPL digest matched. These are single-source measurements per topic. They do not count as independent corroboration.
- The runner supplies both values to the model. Decimal comparison provides the reference answer. Each question appears in both option orders with deterministic shuffling and constrained A/B output. An answer must be right in both orders for a topic to pass. This tests numerical selection, not the ability to derive particle counts or to write child-safe prose.

### Reproduce the evaluation

Use the same pinned local weights and llama-server as above. In PowerShell 7 run the following from the repository root. Use a new output file and check the exit code before installing a replacement panel. The panel command uses two public data downloads. No model requests leave loopback.

~~~powershell
uv run python -m scripts.panel .local/models --server $env:LLAMA_SERVER > .local/new-panel.json
if ($LASTEXITCODE -ne 0) { throw "Panel failed" }
uv run --extra evaluation python -m scripts.retrieve .local/new-panel.json .local/models > .local/retrieval.json
~~~

To inspect a completed panel in Swagger, set ADIIVA_RESEARCH_PANEL to its absolute path before starting the API. The local launcher also detects .local/8765/panel.json. The reviewer token is required for GET /v1/research and GET /v1/research/{topic}. Try Phobos and C-13. Loading validates each answer against the stored numbers. Only install trusted local artifacts. These routes never publish, create receipts or call inference. Model weights and result files stay out of Git.

### Measured results and training decision

| Model | Set | Questions correct | Topics correct in both orders | A answers | Median / p95 ms |
|---|---|---:|---:|---:|---:|
| SmolLM2 | Moons | 30/60 | 0/30 | 60 | 565 / 709 |
| SmolLM2 | Isotopes | 30/60 | 0/30 | 58 | 485 / 533 |
| Qwen2.5 | Moons | 36/60 | 14/30 | 36 | 701 / 883 |
| Qwen2.5 | Isotopes | 30/60 | 0/30 | 60 | 628 / 755 |

The timing covers a single local model request after startup. There were 240 calls and zero provider charges. CPU cost is unpriced. A constant position gets half the questions right and zero pairs right. Neither model earns a role in approving numerical claims.

MiniLM retrieved the correct row first on 57/60 queries and within five on 59/60. It ranked Deimos second, Io third and Umbriel seventeenth. Exact name and isotope matching found 60/60. The templated queries include the canonical identifier, so this favors exact matching. For the current workload use exact identifiers and deterministic arithmetic. Test aliases, misspellings and unfamiliar topics separately before training a retriever. The 60 cases share just two sources with repetitive question forms. Reusing them for tuning and evaluation would exaggerate performance. No fine-tuning or cloud training was performed.

The remaining phase gate requires broader topic classes, independent sources, and evaluation of generated facts on all seven criteria. The research panel cannot clear that gate.

### Search challenges

The retrieval command also runs 150 generated probes. The same 60 topics appear again, so these are development regressions. They do not measure performance on new subjects. The reviewer-only GET /v1/research/search?q=13C route uses normalization and returns lowercase topic keys for the detail route. A suggestion requires an explicit choice.

| Probe | Count | Normalized search | Unconditional MiniLM top result |
|---|---:|---|---|
| Mass before element, such as 13C | 30 | 30 matched | 15 correct |
| Space between symbol and mass | 30 | 30 matched | 30 correct |
| Delete second letter of moon name | 30 | 26 useful suggestions, 4 unknown | 1 correct |
| Two named moons | 30 | 30 ambiguous | Always chose one |
| Mass 999 outside the panel | 30 | 30 unknown | Always chose one |

Literal matching abstained on all 150. The MiniLM baseline always selects a row by design. Its behavior on two-name and missing queries tests the cost of forcing a choice. No abstention threshold was tuned. Normalized search protects numbers and offers single-edit suggestions only for longer alphabetic names. Short names and missing masses require exact resolution. A single clear identifier in an otherwise complex question does not establish user intent.

## Phase 3 · Paired sources and seven checks

In live mode, POST /v1/generations supports eight additional subjects. Each scoped rule in adiiva/domains.py names two separate publishers, extracts the required spans from visible text and records offsets, nearby text, timestamp, URL and normalized page digest. Missing, repeated or conflicting required spans prevent publication. Replaying uses the original captures. This is a small source-specific grammar with preselected relationships. Separate publishers can rely on the same underlying records, particularly for historical events. The checks cannot discover every contradiction elsewhere on a page.

| Reader category | Topics | Publishers |
|---|---|---|
| Animals | Octopus, Cow | SEA LIFE and Natural History Museum, Washington State and Alaska Fairbanks |
| Geography | Volcanoes, Lake Baikal | USGS and NOAA, NASA and ESA |
| History | Wright brothers, Apollo 11 | National Park Service and NASA, NASA and National Archives |
| Solar System | Mercury (planet), Moon, Venus | NASA and ESA |

Use live mode for every new subject. The offline Venus fixture remains separate. Groups support reading. Generate an individual topic first. A transaction assigns one signature to a sentence across both links. A new approved fact appends to the category. Rewrites must match a supported rendering and pass every gate. A period or exclamation mark is acceptable. The first trial incorrectly rejected a valid period. The second trial used the corrected rule on the same eight packets.

Run the following with the previously configured local models and llama-server. Add --snapshot followed by a saved trial JSON path to reuse evidence without contacting publishers. Write output outside version control and keep supporting excerpts internal.

~~~powershell
uv run python -m scripts.domain_trials .local/models --server $env:LLAMA_SERVER > .local/domain-trials.json
~~~

| Writer | Clear | True | Safe | Age | Neutral | Fun | New | All | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Template | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 0.10 / 0.29 |
| SmolLM2 | 8 | 7 | 7 | 7 | 7 | 8 | 8 | 7 | 1011 / 1274 |
| Qwen2.5 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 1346 / 1577 |

Every denominator is eight. Timings cover writing and checking, excluding model startup and source retrieval. Local inference cost zero provider dollars. Hardware costs remain unpriced. The model prompt supplies a sentence with a missing value. The test measures restricted completion and conformity to the grammar. SmolLM2 added a claim about a cow stomach chamber that the evidence did not support. Unfamiliar wording can trigger several conservative gates together. Interest is a concrete-detail proxy and both age bands use the same vocabulary. Each isolated trial assumes fresh history. Publication separately tests the actual signature against PostgreSQL.

Keep the cheaper deterministic writer in the serving system. No training was justified by eight guided completions. Free-form discovery, learned passage ranking and independent validation on natural children's questions remain unmeasured.

## Phase 4 · Receipts and erasure

POST /v1/request-id issues an opaque UUIDv7. Reuse it only for retries of the same request within 15 minutes. The embedded timestamp allows rejection after receipt cleanup. POST /v1/admin/prune-receipts removes up to 1,000 v7 receipts older than 20 minutes per authenticated call. Legacy UUIDs remain compatible. They expire logically from the stored timestamp and remain stored until erasure because they have no trusted age after pruning. Cleanup leaves the global claim history intact.

POST /v1/admin/erase-reader with a reviewer token and a JSON reader_id retires the synthetic UUID. In one transaction the same reader lock serializes fetch and deletion, a SHA-256 digest marks the retired high-entropy handle and both local history tables are cleared for that reader. Subsequent deliveries for the retired handle return 410. A response already committed may still be in flight. A different UUID has fresh history. The digest is a persistent pseudonymous identifier. Public deployment requires a real identity issuer, handle revocation and a backup retention policy. No child profiles or real identities belong in this demo.

## Phase 5 · Measurement and limits

The follow-up panel includes Diwali, verified against Children's Museum Houston and National Geographic Kids. The nine-topic rerun supersedes the eight-topic trial for release. Also try the cattle alias or the common spelling octupus.

| Writer | All / 9 | Clear | True | Safe | Age | Neutral | Fun | New | p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Template | 9 | 9 | 9 | 9 | 9 | 9 | 9 | 9 | 0.043 / 0.045 |
| SmolLM2 | 8 | 9 | 8 | 8 | 8 | 8 | 9 | 9 | 911 / 1280 |
| Qwen2.5 | 9 | 9 | 9 | 9 | 9 | 9 | 9 | 9 | 1059 / 1367 |

Run these from the repo with TEST_DATABASE_URL set to a disposable PostgreSQL instance. The second command creates and drops a random benchmark schema. Never benchmark a production host.

~~~powershell
uv run python -m scripts.evaluation .local/domain-trials.json .local/samples.jsonl
uv run python -m scripts.load_test --seconds 4
~~~

The export inserts the template first into a simulated empty catalogue. The other writers are scored against its signature. The 28 rows contain ten kept facts, 17 duplicate rejections and one unsupported cow draft. The nine domains passed 18 supported renderings and rejected 36 mutations, yielding 18 true positives, 36 true negatives, zero false positives and zero false negatives. This is a regression result for the controlled grammar. Because the grammar also constructed the tests, population precision and recall remain unknown.

The load driver and one Uvicorn instance shared a Windows machine. Each four-second step used 100 synthetic readers, two hot topics and a limit of three. The database held 100,000 synthetic claims across 1,000 topics with 50 extra links. Each stage starts with fresh readers. The generator drops arrivals over 50 ms late or beyond 32 pending calls. ASGI timing excludes scheduling and connection setup. Client timing starts at the planned arrival. No duplicate deliveries were observed.

| Offered / s | Completed / s | Dropped | Server p99 ms | Client p99 ms |
|---:|---:|---:|---:|---:|
| 10 | 10.2 | 0 | 12.05 | 31.02 |
| 25 | 25.1 | 0 | 11.74 | 34.21 |
| 50 | 50.0 | 0 | 10.72 | 38.89 |
| 100 | 57.4 | 160 | 26.06 | 516.82 |
| 250 | 88.5 | 640 | 20.57 | 142.46 |
| 2000 | 98.0 | 7601 | 14.83 | 131.67 |

50/s was the highest no-drop step. Short runs cannot establish sustained throughput. At peak the driver admitted just 399 of 8,000 requests. The first observed bottleneck is client scheduling or concurrency. Separate the load generator before diagnosing database capacity. Run extended soaks, failover tests and concurrent publishing on independent hosts.

**Economics.** Zero provider dollars were charged for all local trials, including rejected work. No all-in cost per thousand or 100,000/day capability was demonstrated. At 3 million kept facts/month the generation budget is $1,500. For a planning scenario only, two API hosts at $40 each, a $60 worker, two $150 database nodes, 500 GB at $0.10/GB and $60 for backups and monitoring total $550/month before network traffic and labor. These are illustrative inputs, not provider quotes or a sized deployment. At 200 average requests/s and three new facts each the system adds 1.555 billion history entries/month. At an assumed 80 bytes per entry that adds 124 GB/month per copy. Partition by reader, keep each reader on one durable writer and evaluate compact exact history against real access patterns. Cache ranked candidates only after measurement and always check the current version and withdrawal before delivery.
