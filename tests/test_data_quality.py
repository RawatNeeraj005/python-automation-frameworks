from pathlib import Path

import pandas as pd
import pytest

from data_quality_framework import ValidationEngine, load_config, load_datasets, register
from data_quality_framework.cli import main as dq_main
from data_quality_framework.demo_data import PLANTED, demo_datasets
from data_quality_framework.report import to_html, to_markdown
from data_quality_framework.rules import RuleOutcome

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "examples" / "data_quality" / "sales_rules.yaml"
NOW = pd.Timestamp("2026-01-01 06:00")


def cfg(rules, name="t"):
    for r in rules:
        r.setdefault("severity", "error")
    return {"datasets": {name: {"rules": rules}}}


def status(run, rule_name):
    return run.results.set_index("rule_name").loc[rule_name, "status"]


def test_not_null_unique_range_regex_basic():
    df = pd.DataFrame({"id": [1, 2, 2, 4], "qty": [1, 0, 5, None], "code": ["A1", "B2", "bad", None]})
    run = ValidationEngine(cfg([
        {"name": "nn", "type": "not_null", "column": "code"},
        {"name": "uq", "type": "unique", "column": "id"},
        {"name": "rg", "type": "range", "column": "qty", "min": 1, "max": 10},
        {"name": "rx", "type": "regex", "column": "code", "pattern": r"[A-Z]\d", "allow_null": True},
    ])).run({"t": df}, now=NOW, save_history=False)
    failed = run.results.set_index("rule_name")["rows_failed"].to_dict()
    assert failed == {"nn": 1, "uq": 2, "rg": 2, "rx": 1}


def test_referential_integrity_ignores_nulls_by_default():
    orders = pd.DataFrame({"pid": ["P1", "P9", None]})
    products = pd.DataFrame({"pid": ["P1", "P2"]})
    config = {"datasets": {
        "orders": {"rules": [{"name": "fk", "type": "referential_integrity", "column": "pid",
                              "reference_dataset": "products", "reference_column": "pid", "severity": "error"}]},
        "products": {"rules": []}}}
    run = ValidationEngine(config).run({"orders": orders, "products": products}, now=NOW, save_history=False)
    assert run.results.loc[0, "rows_failed"] == 1
    assert run.quarantine["orders"]["pid"].tolist() == ["P9"]


def test_freshness_pass_and_fail():
    df = pd.DataFrame({"ts": ["2025-12-31 20:00", "2025-12-30 10:00"]})
    rule = [{"name": "fresh", "type": "freshness", "column": "ts", "max_age_hours": 12}]
    ok = ValidationEngine(cfg(rule)).run({"t": df}, now=pd.Timestamp("2026-01-01 06:00"), save_history=False)
    late = ValidationEngine(cfg(rule)).run({"t": df}, now=pd.Timestamp("2026-01-02 06:00"), save_history=False)
    assert status(ok, "fresh") == "PASS"
    assert status(late, "fresh") == "FAIL"


def test_row_count_drift_uses_history(tmp_path):
    hist = tmp_path / "hist.json"
    rule = [{"name": "drift", "type": "row_count_drift", "max_pct_change": 20}]
    engine = ValidationEngine(cfg(rule), history_path=hist)
    first = engine.run({"t": pd.DataFrame({"a": range(100)})}, now=NOW)
    assert status(first, "drift") == "PASS" and "first run" in first.results.loc[0, "details"]
    second = engine.run({"t": pd.DataFrame({"a": range(50)})}, now=NOW)
    assert status(second, "drift") == "FAIL"
    assert "-50.0%" in second.results.loc[0, "details"]


def test_warning_severity_does_not_fail_run_or_quarantine():
    df = pd.DataFrame({"seg": ["A", "Z"]})
    run = ValidationEngine(cfg([{"name": "av", "type": "allowed_values", "column": "seg",
                                 "values": ["A"], "severity": "warning"}])).run({"t": df}, now=NOW, save_history=False)
    assert status(run, "av") == "WARN"
    assert run.passed
    assert run.quarantine["t"].empty


def test_broken_rule_reports_error_not_crash():
    df = pd.DataFrame({"a": [1]})
    run = ValidationEngine(cfg([{"name": "bad", "type": "not_null", "column": "missing_col"}])).run(
        {"t": df}, now=NOW, save_history=False)
    assert status(run, "bad") == "ERROR"


def test_unknown_rule_type_rejected(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("datasets:\n  t:\n    path: x.csv\n    rules:\n      - type: nope\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown rule type"):
        load_config(p)


def test_custom_rule_plugin():
    @register("even_only")
    def even_only(df, p, ctx):
        mask = df[p["column"]] % 2 != 0
        return RuleOutcome(len(df), int(mask.sum()), mask)

    run = ValidationEngine(cfg([{"name": "ev", "type": "even_only", "column": "n"}])).run(
        {"t": pd.DataFrame({"n": [2, 3, 4]})}, now=NOW, save_history=False)
    assert run.results.loc[0, "rows_failed"] == 1


def test_demo_detects_every_planted_defect_and_quarantines_rows():
    config = load_config(CONFIG)
    run = ValidationEngine(config).run(demo_datasets(), now=NOW, save_history=False)
    res = run.results.set_index("rule_name")
    for rule_name in PLANTED.values():
        assert res.loc[rule_name, "status"] == "FAIL", rule_name
    # clean + quarantine always add up to the input
    data = demo_datasets()
    for name, df in data.items():
        assert len(run.clean[name]) + len(run.quarantine[name]) == len(df)
    assert (run.quarantine["orders"]["_dq_failed_rules"] != "").all()
    assert not run.passed


def test_sample_csv_config_loads_and_runs():
    config = load_config(CONFIG)
    data = load_datasets(config, CONFIG.parent)
    run = ValidationEngine(config).run(data, now=pd.Timestamp("2024-03-01"), save_history=False)
    assert set(run.results["dataset"]) == {"orders", "customers", "products"}
    assert run.quarantine["orders"].empty   # generated sample has no planted defects


def test_reports_render():
    run = ValidationEngine(load_config(CONFIG)).run(demo_datasets(), now=NOW, save_history=False)
    md, html = to_markdown(run.results), to_html(run.results)
    assert "| orders | orders_pk_unique |" in md
    assert html.startswith("<!doctype html>") and "FAIL" in html


def test_cli_exit_code_and_outputs(tmp_path):
    code = dq_main(["--demo", "--now", "2026-01-01T06:00", "--out", str(tmp_path)])
    assert code == 1
    for f in ("dq_results.csv", "dq_report.md", "dq_report.html", "quarantine_orders.csv", "dq_history.json"):
        assert (tmp_path / f).exists(), f
