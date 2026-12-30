"""CLI runner to execute VaultRAG 105-case reproducible evaluation benchmark."""
from __future__ import annotations

import json

from apps.api.app.database import SessionLocal, init_db
from apps.api.app.routers.evaluation import run_benchmark


def main() -> None:
    init_db()
    with SessionLocal() as db:
        report = run_benchmark(db, triggered_by="cli_benchmark")
    print(json.dumps({
        "run_id": report["run_id"],
        "total_cases": report["total_cases"],
        "passed_cases": report["passed_cases"],
        "metrics": report["metrics"],
        "strategy_comparison": report["strategy_comparison"],
    }, indent=2))


if __name__ == "__main__":
    main()
