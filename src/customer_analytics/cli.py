"""Run the customer analytics pipeline.

    python -m customer_analytics --demo --out output/customer_analytics
    python -m customer_analytics --input data.csv --out output/customer_analytics   # Online Retail schema

Outputs: rfm_customers.csv, rfm_segments.csv, cohort_retention.csv, clv_summary.json,
historical_clv.csv, three PNG charts, and summary.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from automation_common.synthetic import make_online_retail

from .charts import clv_histogram, cohort_heatmap, rfm_segment_chart
from .clv import bgnbd_clv, historical_clv, simple_clv
from .cohorts import retention_matrix
from .prep import clean_transactions, to_orders
from .rfm import compute_rfm, segment_summary


def run(raw: pd.DataFrame, out: Path, gross_margin: float = 0.35) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    lines, stats = clean_transactions(raw)
    orders = to_orders(lines)
    rfm = compute_rfm(orders)
    seg = segment_summary(rfm)
    matrix, sizes = retention_matrix(orders)
    sclv = simple_clv(orders, gross_margin)
    hist = historical_clv(orders, gross_margin)
    bg, bg_note = bgnbd_clv(orders, gross_margin=gross_margin)

    rfm.to_csv(out / "rfm_customers.csv", index=False)
    seg.to_csv(out / "rfm_segments.csv", index=False)
    matrix.assign(cohort_size=sizes).to_csv(out / "cohort_retention.csv")
    hist.to_csv(out / "historical_clv.csv", index=False)
    if bg is not None:
        bg.to_csv(out / "bgnbd_clv.csv", index=False)
    (out / "clv_summary.json").write_text(json.dumps({"simple_clv": asdict(sclv), "bgnbd_note": bg_note,
                                                      "cleaning": stats}, indent=2), encoding="utf-8")
    rfm_segment_chart(seg, out / "rfm_segments.png")
    cohort_heatmap(matrix, out / "cohort_retention.png", sizes)
    clv_histogram(hist, out / "clv_distribution.png")

    md = ["# Customer analytics summary (synthetic data)", "",
          f"Rows in: {stats['input_rows']}, cancelled removed: {stats['cancelled_rows']}, "
          f"missing CustomerID removed: {stats['missing_customer_rows']}, clean: {stats['clean_rows']}", "",
          f"Customers: {rfm['CustomerID'].nunique()}, orders: {len(orders)}", "",
          "## RFM segments", "", seg.to_markdown(index=False) if _has_tabulate() else seg.to_string(index=False), "",
          "## Simple CLV", "",
          f"AOV {sclv.avg_order_value:,.2f} x {sclv.purchases_per_year} orders/yr x margin {sclv.gross_margin:.0%} "
          f"x lifespan {sclv.expected_lifespan_years} yrs (annual churn {sclv.annual_churn:.1%}) = **{sclv.clv:,.2f}**",
          "", f"BG/NBD: {bg_note}", ""]
    (out / "summary.md").write_text("\n".join(md), encoding="utf-8")
    return {"stats": stats, "rfm": rfm, "segments": seg, "matrix": matrix, "simple_clv": sclv, "bgnbd_note": bg_note}


def _has_tabulate() -> bool:
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RFM, cohort retention and CLV")
    ap.add_argument("--input", help="CSV in the Online Retail schema")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--out", default="output/customer_analytics")
    ap.add_argument("--gross-margin", type=float, default=0.35)
    args = ap.parse_args(argv)
    if args.demo:
        raw = make_online_retail()
    elif args.input:
        raw = pd.read_csv(args.input, encoding_errors="replace")
    else:
        ap.error("pass --demo or --input")
    res = run(raw, Path(args.out), args.gross_margin)
    print(res["segments"].to_string(index=False))
    c = res["simple_clv"]
    print(f"Simple CLV: {c.clv:,.2f} (AOV {c.avg_order_value:,.2f}, {c.purchases_per_year} orders/yr, "
          f"churn {c.annual_churn:.1%}, lifespan {c.expected_lifespan_years} yrs)")
    print(res["bgnbd_note"])
    print(f"Outputs written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
