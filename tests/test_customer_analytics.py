import numpy as np
import pandas as pd
import pytest

from automation_common.synthetic import make_online_retail
from customer_analytics.cli import run as run_pipeline
from customer_analytics.clv import bgnbd_clv, historical_clv, simple_clv
from customer_analytics.cohorts import retention_matrix
from customer_analytics.prep import clean_transactions, to_orders
from customer_analytics.rfm import compute_rfm, segment, segment_summary


@pytest.fixture(scope="module")
def orders():
    lines, _ = clean_transactions(make_online_retail())
    return to_orders(lines)


def tiny_orders():
    rows = [("1", "A", "2025-01-05", 10), ("2", "A", "2025-02-07", 20), ("3", "B", "2025-01-20", 30),
            ("4", "C", "2025-02-01", 40), ("5", "C", "2025-03-03", 50), ("6", "C", "2025-03-20", 5)]
    df = pd.DataFrame(rows, columns=["InvoiceNo", "CustomerID", "order_date", "order_value"])
    df["order_date"] = pd.to_datetime(df["order_date"])
    return df


def test_cleaning_removes_cancellations_and_missing_customers():
    raw = make_online_retail()
    lines, stats = clean_transactions(raw)
    assert stats["cancelled_rows"] > 0 and stats["missing_customer_rows"] > 0
    assert (lines["Quantity"] > 0).all() and lines["CustomerID"].notna().all()
    assert not lines["InvoiceNo"].astype(str).str.startswith("C").any()
    assert stats["input_rows"] - stats["cancelled_rows"] - stats["missing_customer_rows"] \
        - stats["non_positive_price_rows"] == stats["clean_rows"]


def test_rfm_scores_and_segments(orders):
    rfm = compute_rfm(orders)
    for col in ("r_score", "f_score", "m_score"):
        assert set(rfm[col]) == {1, 2, 3, 4, 5}
    # most recent customer must have the top recency score
    assert rfm.loc[rfm["recency_days"].idxmin(), "r_score"] == 5
    summ = segment_summary(rfm)
    assert summ["customers"].sum() == len(rfm)
    assert summ["pct_revenue"].sum() == pytest.approx(100, abs=0.05)


@pytest.mark.parametrize("r,f,expected", [(5, 5, "Champions"), (3, 3, "Loyal"), (5, 1, "New / Promising"),
                                          (1, 5, "At Risk"), (1, 1, "Hibernating"), (3, 1, "Needs Attention")])
def test_segment_rules(r, f, expected):
    assert segment(r, f) == expected


def test_retention_matrix_known_values():
    m, sizes = retention_matrix(tiny_orders())
    assert sizes.to_dict() == {"2025-01": 2, "2025-02": 1}
    assert m.loc["2025-01", 0] == 100
    assert m.loc["2025-01", 1] == 50      # A came back in Feb, B did not
    assert m.loc["2025-02", 1] == 100     # C ordered in March
    assert np.isnan(m.loc["2025-02", 2])  # not observable yet -> NaN, not 0


def test_retention_month0_is_100(orders):
    m, _ = retention_matrix(orders)
    assert (m[0] == 100).all()
    assert m.drop(columns=0).max().max() <= 100


def test_simple_clv_formula(orders):
    c = simple_clv(orders, gross_margin=0.4)
    assert 0 < c.annual_churn < 1
    assert c.clv == pytest.approx(c.avg_order_value * c.purchases_per_year * 0.4 * c.expected_lifespan_years,
                                  rel=1e-2)   # inputs are rounded to 2 dp


def test_historical_clv(orders):
    h = historical_clv(orders, 0.5)
    assert h["historical_clv"].sum() == pytest.approx(orders["order_value"].sum() * 0.5, abs=len(h) * 0.005)


def test_bgnbd_optional(orders):
    result, note = bgnbd_clv(orders)
    try:
        import lifetimes  # noqa: F401
        assert result is not None
    except ImportError:
        assert result is None and "skipped" in note


def test_pipeline_writes_outputs(tmp_path):
    res = run_pipeline(make_online_retail(), tmp_path)
    for f in ("rfm_customers.csv", "rfm_segments.csv", "cohort_retention.csv", "historical_clv.csv",
              "clv_summary.json", "summary.md", "rfm_segments.png", "cohort_retention.png", "clv_distribution.png"):
        assert (tmp_path / f).exists(), f
    assert (tmp_path / "rfm_segments.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert res["stats"]["clean_rows"] > 0
