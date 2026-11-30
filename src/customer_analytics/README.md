# customer_analytics

Customer analytics on transaction data in the shape of the public "E-Commerce Data" (UCI Online Retail) set:
cleaning, RFM segmentation, monthly cohort retention, customer lifetime value, and matplotlib charts. CLV uses a
transparent cohort-average model; a BG/NBD + Gamma-Gamma model runs only when the optional `lifetimes` package
is installed, otherwise it is skipped with a note (it was **not installed** for the runs in this repo).

## Architecture

```mermaid
flowchart LR
    R[("transactions<br/>InvoiceNo, StockCode, Quantity,<br/>InvoiceDate, UnitPrice, CustomerID")] --> P["prep.clean_transactions<br/>drop cancellations, missing customer,<br/>non-positive price"]
    P --> O["prep.to_orders<br/>one row per invoice"]
    O --> RFM["rfm.compute_rfm<br/>quintile scores + segments"]
    O --> COH["cohorts.retention_matrix<br/>NaN for unobservable cells"]
    O --> CLV["clv.simple_clv / historical_clv"]
    O --> BG["clv.bgnbd_clv<br/>optional: lifetimes"]
    RFM --> CH["charts: segment bar,<br/>cohort heatmap, CLV histogram"]
    COH --> CH
    CLV --> CH
    RFM --> OUT["CSV + JSON + summary.md"]
    COH --> OUT
    CLV --> OUT
```

## Definitions

| Output | Definition |
|---|---|
| Recency | days from last order to the day after the newest order in the data |
| Frequency / Monetary | distinct invoices / total revenue per customer |
| R, F, M scores | quintiles 1-5 of rank (recency reversed so recent = 5) |
| Segments | Champions (R>=4, F>=4), Loyal (R>=3, F>=3), New / Promising (R>=4, F<=2), At Risk (R<=2, F>=3), Hibernating (R<=2, F<=2), else Needs Attention |
| Retention % (month N) | customers of the cohort with an order N months after their first-order month / cohort size |
| Simple CLV | AOV x orders per customer per year x gross margin x expected lifespan; lifespan = 1 / annual churn (capped at 10 years) |
| Historical CLV | revenue to date x gross margin |

Gross margin defaults to 35% (`--gross-margin`); it is an assumption, the dataset has no cost column.

## Demo result (synthetic data, `scripts/run_demos.py`)

3,826 raw lines; 117 cancelled and 189 without CustomerID removed; 245 customers. Champions (48 customers) hold
36.0% of revenue and At Risk (50 customers) 26.7%. Simple CLV = 78.62 (AOV 27.74, 3.94 orders/year, annual
churn 48.7%, lifespan 2.05 years, 35% margin). These numbers describe the generator, not a real business.

## Use cases

- Target win-back offers at At Risk customers who used to buy often.
- Track whether newer acquisition cohorts retain better than older ones after a product or service change.
- Set an acquisition cost ceiling from CLV (for example, keep CAC below a third of CLV).

## Run

```bash
python -m customer_analytics --demo --out output/customer_analytics
python -m customer_analytics --input data.csv --out output/customer_analytics   # Kaggle file after download
pip install lifetimes   # optional, enables BG/NBD
```

Charts are written as PNG: `rfm_segments.png`, `cohort_retention.png`, `clv_distribution.png`
(see `sample_output/customer_analytics/`).

## Tests

`tests/test_customer_analytics.py` (14 tests): cleaning counts reconcile, score ranges, segment rules,
retention matrix on a hand-checked 3-customer example (including NaN for unobservable months), CLV formula,
historical CLV totals, optional BG/NBD skip, pipeline writes all files and valid PNGs.
