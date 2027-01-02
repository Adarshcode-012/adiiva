# Hosted worker trial

Run from the repository root with the evaluation dependencies, a dedicated TEST_DATABASE_URL, local similarity model and GROQ_API_KEY for a free organization. The worker uses public passages, candidate text and article titles. Neither the API nor a reader request needs the model key. Only run live commands against the free plan. The client cannot detect a billing upgrade.

## Evaluation order

- [Original diagnostic](groq-decisions.txt) and [six missed checks](original-misses.json) came from the original scripts.decisions run. The corrected rubric requires a specific surprise, comprehensible concepts, attributed belief and documentary support for quantities. It contains no sentence exceptions.
- The one-time command `python -m scripts.decisions --fresh` produced [fresh.json](fresh.json) before production grounding. Keep this as a frozen result. The calibration command intentionally returns nonzero when any expected check is missed. These examples have no retrieved evidence and measure rubric behavior only.
- Run `python -m scripts.worker_trial` with an empty disposable schema. The [worker log](worker-run.txt) covers enqueueing, reservation, live retrieval, writing, judging, publication and a ranked delivery assertion where there are kept items. Bare Mercury requests a choice. The script then submits each meaning separately. Local snapshots stay under .local.
- Run `python -m scripts.export_worker` to export the decisions to ../ADIIVA-corrected. This checks each accepted quote against the article offsets and verifies secondary quotes against the saved publisher text.
- Run `python -m scripts.compare_hosted` for the [model comparison](comparison.json). The original .local/votes.json enables the historical misses audit. Both variants use the same writer and assert equal candidate signatures. Each model gets a separate empty catalogue. Repeated development examples measure accept/reject decisions without source packets. They cannot measure the correctness of newly generated facts.
- Run `python -m scripts.support_controls` for [source controls](support-controls.json). Each article contributes the first eligible short sentence and a second trial with evidence from another article. This is a check of attribution under an obvious mismatch. It cannot establish entailment accuracy on subtle paraphrases.
- Run `python -m pytest -q --tb=short` and `python -m scripts.gateway_bench --rate 100 --seconds 1` for the [local regression log](worker-tests.txt). The short gateway run is a smoke test.

## Production decisions

The writer chooses from retrieved passages. The judge receives each primary sentence, adjacent context and the closest independent sentences when available. It must reject unsupported claims and contradictions. Code verifies exact quotation and requires corroboration when the judge flags surprise. The publication transaction rechecks offsets and novelty. A quote can still be misinterpreted. The model also decides whether corroboration is required. Independent retrieval currently covers a small publisher map and lacks a second publisher for elemental Mercury.

A worker renews its job lease while waiting for Groq. An invalid structured judge response splits the batch and retries on the same model. A malformed singleton fails closed. Cached responses make retries resumable. Previously stored article snapshots and model responses stay outside Git.

## Cost and limits

The denominator is published claims. Sum recorded input and output tokens at [Groq list prices](https://console.groq.com/docs/models) per model across distinct successful generation calls, including rejected proposals, then multiply by 1,000 and divide by kept count. No unit cost exists for zero yield. This projects a cold run from cached usage. It excludes evaluation calls, infrastructure and failed requests without usage. Both judges already use low reasoning effort and batched prompts.

The free plan cannot demonstrate 100,000 facts per day. The pilot does not establish general yield or catalogue precision. No production deployment was performed.

## Reading the results

The revised 120B rubric caught all six old misses in a targeted retest. On the full brief, the score dropped from 17/21 to 15/21 because all six positive cases failed. The separate one-time score was 15/20 with five false rejections. Neither evaluation had source packets. On the source controls both models passed all four copies on True and failed all four mismatches.

| Judge | Kept | List USD per thousand | Brief decisions |
| --- | ---: | ---: | ---: |
| 120B | 4 | 4.029 | 15/21 |
| 20B | 14 | 0.539 | 18/21 |
| 20B then 120B | 6 | 2.364 | 14/21 |

Run `python -m scripts.first_pass` after the comparison for [two-stage usage](first-pass.json). This rechecks only 20B survivors, grouped by topic. The brief score intersects the two saved sets of decisions. A malformed diagnostic batch required splitting and reissuing it. Different batch composition can change judgments. For example, the targeted retest and full brief disagree on the 20B dolphin decision. The smaller judge also missed a technical vocabulary failure on the targeted retest. Keep 120B as the default pending a larger source-backed evaluation. No configuration achieved the requested price.
The final local test run set OPENBLAS_NUM_THREADS and OMP_NUM_THREADS to 1 after PostgreSQL ran out of memory during setup on an earlier run.
