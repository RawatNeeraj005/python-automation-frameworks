# Screenshots

The three charts produced by `customer_analytics` are real files already in `sample_output/customer_analytics/`
and can be embedded directly. Capture the rest after running `python scripts/run_demos.py`:

1. `01-pytest.png` - terminal showing `python -m pytest` ending in "58 passed".
2. `02-dq-report.png` - `sample_output/data_quality/dq_report.html` open in a browser (status badges visible).
3. `03-dq-quarantine.png` - `sample_output/data_quality/quarantine_orders.csv` showing the `_dq_failed_rules` column.
4. `04-kpi-workbook-summary.png` - `sample_output/reporting/kpi_report_2025-12.xlsx`, Summary sheet.
5. `05-kpi-workbook-trend.png` - same workbook, Daily trend sheet with the line chart.
6. `06-kpi-email.png` - `sample_output/reporting/kpi_email_2025-12.html` in a browser (or the .eml in a mail client).
7. `07-kpi-monitor-console.png` - terminal output of `python -m kpi_monitoring --demo --backfill --teams`.
8. `08-rfm-segments.png` - copy of `sample_output/customer_analytics/rfm_segments.png`.
9. `09-cohort-retention.png` - copy of `sample_output/customer_analytics/cohort_retention.png`.
10. `10-clv-distribution.png` - copy of `sample_output/customer_analytics/clv_distribution.png`.

Wireframe of the KPI email body:

```
+----------------------------------------------------+
| Sales KPI report - 2025-12                         |
| 2025-12-01 to 2025-12-31 vs 2025-11-01 to 11-30    |
|----------------------------------------------------|
| KPI                 | Current | Previous | Change  |
| Revenue             |   ...   |   ...    | +x.x%   |
| Orders / AOV / ...  |   ...   |   ...    | +x.x%   |
|----------------------------------------------------|
| Revenue by region   | Revenue | Share              |
|----------------------------------------------------|
| Excel workbook attached. Synthetic data.           |
+----------------------------------------------------+
```
