"""Run the KPI monitor.

    python -m kpi_monitoring --demo --backfill            # evaluate the whole synthetic year
    python -m kpi_monitoring --data kpis.csv --config examples/kpi_monitoring/monitor.yaml

--teams adds the Teams notifier (dry run unless --send and TEAMS_WEBHOOK_URL are set).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from automation_common.synthetic import make_kpi_series

from .monitor import KpiMonitor, load_config
from .notifiers import ConsoleNotifier, TeamsWebhookNotifier
from .state import StateStore

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "examples" / "kpi_monitoring" / "monitor.yaml"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="KPI anomaly monitor")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--data", help="CSV with a 'date' column and one column per KPI")
    ap.add_argument("--demo", action="store_true", help="use the synthetic KPI series")
    ap.add_argument("--state", default="output/kpi_monitoring/state.json")
    ap.add_argument("--backfill", action="store_true", help="first run evaluates all history, not just the last day")
    ap.add_argument("--teams", action="store_true")
    ap.add_argument("--send", action="store_true", help="actually POST to Teams (requires TEAMS_WEBHOOK_URL)")
    args = ap.parse_args(argv)

    if args.demo:
        data = make_kpi_series()
    elif args.data:
        data = pd.read_csv(args.data, parse_dates=["date"])
    else:
        ap.error("pass --demo or --data")
    cfg = load_config(args.config)
    notifiers = [ConsoleNotifier()]
    teams = None
    if args.teams:
        teams = TeamsWebhookNotifier(dry_run=not args.send)
        notifiers.append(teams)
    monitor = KpiMonitor(cfg, notifiers, StateStore(args.state))
    lookback = 10_000 if args.backfill else None
    res = monitor.run(data, now=pd.Timestamp(data["date"].max()) + pd.Timedelta(hours=7), lookback_days=lookback)
    out = Path(args.state).parent
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([a.__dict__ for a in res.new_alerts]).to_csv(out / "alerts.csv", index=False)
    if teams and teams.sent_payloads:
        (out / "teams_payload_dry_run.json").write_text(json.dumps(teams.sent_payloads[-1], indent=2), encoding="utf-8")
    print(f"{len(res.new_alerts)} new alert(s); state saved to {args.state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
