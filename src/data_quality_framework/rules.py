"""Rule implementations for the pandas backend.

Each rule receives a DataFrame plus a RunContext and returns a RuleOutcome.
Row-level rules return a boolean ``failed_mask`` aligned to the frame so the
engine can quarantine failing rows. Dataset-level rules (freshness, row-count
drift) return ``failed_mask=None`` and are never used for quarantine.

New rules are added with the ``@register("type_name")`` decorator; the YAML
``type`` field selects the rule.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd


@dataclass
class RunContext:
    """Information a rule may need beyond its own dataset."""
    datasets: dict[str, pd.DataFrame]
    now: pd.Timestamp
    history: dict[str, Any] = field(default_factory=dict)  # previous row counts etc.


@dataclass
class RuleOutcome:
    rows_checked: int
    rows_failed: int
    failed_mask: pd.Series | None
    details: str = ""


RuleFn = Callable[[pd.DataFrame, dict, RunContext], RuleOutcome]
REGISTRY: dict[str, RuleFn] = {}


def register(name: str) -> Callable[[RuleFn], RuleFn]:
    def deco(fn: RuleFn) -> RuleFn:
        REGISTRY[name] = fn
        return fn
    return deco


def _require(params: dict, *keys: str) -> None:
    missing = [k for k in keys if k not in params]
    if missing:
        raise ValueError(f"rule is missing parameter(s): {', '.join(missing)}")


def _row(mask: pd.Series, details: str = "") -> RuleOutcome:
    mask = mask.fillna(True).astype(bool)
    return RuleOutcome(len(mask), int(mask.sum()), mask, details)


@register("not_null")
def not_null(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    _require(p, "column")
    return _row(df[p["column"]].isna())


@register("unique")
def unique(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    cols = p.get("columns") or [p["column"]]
    # every row that shares a key with another row fails, so all copies are quarantined
    return _row(df.duplicated(subset=cols, keep=False), f"key: {', '.join(cols)}")


@register("range")
def value_range(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    _require(p, "column")
    s = pd.to_numeric(df[p["column"]], errors="coerce")
    bad = s.isna() if not p.get("allow_null", False) else pd.Series(False, index=df.index)
    if "min" in p:
        bad |= s < p["min"] if p.get("inclusive", True) else s <= p["min"]
    if "max" in p:
        bad |= s > p["max"] if p.get("inclusive", True) else s >= p["max"]
    return _row(bad, f"min={p.get('min')}, max={p.get('max')}")


@register("regex")
def regex(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    _require(p, "column", "pattern")
    pattern = re.compile(p["pattern"])
    s = df[p["column"]]
    ok = s.astype("string").str.fullmatch(pattern)
    if p.get("allow_null", False):
        ok = ok | s.isna()
    return _row(~ok.fillna(False).astype(bool), f"pattern={p['pattern']}")


@register("allowed_values")
def allowed_values(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    _require(p, "column", "values")
    return _row(~df[p["column"]].isin(p["values"]), f"{len(p['values'])} allowed values")


@register("referential_integrity")
def referential_integrity(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    _require(p, "column", "reference_dataset", "reference_column")
    ref_name = p["reference_dataset"]
    if ref_name not in ctx.datasets:
        raise ValueError(f"reference dataset '{ref_name}' is not loaded")
    ref = set(ctx.datasets[ref_name][p["reference_column"]].dropna())
    s = df[p["column"]]
    bad = ~s.isin(ref)
    if p.get("allow_null", True):
        bad &= s.notna()  # nulls are a not_null concern, not an orphan
    return _row(bad, f"-> {ref_name}.{p['reference_column']}")


@register("freshness")
def freshness(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    _require(p, "column", "max_age_hours")
    latest = pd.to_datetime(df[p["column"]], errors="coerce").max()
    if pd.isna(latest):
        return RuleOutcome(len(df), len(df), None, "no valid timestamps")
    age_h = (ctx.now - latest).total_seconds() / 3600
    failed = age_h > p["max_age_hours"]
    return RuleOutcome(1, int(failed), None,
                       f"latest={latest:%Y-%m-%d %H:%M}, age={age_h:.1f}h, limit={p['max_age_hours']}h")


@register("row_count_drift")
def row_count_drift(df: pd.DataFrame, p: dict, ctx: RunContext) -> RuleOutcome:
    """Compare the row count with the previous run (history) or a fixed baseline."""
    _require(p, "max_pct_change")
    baseline = p.get("baseline") or ctx.history.get("row_count")
    n = len(df)
    if not baseline:
        return RuleOutcome(1, 0, None, f"rows={n}, no baseline yet (first run)")
    change = 100.0 * (n - baseline) / baseline
    failed = abs(change) > p["max_pct_change"]
    return RuleOutcome(1, int(failed), None,
                       f"rows={n}, baseline={baseline}, change={change:+.1f}%, limit=+/-{p['max_pct_change']}%")
