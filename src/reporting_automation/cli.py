"""Build and deliver the scheduled KPI report.

    python -m reporting_automation --frequency weekly --run-date 2025-12-29
    python -m reporting_automation --frequency monthly --run-date 2026-01-01 --recipients finance@example.com

Steps: resolve period -> (optional) queue Power BI refresh (stub) -> pull SQL ->
compute KPIs -> write Excel + HTML -> send email (dry run unless REPORT_EMAIL_MODE=smtp).
Database path comes from --db or the REPORT_DB_PATH environment variable; if the
file does not exist a synthetic demo database is created.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from automation_common.synthetic import build_sales_sqlite

from .email_sender import build_message, sender_from_env
from .kpis import SqlSource, build_kpi_pack
from .periods import report_periods
from .powerbi import PowerBIRefreshClient
from .render import render_email_html, render_excel


def run(frequency: str, run_date: date, db_path: Path, out_dir: Path, recipients: list[str],
        refresh_powerbi: bool = False) -> dict:
    if not db_path.exists():
        build_sales_sqlite(db_path)
    period, previous = report_periods(frequency, run_date)
    log = []
    if refresh_powerbi:
        req = PowerBIRefreshClient().trigger_refresh(dry_run=True)
        log.append(f"Power BI refresh (stub, not sent): {req.method} {req.url}")
    pack = build_kpi_pack(SqlSource(db_path), period, previous)
    xlsx = render_excel(pack, out_dir / f"kpi_report_{period.label}.xlsx")
    body = render_email_html(pack)
    (out_dir / f"kpi_email_{period.label}.html").write_text(body, encoding="utf-8")
    sender_addr = os.environ.get("SMTP_FROM", "reports@example.com")
    msg = build_message(sender_addr, recipients, f"Sales KPI report {period.label}", body, [xlsx])
    log.append(sender_from_env(out_dir / "outbox").send(msg))
    return {"period": period, "xlsx": xlsx, "pack": pack, "log": log}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scheduled KPI report builder")
    ap.add_argument("--frequency", choices=["daily", "weekly", "monthly"], default="weekly")
    ap.add_argument("--run-date", default=str(date.today()), help="ISO date the scheduler ran (default today)")
    ap.add_argument("--db", default=os.environ.get("REPORT_DB_PATH", "output/demo_sales.db"))
    ap.add_argument("--out", default="output/reporting")
    ap.add_argument("--recipients", nargs="+", default=["sales-leadership@example.com"])
    ap.add_argument("--refresh-powerbi", action="store_true", help="log the (stubbed) dataset refresh request")
    args = ap.parse_args(argv)
    res = run(args.frequency, date.fromisoformat(args.run_date), Path(args.db), Path(args.out),
              args.recipients, args.refresh_powerbi)
    print(f"Report period {res['period'].label}: {res['period'].start} to {res['period'].end}")
    print(res["pack"].headline.to_string(index=False, float_format=lambda v: f"{v:,.2f}"))
    for line in res["log"]:
        print(line)
    print(f"Workbook: {res['xlsx']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
