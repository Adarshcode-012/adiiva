# Hosted diagnostics

Run under the evaluation virtual environment with GROQ_API_KEY configured on a free organization.

```sh
python -m scripts.decisions --legacy-veto
python -m scripts.decisions
python -m scripts.hosted_trial articles/Octopus.json
python -m scripts.groq_usage
python -m pytest -q --tb=short
python -m scripts.gateway_bench --rate 100 --seconds 1
```

veto.txt measures rules only. groq-baseline.txt records the initial hosted failures-list experiment with prior examples supplied only for duplicate cases. groq-decisions.txt uses explicit per-axis verdicts and chronological same-topic history. The experiments differ in both prompt and history. They use knowledge alone, so neither demonstrates evidence verification. Expected outcomes are test requirements and never catalogue labels. Exit code 1 means the requested decisions still fail. The fixed holdout was scored more than once. Use a fresh blind sample before claiming generalization.

writer.json checks passage offsets and length for a frozen snapshot. Neither test publishes. groq-usage.json includes failed schema attempts where usage was returned. Each response is counted once by the local ledger, including retries with usage. See [Groq pricing](https://console.groq.com/docs/models). Paid-equivalent cost per thousand published facts is undefined without a publication run. The free plan cannot demonstrate 100,000 kept facts per day. The production worker has not been switched over. Never run the legacy worker for a public demonstration.

hosted-tests.txt contains the separate regression run. The initial database connection failed before PostgreSQL was restarted.
