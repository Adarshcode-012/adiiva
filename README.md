# ADIIVA · Curious Minds Fact Library

ADIIVA drafts short facts for children from public sources, checks each candidate and serves ranked facts without repeating a claim to the same reader.

## Demo Video

https://github.com/user-attachments/assets/0dea16a8-be2c-4869-91bf-f7b7326a473b

**[Try the live site](https://adiiva.13.201.4.79.sslip.io)**

## Try it

In Reader, search **Octopuses** twice. Switch to Reader B and try **Octupus**. Search **Mercury** to choose a meaning. Ages 9–12 and Standard safety give the widest selection.

Reviewer requires a private invitation. Select Live sources and submit **Octopus** to inspect the saved run, including rejected candidates, reasons and evidence. New topics can take longer than the page timeout.

## Run locally

Install uv and PostgreSQL with pg_trgm. Put PostgreSQL tools on PATH or set PG_BIN. Configure GROQ_API_KEY privately for generation. Run as a non-root user.

```sh
uv sync --frozen --extra evaluation
uv run --extra evaluation python -m scripts.cache_models
uv run --extra evaluation python scripts/local.py
```

Open the printed loopback URL. The catalogue starts empty. Use the private review.token in the local port directory for generation. See [deployment](deploy/README.md) and [test commands](results/commands.md).

## Results

The [ten-topic export](results/samples-current.jsonl) records 170 candidates, 32 kept and 138 rejected. After [two withdrawals](results/withdrawals.json), 30 remain active. [Recorded model usage](results/live-summary.json) cost $0 on the free plan and implies **$3.691 per 1,000 kept** at list prices, above the $0.50 all-in target. See the [evaluation and model comparison](results/evaluation.md).

## What doesn't work

- The judge approved a misleading Wright aircraft comparison and an outdated Lake Baikal mill claim. Both were withdrawn. Apollo 11 produced no approvals.
- The [live assignment gate](results/production-gate.json) failed on both positive and negative examples. It runs manually. The local peak test also missed the server latency target. Free Groq cannot demonstrate 100,000 kept facts per day.
- Public searches cannot generate unknown topics. Replay and withdrawal require server access. Some networks filter the demo hostname. Never bypass certificate warnings.

## Tools and AI assistance

Python, FastAPI, PostgreSQL, optional Go gateway, Docker Compose and Caddy. Groq GPT-OSS 20B drafts, GPT-OSS 120B judges and MiniLM checks similarity.

AI coding assistants were used throughout: OpenAI Codex for tests, debugging, documentation, frontend design and code review. I set the requirements and directed the work. The pipeline's own models drafted and judged every candidate. The two later corrections are recorded separately.
