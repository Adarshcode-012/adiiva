"""Print a monthly planning scenario from the exported ledger and Mumbai price snapshot."""

import json
from pathlib import Path

root = Path("results")
prices = json.loads((root / "mumbai.json").read_text())
live = json.loads((root / "live-summary.json").read_text())
days = 30
hours = days * 24
seconds = hours * 3600
average = 2000 * 0.10
egress_gb = average * seconds * 4000 / 1e9
rate = round(live["list_usd_per_1000_kept"], 3)
costs = {
    "generation": days * 100_000 / 1000 * rate,
    "database": 8 * hours * prices["r6i.xlarge"],
    "catalogue_storage": 2 * 650 * prices["gp3"],
    "history_storage": 2 * 500 * prices["gp3"],
    "fetch": 6 * hours * prices["c6i.large"],
    "workers": 8 * hours * prices["m6i.large"],
    "bandwidth": max(0, egress_gb - 100) * prices["egress"],
}
print(
    json.dumps(
        {
            "monthly_usd_estimate": {k: round(v, 2) for k, v in costs.items()},
            "total_usd": round(sum(costs.values()), 2),
            "per_thousand_usd": round(sum(costs.values()) / (100 * days), 3),
            "egress_gb": egress_gb,
            "demo_730h_usd": round(730 * (0.0224 + 0.005) + 20 * prices["gp3"], 2),
        },
        indent=2,
    )
)
