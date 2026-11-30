"""Config-driven validation engine (pandas backend).

Flow: load YAML config -> load datasets -> evaluate every rule -> results table
-> split each dataset into clean rows and quarantined rows -> persist history
(row counts) for the next drift check.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .rules import REGISTRY, RunContext

RESULT_COLUMNS = ["run_ts", "dataset", "rule_name", "rule_type", "column", "severity",
                  "rows_checked", "rows_failed", "pass_rate_pct", "status", "details"]


@dataclass
class ValidationRun:
    results: pd.DataFrame
    clean: dict[str, pd.DataFrame]
    quarantine: dict[str, pd.DataFrame]

    @property
    def passed(self) -> bool:
        """True when no rule with severity 'error' failed."""
        failed = self.results[(self.results["status"] != "PASS") & (self.results["severity"] == "error")]
        return failed.empty


def load_config(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict) or "datasets" not in cfg:
        raise ValueError("config must contain a 'datasets' mapping")
    for name, ds in cfg["datasets"].items():
        for rule in ds.get("rules", []):
            if rule.get("type") not in REGISTRY:
                raise ValueError(f"{name}: unknown rule type '{rule.get('type')}'. "
                                 f"Known: {', '.join(sorted(REGISTRY))}")
            rule.setdefault("severity", "error")
            if rule["severity"] not in ("error", "warning"):
                raise ValueError(f"{name}: severity must be 'error' or 'warning'")
    return cfg


def load_datasets(cfg: dict[str, Any], base_dir: str | Path = ".") -> dict[str, pd.DataFrame]:
    """Load each dataset from its ``path`` (csv or parquet), relative to base_dir."""
    out = {}
    for name, ds in cfg["datasets"].items():
        path = Path(base_dir) / ds["path"]
        if path.suffix == ".parquet":
            out[name] = pd.read_parquet(path)
        else:
            out[name] = pd.read_csv(path, **ds.get("read_options", {}))
    return out


class ValidationEngine:
    def __init__(self, config: dict[str, Any], history_path: str | Path | None = None):
        self.config = config
        self.history_path = Path(history_path) if history_path else None

    def _load_history(self) -> dict[str, Any]:
        if self.history_path and self.history_path.exists():
            return json.loads(self.history_path.read_text(encoding="utf-8"))
        return {}

    def _save_history(self, datasets: dict[str, pd.DataFrame], now: pd.Timestamp) -> None:
        if not self.history_path:
            return
        hist = self._load_history()
        for name, df in datasets.items():
            hist[name] = {"row_count": len(df), "run_ts": now.isoformat()}
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        self.history_path.write_text(json.dumps(hist, indent=2), encoding="utf-8")

    def run(self, datasets: dict[str, pd.DataFrame], now: pd.Timestamp | None = None,
            save_history: bool = True) -> ValidationRun:
        now = now or pd.Timestamp.now()
        history = self._load_history()
        rows: list[dict[str, Any]] = []
        clean, quarantine = {}, {}

        for name, ds_cfg in self.config["datasets"].items():
            if name not in datasets:
                raise KeyError(f"dataset '{name}' is in the config but was not provided")
            df = datasets[name]
            ctx = RunContext(datasets=datasets, now=now, history=history.get(name, {}))
            fail_reasons = pd.Series([[] for _ in range(len(df))], index=df.index, dtype=object)
            for rule in ds_cfg.get("rules", []):
                rule_name = rule.get("name") or f"{rule['type']}:{rule.get('column', '')}"
                try:
                    outcome = REGISTRY[rule["type"]](df, rule, ctx)
                    status = "PASS" if outcome.rows_failed == 0 else "FAIL"
                    if status == "FAIL" and rule["severity"] == "warning":
                        status = "WARN"
                except Exception as exc:  # a broken rule is reported, not fatal
                    outcome = None
                    status, details = "ERROR", f"{type(exc).__name__}: {exc}"
                if outcome is not None:
                    details = outcome.details
                    if outcome.failed_mask is not None and rule["severity"] == "error":
                        for idx in df.index[outcome.failed_mask.to_numpy()]:
                            fail_reasons.at[idx].append(rule_name)
                checked = outcome.rows_checked if outcome else 0
                failed = outcome.rows_failed if outcome else 0
                rows.append({
                    "run_ts": now.isoformat(timespec="seconds"),
                    "dataset": name,
                    "rule_name": rule_name,
                    "rule_type": rule["type"],
                    "column": rule.get("column") or ",".join(rule.get("columns", [])),
                    "severity": rule["severity"],
                    "rows_checked": checked,
                    "rows_failed": failed,
                    "pass_rate_pct": round(100.0 * (checked - failed) / checked, 2) if checked else None,
                    "status": status,
                    "details": details,
                })
            bad = fail_reasons.map(len) > 0
            q = df[bad].copy()
            q["_dq_failed_rules"] = fail_reasons[bad].map("; ".join)
            q["_dq_run_ts"] = now.isoformat(timespec="seconds")
            quarantine[name] = q
            clean[name] = df[~bad].copy()

        if save_history:
            self._save_history(datasets, now)
        return ValidationRun(pd.DataFrame(rows, columns=RESULT_COLUMNS), clean, quarantine)
