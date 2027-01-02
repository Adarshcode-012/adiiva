# Public API walkthrough

[Video](demo.mp4) · [Live responses](../results/live-reads.json) · [Worker output](../results/samples-current.jsonl) · [Duration](../results/demo.txt)

This is a captioned rendering of live deployment data, not a browser screen recording. To reproduce it, open the [site](https://adiiva.13.201.4.79.sslip.io), use Reviewer with the private invitation off camera, select Live sources, enter Octopus and click Generate and verify. Expand the first kept and rejected rows. Switch to Reader, select Ages 9–12 and Standard safety. Search Octopuses, then Octopus. Switch to Reader B, search Octupus and then Mercury.

**00:00   A reviewer submits Octopus**

This walkthrough uses the deployed job record and actual HTTPS responses. Quota waits are condensed.

**00:09   What supports the first result?**

The worker checks the quote against a saved article. Exact quotation alone cannot prove the new sentence preserves its meaning.

**00:18   How the judge explained its vote**

The seven checks cover truth, safety, interest, age, clarity, neutrality and novelty. These are model judgments.

**00:27   A candidate that stayed out**

The audit keeps rejected proposals and their reasons. Only published claims reach the public reader.

**00:36   Try a plural search**

Reader A opens the published catalogue. The API chooses unseen claims without making a generation call.

**00:45   What can slip through?**

A short technical detail can still lack context or surprise. Passing the model’s Fun check does not establish that a child would repeat it.

**00:54   Ask again as Reader A**

A new request for the same subject excludes previously delivered claims, including those found under another spelling.

**01:03   Change readers and try a typo**

The second reader has independent history. The misspelling resolves to the same set returned for the plural.

**01:12   Leave the meaning open**

Mercury returns a choice. No claim is delivered until the reader chooses a meaning.
