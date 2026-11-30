"""Seeded synthetic data generators shared by all four sub-projects.

Everything here is SYNTHETIC. The same seed always yields the same frames, so
tests and the committed sample outputs are reproducible.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

REGIONS = ["Northeast", "Southeast", "Midwest", "West"]
CATEGORIES = {
    "Electronics": 120.0,
    "Home": 45.0,
    "Apparel": 55.0,
    "Sports": 70.0,
    "Grocery": 9.0,
}
COUNTRIES = ["United Kingdom", "Germany", "France", "Netherlands", "Spain", "Ireland"]


def make_products(seed: int = 7, n: int = 40) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cats = list(CATEGORIES)
    rows = []
    for i in range(1, n + 1):
        cat = cats[(i - 1) % len(cats)]
        price = round(CATEGORIES[cat] * float(rng.lognormal(0, 0.5)), 2)
        rows.append({
            "product_id": f"P{i:03d}",
            "product_name": f"{cat} item {i:03d}",
            "category": cat,
            "unit_price": price,
            "unit_cost": round(price * float(rng.uniform(0.45, 0.7)), 2),
        })
    return pd.DataFrame(rows)


def make_customers(seed: int = 7, n: int = 400, start: str = "2024-01-01") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start_ts = pd.Timestamp(start)
    signup_offsets = (rng.random(n) ** 1.5 * 700).astype(int)
    return pd.DataFrame({
        "customer_id": [f"C{i:05d}" for i in range(1, n + 1)],
        "region": rng.choice(REGIONS, n),
        "segment": rng.choice(["Consumer", "Small Business", "Corporate"], n, p=[0.7, 0.2, 0.1]),
        "email": [f"customer{i:05d}@example.com" for i in range(1, n + 1)],  # reserved example domain
        "signup_date": [start_ts + pd.Timedelta(days=int(d)) for d in signup_offsets],
    })


def make_orders(seed: int = 7, n_orders: int = 6000, start: str = "2024-01-01",
                end: str = "2025-12-31") -> pd.DataFrame:
    """Order-line level sales with seasonality, growth and heavy-tailed customer activity."""
    rng = np.random.default_rng(seed)
    products = make_products(seed)
    customers = make_customers(seed)
    days = pd.date_range(start, end, freq="D")
    season = np.array([0.8, 0.8, 0.9, 0.95, 1.0, 1.0, 1.0, 1.05, 0.95, 1.0, 1.35, 1.6])
    trend = np.linspace(1.0, 1.18, len(days))
    w = season[days.month - 1] * trend
    order_days = rng.choice(days, n_orders, p=w / w.sum())
    order_days.sort()

    cust_weight = rng.pareto(1.6, len(customers)) + 0.1
    prod_weight = 1.0 / (np.arange(1, len(products) + 1) ** 0.9)
    rng.shuffle(prod_weight)

    rows = []
    for i, day in enumerate(order_days, start=1):
        day = pd.Timestamp(day)
        eligible = customers["signup_date"] <= day
        cw = np.where(eligible, cust_weight, 0)
        if cw.sum() == 0:
            cw = cust_weight
        cust = customers.iloc[rng.choice(len(customers), p=cw / cw.sum())]
        for line in range(1, int(rng.choice([1, 2, 3], p=[0.6, 0.3, 0.1])) + 1):
            prod = products.iloc[rng.choice(len(products), p=prod_weight / prod_weight.sum())]
            qty = int(rng.choice([1, 2, 3, 4], p=[0.6, 0.25, 0.1, 0.05]))
            discount = float(rng.choice([0, 0.05, 0.1, 0.2], p=[0.7, 0.15, 0.1, 0.05]))
            revenue = round(qty * prod.unit_price * (1 - discount), 2)
            rows.append({
                "order_id": f"O{i:06d}",
                "order_line": line,
                "order_date": day.normalize(),
                "customer_id": cust.customer_id,
                "region": cust.region,
                "product_id": prod.product_id,
                "category": prod.category,
                "quantity": qty,
                "unit_price": prod.unit_price,
                "discount_pct": discount,
                "revenue": revenue,
                "cost": round(qty * prod.unit_cost, 2),
                "updated_at": day.normalize() + pd.Timedelta(hours=int(rng.integers(8, 22))),
            })
    return pd.DataFrame(rows)


def make_kpi_series(seed: int = 11, start: str = "2025-01-01", days: int = 365,
                    anomalies: dict[str, float] | None = None) -> pd.DataFrame:
    """Daily KPI series (revenue, orders, conversion rate) with weekly seasonality.

    ``anomalies`` maps ISO dates to a multiplicative shock applied to revenue and
    orders, so tests know exactly where the anomalies are.
    """
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=days, freq="D")
    weekly = np.array([0.9, 0.95, 1.0, 1.0, 1.05, 1.25, 1.2])[idx.day_of_week]
    trend = np.linspace(1.0, 1.1, days)
    revenue = 20000 * weekly * trend * rng.normal(1, 0.04, days)
    orders = revenue / rng.normal(105, 3, days)
    conversion = np.clip(rng.normal(0.031, 0.0015, days), 0, 1)
    df = pd.DataFrame({"date": idx, "revenue": revenue.round(2), "orders": orders.round(0),
                       "conversion_rate": conversion.round(5)})
    default = {"2025-03-14": 0.45, "2025-07-04": 1.8, "2025-10-20": 0.5}
    for day, factor in (default if anomalies is None else anomalies).items():
        mask = df["date"] == pd.Timestamp(day)
        df.loc[mask, ["revenue", "orders"]] = (df.loc[mask, ["revenue", "orders"]] * factor).round(2)
    return df


def make_online_retail(seed: int = 21, n_invoices: int = 1500, start: str = "2024-01-01",
                       end: str = "2025-12-31") -> pd.DataFrame:
    """Transactions in the shape of the public 'E-Commerce Data' (UCI Online Retail) set.

    Columns: InvoiceNo, StockCode, Description, Quantity, InvoiceDate, UnitPrice,
    CustomerID, Country. Schema assumed - verify after downloading the Kaggle data.
    Includes cancellations (InvoiceNo starting with 'C', negative Quantity) and
    rows without CustomerID, as the public data does.
    """
    rng = np.random.default_rng(seed)
    n_customers = 300
    cust_ids = np.arange(12001, 12001 + n_customers)
    first_day = pd.Timestamp(start)
    span = (pd.Timestamp(end) - first_day).days
    acquisition = (rng.random(n_customers) ** 1.3 * span * 0.85).astype(int)
    activity = rng.gamma(1.2, 1.0, n_customers)
    country = rng.choice(COUNTRIES, n_customers, p=[0.6, 0.1, 0.1, 0.08, 0.07, 0.05])
    stock = [f"{20000 + i}" for i in range(60)]
    price = np.round(rng.lognormal(1.2, 0.7, 60), 2)
    rows = []
    for inv in range(1, n_invoices + 1):
        c = int(rng.choice(n_customers, p=activity / activity.sum()))
        offset = acquisition[c] + int(rng.exponential(120))
        if offset > span:
            offset = acquisition[c] + int(rng.integers(0, max(1, span - acquisition[c])))
        ts = first_day + pd.Timedelta(days=int(offset), hours=int(rng.integers(8, 19)),
                                      minutes=int(rng.integers(0, 60)))
        cancelled = rng.random() < 0.03
        no_customer = rng.random() < 0.05
        invoice_no = f"{'C' if cancelled else ''}{500000 + inv}"
        for _ in range(int(rng.integers(1, 5))):
            s = int(rng.integers(0, 60))
            qty = int(rng.choice([1, 2, 3, 6, 12], p=[0.4, 0.25, 0.15, 0.12, 0.08]))
            rows.append({
                "InvoiceNo": invoice_no,
                "StockCode": stock[s],
                "Description": f"PRODUCT {stock[s]}",
                "Quantity": -qty if cancelled else qty,
                "InvoiceDate": ts,
                "UnitPrice": float(price[s]),
                "CustomerID": np.nan if no_customer else float(cust_ids[c]),
                "Country": country[c],
            })
    return pd.DataFrame(rows).sort_values(["InvoiceDate", "InvoiceNo"]).reset_index(drop=True)


def build_sales_sqlite(path: str | Path, seed: int = 7) -> Path:
    """Write orders, customers and products to a SQLite file for the reporting demo."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    with sqlite3.connect(path) as con:
        orders = make_orders(seed)
        orders.assign(order_date=orders["order_date"].dt.strftime("%Y-%m-%d"),
                      updated_at=orders["updated_at"].dt.strftime("%Y-%m-%d %H:%M:%S")
                      ).to_sql("orders", con, index=False)
        make_customers(seed).assign(signup_date=lambda d: d["signup_date"].dt.strftime("%Y-%m-%d")
                                    ).to_sql("customers", con, index=False)
        make_products(seed).to_sql("products", con, index=False)
        con.execute("CREATE INDEX ix_orders_date ON orders(order_date)")
    return path


def write_samples(out_dir: str | Path, max_rows: int = 500) -> list[Path]:
    """Write small CSV samples (<= max_rows) for browsing on GitHub."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    frames = {
        "orders_sample.csv": make_orders(),
        "customers_sample.csv": make_customers(),
        "products_sample.csv": make_products(),
        "kpi_daily_sample.csv": make_kpi_series(),
        "online_retail_sample.csv": make_online_retail(),
    }
    written = []
    for name, df in frames.items():
        p = out / name
        df.head(max_rows).to_csv(p, index=False)
        written.append(p)
    return written


if __name__ == "__main__":
    for p in write_samples(Path(__file__).resolve().parents[2] / "data" / "sample"):
        print("wrote", p)
