"""Storage growth and budget from the visible brief and operator-provided rates."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("--days", type=int, required=True)
    parser.add_argument("--average-rps", type=float, required=True)
    parser.add_argument("--facts-per-fetch", type=float, required=True)
    parser.add_argument("--copies", type=int, required=True)
    parser.add_argument("--history-bytes", type=float, required=True)
    for flag in ("compute-per-hour", "fixed-monthly", "storage-per-gb", "initial-gb"):
        parser.add_argument("--" + flag, type=float)
    args = parser.parse_args()
    data = json.loads(args.summary.read_text())
    growth = (
        args.days
        * 86400
        * args.average_rps
        * args.facts_per_fetch
        * args.history_bytes
        * args.copies
        / 1e9
    )
    rate = data["kept_per_second_cached"]
    daily = 100000
    output = {
        "inputs": vars(args),
        "daily_target": daily,
        "target_kept_s": daily / 86400,
        "catalogue_target": 50000000,
        "topic_target": 1000000,
        "reader_target": 5000000,
        "target_fetch_rps": 2000,
        "server_p99_limit_ms": 50,
        "generation_ceiling_usd": daily * args.days * 0.50 / 1000,
        "history_growth_gb": growth,
        "monthly_total_usd": None,
    }
    if rate and args.compute_per_hour is not None:
        per_thousand = data["provider_usd_per_1000_kept"] + 1000 * args.compute_per_hour / (
            3600 * rate
        )
        output["cached_generation_per_1000_usd"] = per_thousand
        if None not in (args.initial_gb, args.fixed_monthly, args.storage_per_gb):
            output["monthly_total_usd"] = (
                args.fixed_monthly
                + args.storage_per_gb * (args.initial_gb + growth)
                + daily * args.days * per_thousand / 1000
            )
    print(json.dumps(output, indent=2, default=str))


if __name__ == "__main__":
    main()
