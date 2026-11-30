"""Run all four sub-projects on synthetic data and write sample_output/.

    python scripts/run_demos.py

Every file under sample_output/ is produced by this script (fixed dates and
seeds, so reruns give the same numbers apart from run timestamps).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from automation_common.synthetic import write_samples  # noqa: E402
from customer_analytics.cli import main as ca_main  # noqa: E402
from data_quality_framework.cli import main as dq_main  # noqa: E402
from kpi_monitoring.cli import main as kpi_main  # noqa: E402
from reporting_automation.cli import main as report_main  # noqa: E402

OUT = ROOT / "sample_output"


def banner(title: str) -> None:
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    write_samples(ROOT / "data" / "sample")

    banner("1. data_quality_framework (demo data with planted defects)")
    code = dq_main(["--demo", "--now", "2026-01-01T06:00", "--out", str(OUT / "data_quality")])
    print(f"exit code {code} (1 = error-severity rules failed, as intended for the planted defects)")
    (OUT / "data_quality" / "dq_history.json").unlink(missing_ok=True)

    banner("2. reporting_automation (monthly report run on 2026-01-01, dry-run email)")
    report_main(["--frequency", "monthly", "--run-date", "2026-01-01", "--db", str(ROOT / "output" / "demo_sales.db"),
                 "--out", str(OUT / "reporting"), "--refresh-powerbi"])

    banner("3. kpi_monitoring (backfill over 2025, Teams notifier in dry-run)")
    kpi_main(["--demo", "--backfill", "--teams", "--state", str(OUT / "kpi_monitoring" / "state.json")])

    banner("4. customer_analytics (Online-Retail-shaped synthetic transactions)")
    ca_main(["--demo", "--out", str(OUT / "customer_analytics")])
    return 0


if __name__ == "__main__":
    sys.exit(main())
