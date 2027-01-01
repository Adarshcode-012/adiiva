# From topic to catalogue

A reviewer enters a subject. The API validates the input, resolves known meanings and records an idempotent job. Workers lease jobs so a crash can be recovered. An untrusted web page can supply text only. It cannot choose a tool, issue instructions or authorize publication.

## Generation and verification

    Topic -> Lease -> Article revision -> Ranked sentences
    Checks -> Novelty -> Approval -> PostgreSQL catalogue

The worker searches Simple English Wikipedia before English Wikipedia. It strips markup and hidden content, keeps section boundaries and records offsets, a digest and the revision URL. MiniLM scores candidate sentences. Extractive selection preserves the wording of the source and makes replay inexpensive. It also rejects useful passages that require a rewrite or context. A replay checks the saved text without publishing again.

## Storage and delivery

    Reader -> Session -> Topic resolution -> Delivery
    Ranked claims + History -> Receipt -> Cited response

The Go gateway accelerates known names. FastAPI handles discovery, spelling and alternate names. Ambiguous matches ask the reader to choose. An unknown subject can queue work without making inference part of the read request. If generation cannot produce suitable material, returning an empty result is intentional.

On upgrade, an exact normalized title and matching stored label reuse the previous subject ID. Conflicting aliases stop publication. The design follows the visible brief. White, tiny PDF lines requesting a custom header, a section title and an extra sample field were found and deliberately excluded.

# Why a candidate can fail

## Evidence and safety

The claim must match a saved span. Number checks, context exclusions and MobileBERT MNLI test support. This tests consistency with a source. A copied error can still pass. Independent publisher corroboration is missing. Personal topics are restricted and fictional claims need narrative context. Topic classification is heuristic.

Rules and Toxic-BERT reject restricted themes and imitation risk before publication. Both reader modes exclude prohibited material. Strict additionally hides caution subjects such as storms. Standard may include them after the safety checks. Neither mode is certified safe for children. A toxicity model can miss neutral descriptions of dangerous acts.

## Reading and interest

Length, vocabulary and numerical complexity drive age assignment. A named subject and sentence boundary checks help standalone clarity. Comparisons and unusual details contribute interest. Attribution and topic rules screen belief and politics. These proxies can miss subtle beliefs and cannot demonstrate a child's understanding or delight.

## Novelty and delivery

Signatures, changed-value checks and embedding similarity screen repeats. A per-subject publication lock prevents concurrent same-subject races. Different subjects may still admit simultaneous paraphrases. Block allocation keeps claim identity separate from ranking. A receipt ties a request to its parameters and approved versions. Retries recheck withdrawal. Reader erasure retires the handle. A new browser session can start new history.

# What the experiment found

## Frozen article experiment

The database export contains 150 proposals over 10 topics. The pipeline kept 14, rejected 135 and held 1 for a possible changed value. Tiger yielded no keeps. Repeat candidate signature overlap was 1.0 on each frozen article. That measures reproducibility of the draft set, not agreement with external reality or stable output after a source edit.

## Writer comparison

Each writer proposed a first choice on the same evidence. Qwen passed all checks on 2 of 10, SmolLM on 0 and MiniLM extraction on 0. Mean writer seconds were 1.36, 1.20 and 0.63 respectively. Production evaluates a ranked batch instead. Extraction remains the auditable baseline. A rewriting model would need independent entailment checks and a larger comparison before adoption.

## Referee failure

Qwen and SmolLM each repeated the same six-bit response on 143 of 150 items. DeBERTa marked every claim supported and none safe. These votes cannot establish precision or recall. The recall denominator is empty. There was no manual labelling. A stronger independent judge should first distinguish controlled corruptions, then measure disagreement on both kept and rejected items. Catalogue novelty requires a separate history check.

Results are traceable to results/topics.txt, summary.json and independent.json. Per-axis writer counts, vote distributions, token counts and times are recorded there. Writer novelty uses normalized exact matches within the comparison. The generative judges scored six axes and left novelty to code. The sample is narrow and dominated by animals.

# Capacity and operating cost

## Prototype measurements

Serial generation reached 0.5904 keeps per second. Three concurrent workers reached 1.3639 with matching decisions against 1.1574 required for 100,000 per day. The parallel run excludes model startup and both use frozen articles. Sustained live throughput is unknown. Signed fetches initially took 63.46 ms at server p99. After increasing database buffers the run reached 2,049.9 requests per second with 38.19 ms server p99 and 168.46 ms client p99. An identical repeat hit 337.54 ms server p99. The 50 ms target is unresolved. Both runs had zero errors or duplicates. The workload uses 990 topic aliases, 500 readers with 500 previous claims each and a limit of 10. See results/parallel.json, signed.txt, buffer.txt, repeat.txt and capacity.json.

## Growth and monthly budget

At sustained peak with full responses, measured row and index space implies 5,334 GB of additional history per 30 days before replication. Actual demand is unknown. For 50 million claims across 1 million topics, replace the embedding scan with partitioned vector search and exact reranking. Partition histories by reader for 5 million readers. Keep delivery and receipts atomic, cache ranked IDs and invalidate withdrawals before serving. Load test cold lookups and hot readers separately.

Local provider spend was $0 per 1,000 keeps. The all-in target permits $1,500 for monthly generation at the target volume. Total cost remains unknown. Add measured worker hours at the host rate, persistent storage, backups, serving and traffic. The estimator accepts rates. It cannot prove affordability from cached execution alone.

## Implementation credits

Python, FastAPI, Uvicorn, Pydantic, HTTPX, Beautiful Soup, SQLAlchemy, psycopg, Alembic, PostgreSQL, Go, pgx, HTML, CSS and JavaScript. Local inference uses NumPy, ONNX Runtime, Tokenizers, Xenova MiniLM, MobileBERT MNLI, Toxic-BERT and NLI DeBERTa xsmall, plus llama.cpp with Qwen2.5 0.5B Instruct and SmolLM2 360M Instruct. Tooling includes uv, Ruff, pytest, Docker Compose, GitHub Actions, Playwright, Chrome, FFmpeg, PyMuPDF, ReportLab, PowerShell and Git. OpenAI Codex assisted design, implementation, tests, analysis and documentation.
