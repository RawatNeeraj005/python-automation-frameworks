"""RFM (recency, frequency, monetary) scoring and segmentation."""
from __future__ import annotations

import pandas as pd

SEGMENT_ORDER = ["Champions", "Loyal", "New / Promising", "Needs Attention", "At Risk", "Hibernating"]


def _quintile(s: pd.Series, ascending: bool = True) -> pd.Series:
    """Score 1-5 by quintile of rank (rank first, so ties never break qcut)."""
    r = s.rank(method="first", ascending=ascending)
    return pd.qcut(r, 5, labels=[1, 2, 3, 4, 5]).astype(int)


def segment(r: int, f: int) -> str:
    if r >= 4 and f >= 4:
        return "Champions"
    if r >= 3 and f >= 3:
        return "Loyal"
    if r >= 4 and f <= 2:
        return "New / Promising"
    if r <= 2 and f >= 3:
        return "At Risk"
    if r <= 2 and f <= 2:
        return "Hibernating"
    return "Needs Attention"


def compute_rfm(orders: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """orders: InvoiceNo, CustomerID, order_date, order_value (see prep.to_orders)."""
    if len(orders) < 5:
        raise ValueError("need at least 5 orders to build quintiles")
    as_of = as_of or orders["order_date"].max() + pd.Timedelta(days=1)
    rfm = orders.groupby("CustomerID").agg(
        last_order=("order_date", "max"),
        frequency=("InvoiceNo", "nunique"),
        monetary=("order_value", "sum"),
    )
    rfm["recency_days"] = (as_of - rfm["last_order"]).dt.days
    rfm["r_score"] = _quintile(rfm["recency_days"], ascending=False)   # recent -> 5
    rfm["f_score"] = _quintile(rfm["frequency"])
    rfm["m_score"] = _quintile(rfm["monetary"])
    rfm["rfm_cell"] = rfm["r_score"].astype(str) + rfm["f_score"].astype(str) + rfm["m_score"].astype(str)
    rfm["segment"] = [segment(r, f) for r, f in zip(rfm["r_score"], rfm["f_score"])]
    return rfm.drop(columns="last_order").reset_index()


def segment_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    total = rfm["monetary"].sum()
    out = (rfm.groupby("segment")
           .agg(customers=("CustomerID", "count"), avg_recency_days=("recency_days", "mean"),
                avg_frequency=("frequency", "mean"), revenue=("monetary", "sum"))
           .reindex([s for s in SEGMENT_ORDER if s in set(rfm["segment"])]))
    out["pct_customers"] = 100 * out["customers"] / out["customers"].sum()
    out["pct_revenue"] = 100 * out["revenue"] / total
    return out.round(2).reset_index()
