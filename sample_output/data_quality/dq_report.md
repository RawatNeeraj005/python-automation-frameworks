# Data quality report

Run: 2026-01-01T06:00:00

**15 rules:** 9 pass, 0 warn, 6 fail, 0 error

| Dataset | Rule | Type | Severity | Checked | Failed | Pass % | Status | Details |
|---|---|---|---|---|---|---|---|---|
| orders | orders_customer_not_null | not_null | error | 632 | 1 | 99.84 | FAIL |  |
| orders | orders_pk_unique | unique | error | 632 | 2 | 99.68 | FAIL | key: order_id, order_line |
| orders | orders_quantity_range | range | error | 632 | 1 | 99.84 | FAIL | min=1, max=100 |
| orders | orders_revenue_non_negative | range | error | 632 | 0 | 100.00 | PASS | min=0, max=None |
| orders | orders_id_format | regex | error | 632 | 1 | 99.84 | FAIL | pattern=O\d{6} |
| orders | orders_region_allowed | allowed_values | error | 632 | 0 | 100.00 | PASS | 4 allowed values |
| orders | orders_product_fk | referential_integrity | error | 632 | 1 | 99.84 | FAIL | -> products.product_id |
| orders | orders_customer_fk | referential_integrity | error | 632 | 0 | 100.00 | PASS | -> customers.customer_id |
| orders | orders_freshness | freshness | error | 1 | 0 | 100.00 | PASS | latest=2025-12-31 21:00, age=9.0h, limit=36h |
| orders | orders_row_count_drift | row_count_drift | warning | 1 | 0 | 100.00 | PASS | rows=632, no baseline yet (first run) |
| customers | customers_pk_unique | unique | error | 400 | 0 | 100.00 | PASS | key: customer_id |
| customers | customers_email_format | regex | error | 400 | 1 | 99.75 | FAIL | pattern=[^@\s]+@[^@\s]+\.[a-z]{2,} |
| customers | customers_segment_allowed | allowed_values | warning | 400 | 0 | 100.00 | PASS | 3 allowed values |
| products | products_pk_unique | unique | error | 40 | 0 | 100.00 | PASS | key: product_id |
| products | products_price_range | range | error | 40 | 0 | 100.00 | PASS | min=0, max=None |
