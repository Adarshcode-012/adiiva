# Source-backed worker checks

## Build gate

Run `python -m scripts.assignment` with GROQ_API_KEY in a Groq Free organization. The [saved gate output](assignment.json) records the six assignment positives. The first six rows of the original decision fixture are evaluated against public passages identified by URL and SHA-256 in tests/assignment-sources.json. The hashes identify the text instead of embedding source facts in the application. An unavailable passage, an incomplete verdict, or a rejected example fails the command. The Verify workflow runs it before the container smoke test. A clean runner needs the GROQ_API_KEY repository secret and internet access. This is a regression set used during development. It cannot measure general accuracy.

The decision script calls the same gate before the remaining diagnostic cases. The earlier one-time fresh benchmark was left untouched.

## What changed

- The safety verdict now includes a risk category. Sexual content, mating and fatal poisoning fail even in a scientific or historical setting. Explicit safety exclusions override a permissive vote. The rules can overblock words with multiple senses. They cannot approve anything on their own.
- The judge reports accessible, hard word or hard idea. Age only fails on the latter two. A separate discovery category handles interest. The child can find a mechanism, warning, cultural practice or contrast interesting even when an adult already knows it.
- The judge copies the named subject from the candidate. Missing subjects, unbound pronouns and invented subject spans fail Clear.
- The judge classifies the relationship to the passage. Only entailment is eligible. The worker checks the quotation, offsets, surrounding context and contradiction verdict. A conservative temporal check rejects changed event clauses when both texts contain time connectives. This can reject legitimate paraphrases. Other meaning differences still depend on model judgment.
- The worker follows external citations from the English article across an allowlist of publisher hosts. It also retains previously known publisher pages as supplementary resources. It refuses cross-host redirects and ranks passages by shared terms. The writer receives related text before drafting. The judge selects a second sentence by index and the code recovers the exact quote and its original URL. A retrieved page alone provides no credit. Some topics lack eligible citations. A second publisher could share an underlying source with the first.
- The [20B log](quality-review.txt) includes resumed work and throttling. The smaller judge receives the same criteria and an explicit copy of the output schema because its first responses were malformed. Both models use strict structured output. Invalid replies trigger a format retry and smaller batches. An invalid singleton fails the job. Rate limits wait and resume on the same provider.

## Reproduction

Use the local setup in the README and an isolated TEST_DATABASE_URL with schema privileges. Retain the pre-change worker exports and variant.json in .local/before for historical comparisons. Article snapshots, raw model responses, secrets and the decision export remain outside Git.

```sh
python -m scripts.assignment
python -m scripts.worker_trial --quality
python -m scripts.review_trial
python -m scripts.recheck
python -m scripts.quality_report
python -m pytest -q --tb=short
python -m scripts.gateway_bench --rate 100 --seconds 1
```

The worker trial exercises enqueue, lease, generation, publication and delivery. The comparison runs the same writer responses against a separate empty catalogue and checks candidate signatures. The replay uses the original proposals and primary passages with current retrieval and skips publication. It cannot measure catalogue novelty. The [summary](quality.json) counts corroboration only when True passes and the selected independent quote is traceable. Candidate pools changed between trials. Comparing their yields does not isolate the effect of retrieval. See the [test log](quality-tests.txt) and [worker log](quality-worker.txt).

## What does not work

The free plan cannot demonstrate 100,000 facts per day. Some Fun explanations contain only the category none. The HTML report explains the category and preserves the raw value. This run focuses on quality. It does not re-estimate cost. Missing publisher coverage, factual variations and experience-dependent age judgments remain open risks. No deployment or external push was performed.
