# Customer analytics summary (synthetic data)

Rows in: 3826, cancelled removed: 117, missing CustomerID removed: 185, clean: 3524

Customers: 245, orders: 1382

## RFM segments

        segment  customers  avg_recency_days  avg_frequency  revenue  pct_customers  pct_revenue
      Champions         48             63.42          10.27 13678.10          19.59        35.97
          Loyal         49            168.94           6.63  8766.16          20.00        23.06
New / Promising         31             74.45           2.39  1874.75          12.65         4.93
Needs Attention         19            220.53           2.37  1269.95           7.76         3.34
        At Risk         50            422.54           7.22 10145.16          20.41        26.68
    Hibernating         48            467.15           1.75  2288.65          19.59         6.02

## Simple CLV

AOV 27.74 x 3.94 orders/yr x margin 35% x lifespan 2.05 yrs (annual churn 48.7%) = **78.62**

BG/NBD: BG/NBD skipped: optional package 'lifetimes' is not installed (pip install lifetimes). The simple CLV model was used instead.
