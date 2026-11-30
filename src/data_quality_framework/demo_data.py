"""Synthetic datasets with known, planted defects for demos and tests."""
from __future__ import annotations

import numpy as np
import pandas as pd

from automation_common.synthetic import make_customers, make_orders, make_products

# Each planted defect: (description, rule it should trip)
PLANTED = {
    "null customer_id": "orders_customer_not_null",
    "duplicate order line": "orders_pk_unique",
    "negative quantity": "orders_quantity_range",
    "malformed order_id": "orders_id_format",
    "unknown product_id": "orders_product_fk",
    "bad email": "customers_email_format",
}


def demo_datasets(seed: int = 7) -> dict[str, pd.DataFrame]:
    orders = make_orders(seed).query("order_date >= '2025-12-01'").reset_index(drop=True)
    customers = make_customers(seed)
    products = make_products(seed)

    orders = orders.astype({"customer_id": object, "order_id": object, "product_id": object})
    orders.loc[3, "customer_id"] = np.nan
    orders = pd.concat([orders, orders.iloc[[10]]], ignore_index=True)  # duplicate key
    orders.loc[20, "quantity"] = -2
    orders.loc[30, "order_id"] = "ORDER-30"
    orders.loc[40, "product_id"] = "P999"
    customers.loc[5, "email"] = "not-an-email"
    return {"orders": orders, "customers": customers, "products": products}
