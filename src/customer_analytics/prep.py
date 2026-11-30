"""Clean Online-Retail-shaped transactions into a customer-level order table."""
from __future__ import annotations

import pandas as pd


def clean_transactions(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Return (clean line items, counts of rows removed by reason).

    Removes cancellations (InvoiceNo starting with 'C' or Quantity <= 0), rows
    without CustomerID (cannot be attributed) and non-positive prices.
    """
    stats = {"input_rows": len(df)}
    d = df.copy()
    d["InvoiceDate"] = pd.to_datetime(d["InvoiceDate"])
    cancelled = d["InvoiceNo"].astype(str).str.startswith("C") | (d["Quantity"] <= 0)
    stats["cancelled_rows"] = int(cancelled.sum())
    d = d[~cancelled]
    no_cust = d["CustomerID"].isna()
    stats["missing_customer_rows"] = int(no_cust.sum())
    d = d[~no_cust]
    bad_price = d["UnitPrice"] <= 0
    stats["non_positive_price_rows"] = int(bad_price.sum())
    d = d[~bad_price].copy()
    d["CustomerID"] = d["CustomerID"].astype(int).astype(str)
    d["Revenue"] = d["Quantity"] * d["UnitPrice"]
    stats["clean_rows"] = len(d)
    return d.reset_index(drop=True), stats


def to_orders(lines: pd.DataFrame) -> pd.DataFrame:
    """One row per invoice: customer, timestamp, order value."""
    return (lines.groupby(["InvoiceNo", "CustomerID"], as_index=False)
            .agg(order_date=("InvoiceDate", "min"), order_value=("Revenue", "sum"))
            .sort_values(["CustomerID", "order_date"]).reset_index(drop=True))
