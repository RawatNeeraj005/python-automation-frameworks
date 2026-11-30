"""Pull sales from SQL and compute the KPI pack for a period."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .periods import Period

ORDERS_SQL = """
SELECT order_id, order_line, order_date, customer_id, region, product_id, category,
       quantity, revenue, cost
FROM orders
WHERE order_date BETWEEN ? AND ?          -- sargable range on an indexed column
"""


class SqlSource:
    """Thin SQL reader. SQLite here; swap the connect() for pyodbc / a Fabric SQL
    endpoint connection in production (connection details from env / Key Vault)."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)

    def orders(self, start, end) -> pd.DataFrame:
        with sqlite3.connect(self.db_path) as con:
            df = pd.read_sql_query(ORDERS_SQL, con, params=(str(start), str(end)))
        df["order_date"] = pd.to_datetime(df["order_date"])
        return df

    def first_order_dates(self) -> pd.DataFrame:
        with sqlite3.connect(self.db_path) as con:
            return pd.read_sql_query(
                "SELECT customer_id, MIN(order_date) AS first_order_date FROM orders GROUP BY customer_id", con)


@dataclass
class KpiPack:
    period: Period
    previous: Period
    headline: pd.DataFrame          # kpi, current, previous, change_pct
    by_region: pd.DataFrame
    top_products: pd.DataFrame
    daily: pd.DataFrame
    notes: list[str] = field(default_factory=list)


def _headline(cur: pd.DataFrame, prev: pd.DataFrame, new_customers: tuple[int, int]) -> pd.DataFrame:
    def metrics(df: pd.DataFrame) -> dict[str, float]:
        orders = df["order_id"].nunique()
        revenue = float(df["revenue"].sum())
        return {
            "Revenue": revenue,
            "Orders": orders,
            "Average order value": revenue / orders if orders else 0.0,
            "Units": int(df["quantity"].sum()),
            "Gross margin %": 100 * (revenue - df["cost"].sum()) / revenue if revenue else 0.0,
            "Active customers": df["customer_id"].nunique(),
        }
    c, p = metrics(cur), metrics(prev)
    c["New customers"], p["New customers"] = new_customers
    rows = []
    for k in c:
        change = None if not p[k] else 100.0 * (c[k] - p[k]) / p[k]
        if k == "Gross margin %":   # percentage-point change for a ratio
            change = c[k] - p[k]
        rows.append({"kpi": k, "current": c[k], "previous": p[k], "change_pct": change})
    return pd.DataFrame(rows)


def build_kpi_pack(source: SqlSource, period: Period, previous: Period, top_n: int = 10) -> KpiPack:
    cur = source.orders(period.start, period.end)
    prev = source.orders(previous.start, previous.end)
    firsts = source.first_order_dates()
    firsts["first_order_date"] = pd.to_datetime(firsts["first_order_date"])

    def new_in(p: Period) -> int:
        return int(firsts["first_order_date"].between(pd.Timestamp(p.start), pd.Timestamp(p.end)).sum())

    notes = []
    if cur.empty:
        notes.append(f"No orders found for {period.label}; check the upstream load before sending.")
    headline = _headline(cur, prev, (new_in(period), new_in(previous)))

    by_region = (cur.groupby("region", as_index=False)
                 .agg(revenue=("revenue", "sum"), orders=("order_id", "nunique"))
                 .sort_values("revenue", ascending=False))
    total = by_region["revenue"].sum()
    by_region["share_pct"] = 100 * by_region["revenue"] / total if total else 0.0

    top_products = (cur.groupby(["product_id", "category"], as_index=False)
                    .agg(revenue=("revenue", "sum"), units=("quantity", "sum"))
                    .sort_values(["revenue", "product_id"], ascending=[False, True]).head(top_n))

    days = pd.date_range(period.start, period.end, freq="D")
    daily = (cur.groupby("order_date")["revenue"].sum().reindex(days, fill_value=0.0)
             .rename_axis("date").reset_index())
    return KpiPack(period, previous, headline, by_region.reset_index(drop=True),
                   top_products.reset_index(drop=True), daily, notes)
