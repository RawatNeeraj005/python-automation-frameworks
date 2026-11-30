"""Orchestrates detection, alert de-duplication, notification and state."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .detectors import make_detector
from .notifiers import Alert, Notifier
from .state import StateStore


def load_config(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not cfg or "kpis" not in cfg:
        raise ValueError("config must contain a 'kpis' list")
    return cfg


@dataclass
class MonitorResult:
    detections: dict[str, pd.DataFrame]   # full detector output per KPI
    new_alerts: list[Alert]


class KpiMonitor:
    def __init__(self, config: dict[str, Any], notifiers: list[Notifier], state: StateStore):
        self.config, self.notifiers, self.state = config, notifiers, state

    def run(self, data: pd.DataFrame, date_col: str = "date", now: pd.Timestamp | None = None,
            lookback_days: int | None = None) -> MonitorResult:
        """Evaluate every configured KPI.

        Only dates after the KPI's ``last_evaluated_date`` can raise new alerts
        (first run: only the last ``lookback_days``, default from config or 1),
        and a date that already alerted is never alerted twice.
        """
        now = now or pd.Timestamp.now()
        lookback = lookback_days or int(self.config.get("first_run_lookback_days", 1))
        frame = data.sort_values(date_col).set_index(date_col)
        detections, alerts = {}, []
        for kpi in self.config["kpis"]:
            name, column = kpi["name"], kpi.get("column", kpi["name"])
            series = frame[column].astype(float)
            det = make_detector(kpi["detector"]).detect(series)
            detections[name] = det
            last = self.state.kpi(name)["last_evaluated_date"]
            if last:
                window = det[det.index > pd.Timestamp(last)]
            else:
                window = det[det.index > det.index.max() - pd.Timedelta(days=lookback)]
            for ts, row in window[window["is_anomaly"]].iterrows():
                d = ts.strftime("%Y-%m-%d")
                if self.state.already_alerted(name, d):
                    continue
                alerts.append(Alert(
                    kpi=name, date=d, value=float(row["value"]),
                    expected=None if pd.isna(row["expected"]) else float(row["expected"]),
                    lower=float(row["lower"]), upper=float(row["upper"]),
                    method=kpi["detector"]["method"], severity=kpi.get("severity", "warning")))
            if len(det):
                self.state.set_last_evaluated(name, det.index.max().strftime("%Y-%m-%d"))
        for n in self.notifiers:
            n.notify(alerts)
        for a in alerts:   # record only after notifiers succeeded
            self.state.record_alert(a.kpi, a.date, now.isoformat(timespec="seconds"))
        self.state.prune(today=now)
        self.state.save()
        return MonitorResult(detections, alerts)
