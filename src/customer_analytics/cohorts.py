"""Monthly acquisition-cohort retention matrix."""
from __future__ import annotations

import pandas as pd


def retention_matrix(orders: pd.DataFrame, max_months: int = 12) -> tuple[pd.DataFrame, pd.Series]:
    """Return (retention % matrix [cohort x months since first order], cohort sizes).

    Month 0 is always 100%. Cells that are not yet observable (the cohort is too
    recent) are NaN rather than 0, so young cohorts do not look like churn.
    """
    d = orders[["CustomerID", "order_date"]].copy()
    d["order_month"] = d["order_date"].dt.to_period("M")
    d["cohort"] = d.groupby("CustomerID")["order_month"].transform("min")
    d["age"] = (d["order_month"] - d["cohort"]).apply(lambda x: x.n)
    active = d.drop_duplicates(["CustomerID", "age"])
    counts = active.pivot_table(index="cohort", columns="age", values="CustomerID", aggfunc="nunique")
    counts = counts.reindex(columns=range(0, max_months + 1))   # keep every month column
    sizes = counts[0]
    matrix = counts.div(sizes, axis=0) * 100
    last_month = d["order_month"].max()
    for cohort in matrix.index:
        observable = (last_month - cohort).n
        matrix.loc[cohort, matrix.columns > observable] = float("nan")
        matrix.loc[cohort, (matrix.columns <= observable) & matrix.loc[cohort].isna()] = 0.0
    matrix.index = matrix.index.astype(str)
    sizes.index = sizes.index.astype(str)
    return matrix.round(1), sizes.astype(int)
