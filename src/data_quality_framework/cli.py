"""Command line entry point.

    python -m data_quality_framework --config examples/data_quality/sales_rules.yaml --out output/dq
    python -m data_quality_framework --demo --out output/dq   # generate synthetic data with planted defects

Exit code 0 when no 'error' rule failed, 1 otherwise (so a scheduler or CI step
can stop downstream loads).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from .engine import ValidationEngine, load_config, load_datasets
from .report import summary, to_html, to_markdown

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "examples" / "data_quality" / "sales_rules.yaml"


def write_outputs(run, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    run.results.to_csv(out_dir / "dq_results.csv", index=False)
    (out_dir / "dq_report.md").write_text(to_markdown(run.results), encoding="utf-8")
    (out_dir / "dq_report.html").write_text(to_html(run.results), encoding="utf-8")
    for name, q in run.quarantine.items():
        if len(q):
            q.to_csv(out_dir / f"quarantine_{name}.csv", index=False)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Config-driven data quality checks")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--out", default="output/data_quality")
    ap.add_argument("--demo", action="store_true", help="use synthetic data with planted defects")
    ap.add_argument("--now", help="override current time (ISO) for reproducible freshness checks")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    if args.demo:
        from .demo_data import demo_datasets
        datasets = demo_datasets()
    else:
        datasets = load_datasets(cfg, base_dir=Path(args.config).parent)
    now = pd.Timestamp(args.now) if args.now else pd.Timestamp.now()
    out = Path(args.out)
    engine = ValidationEngine(cfg, history_path=out / "dq_history.json")
    run = engine.run(datasets, now=now)
    write_outputs(run, out)
    s = summary(run.results)
    print(f"{s['TOTAL']} rules: {s['PASS']} pass, {s['WARN']} warn, {s['FAIL']} fail, {s['ERROR']} error")
    for name, q in run.quarantine.items():
        print(f"  {name}: {len(run.clean[name])} clean rows, {len(q)} quarantined")
    print(f"Reports written to {out}")
    return 0 if run.passed else 1


if __name__ == "__main__":
    sys.exit(main())
