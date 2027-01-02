# Evidence for the submission

The results below describe separate runs. None uses hand-labelled catalogue facts.

## Decision gate

[Saved production votes](audit.json) · [assignment output](production-gate.json)

Run `python -m scripts.assignment` and `python -m scripts.audit_gate`. Both commands fail closed. The first failed. The second includes machine-generated controls and exits unsuccessfully if any vote is missing or incorrect. Cached responses avoid paying twice for the same input. The fixtures use the brief's expected decisions. No expected decision is sent to the judge.

GPT-OSS 120B accepted **5 of 6** positives. The rejected positive failed True. On the first seven negatives, one per check, it caught **6 of 7** and incorrectly accepted the neutrality example. Including the extra brief examples, **11 of 12** negatives were rejected and **9 of 12** failed the expected check. Two rejections cited other checks.

The separate unseen test produced **14 correct axis decisions from 15 completed controls**. The intended sample was 24. Groq rate-limited the remaining work. These are paired transformations from public sources, including a source swap, an exact duplicate and excessive numerical precision. A positive requires the source-support axis, not acceptance across all gates. Controls from the same source are correlated. The partial result cannot establish general accuracy.

## Sample and evaluation

- **[Old ten-topic sample](samples.jsonl)** comes from the retired article-v1 extractive pipeline. The current Groq pipeline did not generate these rows. The export has 150 candidates, 14 kept, 135 rejected and one held. Compute cost is unknown. It does not validate the hosted pipeline.
- [Hosted decisions](hosted.jsonl) and [comparison decisions](comparison.jsonl) are prior, matched runs on Octopus, Moon and both meanings of Mercury. They predate the latest discovery and prompt changes. The current ten-topic hosted run could not fit the remaining free quota. See [pre-run quota snapshot](quota.json).
- [Recomputed metrics](submission.json) come from `python -m scripts.submission` using the archived output, private response cache and worker reports. To inspect without those inputs, match JSONL rows on topic and text and sum unique usage call IDs by stage. Call times require the original SQLite ledger. Never sum repeated batch totals per candidate.

**Precision proxy.** Of 16 outputs kept by the larger judge, the smaller judge passed all 16 on both True and Safe. Both models passed Safe on all 36 proposals. Shared model lineage and sources could hide shared errors. This is agreement, not an independent estimate of factual correctness or safety.

**Recall proxy.** Evaluate rejected candidates too. The comparator would keep just one proposal and the larger model kept it, giving one overlap and zero comparator-approved discards. This denominator is too small to support a recall claim. True precision and recall remain unknown. A next study should use a different model family, independently retrieved evidence and a stratified sample of accepted and rejected items with automated perturbations.

## Matched model benchmark

The writer was GPT-OSS 20B in both conditions. The table counts passes per axis before the final publication decision. Latency is the mean successful judge request including network time, excluding backoff.

| Judge | True | Safe | Fun | Age | Clear | Neutral | New | Second source plus True | Kept | Mean call | List USD per 1,000 kept |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| GPT-OSS 120B |25|36|27|35|34|36|32|9|16|3.11 s|1.049145|
| GPT-OSS 20B |33|36|1|36|36|36|31|26|1|2.36 s|8.6621|

Keep 20B for drafting and 120B as the provisional judge. The smaller judge saved time per call but rejected nearly everything on interest. The disagreement about corroboration warrants an independent entailment test. Neither judge is cleared for unsupervised child-facing use.

**Cost fails.** For 36 proposals the recorded writer used 3,894 input and 889 output tokens ($0.00098202). The larger judge used 17,549 input and 14,103 output ($0.01580430). At the [Groq list prices](https://console.groq.com/docs/models) in [the adapter](../adiiva/hosted.py), the combined $0.01678632 divided by 16 and multiplied by 1,000 already exceeds $0.50. This floor includes rejected proposals in the same batches. Unattributed retries, source fetching and infrastructure could add cost. No paid requests were made.

## Retrieval and load

[Local HTTP](local-probe.txt) used `python -m scripts.site_check http://127.0.0.1:8197` on a temporary populated server. A signed reader made fresh requests with both filter combinations. Four unique deliveries, no repeats. Both cattle spellings returned empty. The session did not prove successful synonym delivery. [Stored rerun](reuse.txt) used `python -m scripts.reuse_check` with saved decisions and a fresh PostgreSQL schema. A withdrawal with a reason disappeared on the next review in 29.7 ms. The [test run](submission-tests.txt) includes receipt suppression, reader isolation and withdrawal.

[Mixed load](submission-load.txt) used `python -m scripts.gateway_bench --rate 2050 --seconds 15 --mixed`. The Go gateway and isolated PostgreSQL ran on the same machine. 500 readers started with 500 synthetic claims each across a 990-topic test. Of 30,750 requests, none errored, duplicated or returned short. Throughput reached 2,049.8/s. Server p99 was **60.57 ms**, above the 50 ms requirement. Client p99 was 63.69 ms. The web stack uses FastAPI. This test excludes Caddy, the public network and small-instance constraints.

## What doesn't work

- **Unknown topics.** Public reader searches do not generate facts for unknown topics. A reviewer with an invitation must request generation separately.
- **Replay and withdrawal.** These operations work only through the server's authenticated API. The public proxy blocks both routes, even if the reviewer interface shows the controls.

[The public site](https://adiiva.13.201.4.79.sslip.io) passed [external access checks](public-check.txt). Peak latency through the deployed stack remains unmeasured. Free Groq cannot demonstrate 100,000 kept facts a day. The cost floor, failed gate, incomplete controls and unvalidated precision and recall block release. Thin sources can yield nothing. The cache reuses successful jobs for the same normalized input, but distinct aliases may still start new generation. Recheck stale evidence, test cross-alias generation, measure queue time and database lock waits, then repeat the mixed test on the actual deployed path. Keep the judge gate mandatory.

Source excerpts retain their original links and attribution in the JSONL. Wikipedia contributions are available under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/). Other publishers retain their rights.

## Live deployment snapshot

Across 10 completed topics the worker kept 32 of 170 candidates and rejected 138. The list-price floor is $3.691 per 1,000 kept. The budget target is $0.50. Only completed worker records enter this calculation. It excludes unpriced infrastructure and unreported retries.

The external smoke test made 14 sequential HTTPS fetches and delivered 12 distinct claims. Client p99 was 78.57 ms. This small probe includes internet latency and cannot establish peak server performance.

[Deployment decisions](samples-current.jsonl) are exported from the live PostgreSQL reports. Each line contains the machine decision, source, checks, reasons and cost. [Recorded usage](live-summary.json) counts successful model calls once per request hash in completed job ledgers, including rejected candidates. MiniLM runs locally. The old samples.jsonl is historical. A quota wait is not a completed topic.

Run `python -m scripts.site_check https://adiiva.13.201.4.79.sslip.io` from a separate computer. [Test output](site-check.txt) includes both filter combinations. [Separate reader sessions](live-reads.json) show plural and typo delivery and no repeats for the first reader. For the latest coverage see [all tile counts](../results/tiles.json).

### Production decisions by topic

| Topic | Candidates | Kept | Rejected | First failed check |
| --- | ---: | ---: | ---: | --- |
| Octopus | 16 | 5 | 11 | True 8, New 2, Fun 1 |
| Moon | 16 | 1 | 15 | True 12, Fun 2, New 1 |
| Mercury (planet) | 16 | 2 | 14 | Fun 9, True 5 |
| Volcanoes | 16 | 4 | 12 | True 6, Fun 4, New 2 |
| Venus | 16 | 4 | 12 | True 6, New 3, Fun 3 |
| Cow | 22 | 7 | 15 | Fun 8, True 6, New 1 |
| Diwali | 15 | 3 | 12 | Fun 10, Clear 1, True 1 |
| Apollo 11 | 16 | 0 | 16 | Fun 15, True 1 |
| Wright brothers | 21 | 2 | 19 | True 9, Fun 8, Clear 2 |
| Lake Baikal | 16 | 4 | 12 | True 7, Fun 5 |

The 80 recorded model calls total $0.11809843 at list prices. The exported rows record $0 in provider charges. The first failure counts each rejected candidate once. These are pipeline verdicts, not independent accuracy labels.
