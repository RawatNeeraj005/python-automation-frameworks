"""JSON state persistence so scheduled runs are incremental and do not re-alert.

State per KPI:
    last_evaluated_date  - newest date already evaluated; later runs only alert on newer dates
    alerted              - {date: iso timestamp the alert was sent}, pruned to the last 90 days
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd


class StateStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {"kpis": {}}

    def kpi(self, name: str) -> dict[str, Any]:
        return self.data["kpis"].setdefault(name, {"last_evaluated_date": None, "alerted": {}})

    def already_alerted(self, name: str, date: str) -> bool:
        return date in self.kpi(name)["alerted"]

    def record_alert(self, name: str, date: str, sent_at: str) -> None:
        self.kpi(name)["alerted"][date] = sent_at

    def set_last_evaluated(self, name: str, date: str) -> None:
        self.kpi(name)["last_evaluated_date"] = date

    def prune(self, keep_days: int = 90, today: pd.Timestamp | None = None) -> None:
        today = today or pd.Timestamp.today()
        cutoff = (today - pd.Timedelta(days=keep_days)).strftime("%Y-%m-%d")
        for k in self.data["kpis"].values():
            k["alerted"] = {d: t for d, t in k["alerted"].items() if d >= cutoff}

    def save(self) -> None:
        """Atomic write: a crash mid-write never leaves a truncated state file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, indent=2, sort_keys=True)
        os.replace(tmp, self.path)
