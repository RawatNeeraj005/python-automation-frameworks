"""Customer lifetime value: a transparent simple model, plus optional BG/NBD.

Simple (cohort-average) CLV:
    CLV = average order value x purchases per customer per year x gross margin x expected lifespan (years)
    expected lifespan = 1 / annual churn rate, churn = share of customers active in the
    first year window who did not buy in the second.

BG/NBD + Gamma-Gamma runs only when the optional ``lifetimes`` package is
installed; otherwise ``bgnbd_clv`` returns (None, note) and the pipeline continues.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class SimpleClv:
    avg_order_value: float
    purchases_per_year: float
    gross_margin: float
    annual_churn: float
    expected_lifespan_years: float
    clv: float


def simple_clv(orders: pd.DataFrame, gross_margin: float = 0.35, max_lifespan_years: float = 10.0) -> SimpleClv:
    end = orders["order_date"].max()
    start = end - pd.DateOffset(years=2)
    mid = end - pd.DateOffset(years=1)
    window = orders[orders["order_date"] > start]
    year1 = set(window.loc[window["order_date"] <= mid, "CustomerID"])
    year2 = set(window.loc[window["order_date"] > mid, "CustomerID"])
    churn = 1 - len(year1 & year2) / len(year1) if year1 else 1.0
    lifespan = min(1 / churn, max_lifespan_years) if churn > 0 else max_lifespan_years
    last_year = window[window["order_date"] > mid]
    aov = float(last_year["order_value"].mean())
    freq = float(last_year.groupby("CustomerID")["InvoiceNo"].nunique().mean())
    return SimpleClv(round(aov, 2), round(freq, 2), gross_margin, round(churn, 4), round(lifespan, 2),
                     round(aov * freq * gross_margin * lifespan, 2))


def historical_clv(orders: pd.DataFrame, gross_margin: float = 0.35) -> pd.DataFrame:
    """Realised gross-margin value per customer to date (no prediction)."""
    out = orders.groupby("CustomerID").agg(orders=("InvoiceNo", "nunique"), revenue=("order_value", "sum"),
                                           first_order=("order_date", "min"), last_order=("order_date", "max"))
    out["historical_clv"] = (out["revenue"] * gross_margin).round(2)
    return out.reset_index()


def bgnbd_clv(orders: pd.DataFrame, months: int = 12, gross_margin: float = 0.35):
    """Return (DataFrame of predicted CLV per customer, note). Skips if lifetimes is missing."""
    try:
        from lifetimes import BetaGeoFitter, GammaGammaFitter
        from lifetimes.utils import summary_data_from_transaction_data
    except ImportError:
        return None, ("BG/NBD skipped: optional package 'lifetimes' is not installed "
                      "(pip install lifetimes). The simple CLV model was used instead.")
    summary = summary_data_from_transaction_data(orders, "CustomerID", "order_date",
                                                 monetary_value_col="order_value", freq="D")
    bgf = BetaGeoFitter(penalizer_coef=0.01).fit(summary["frequency"], summary["recency"], summary["T"])
    repeat = summary[summary["frequency"] > 0]
    ggf = GammaGammaFitter(penalizer_coef=0.01).fit(repeat["frequency"], repeat["monetary_value"])
    summary["predicted_clv"] = ggf.customer_lifetime_value(
        bgf, summary["frequency"], summary["recency"], summary["T"], summary["monetary_value"],
        time=months, freq="D", discount_rate=0.01) * gross_margin
    return summary.reset_index(), f"BG/NBD + Gamma-Gamma fitted on {len(summary)} customers."
