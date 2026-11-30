# reporting_automation

Scheduled KPI report builder: work out the reporting period from the run date, pull orders from SQL, compute a
KPI pack against the previous period, render an Excel workbook (openpyxl, with a native line chart) and an
inline-styled HTML email body, and deliver it through an email interface that is **dry-run by default**. A Power
BI dataset-refresh trigger is included as a documented **stub that makes no network calls**.

## Architecture

```mermaid
flowchart TD
    S["Scheduler<br/>cron / Task Scheduler / Fabric schedule"] --> P["periods.report_periods<br/>daily, weekly, monthly"]
    P --> B["powerbi.PowerBIRefreshClient<br/>stub: builds POST /refreshes request"]
    P --> Q["kpis.SqlSource<br/>parameterised, sargable SQL"]
    DB[("SQLite demo DB<br/>REPORT_DB_PATH")] --> Q
    Q --> K["kpis.build_kpi_pack<br/>headline, by region, top products, daily"]
    K --> X["render.render_excel<br/>.xlsx with chart"]
    K --> H["render.render_email_html<br/>inline CSS"]
    X --> M["email_sender.build_message"]
    H --> M
    ENV["env vars<br/>REPORT_EMAIL_MODE, SMTP_*"] --> F["sender_from_env"]
    F -->|dry_run default| DR["DryRunEmailSender<br/>writes .eml to outbox"]
    F -->|smtp| SM["SmtpEmailSender<br/>not exercised here"]
    M --> DR
    M --> SM
```

## KPIs in the pack

| KPI | Formula |
|---|---|
| Revenue | SUM(revenue) for order lines in the period |
| Orders | COUNT(DISTINCT order_id) |
| Average order value | Revenue / Orders |
| Units | SUM(quantity) |
| Gross margin % | (Revenue - SUM(cost)) / Revenue; change shown in percentage points |
| Active customers | COUNT(DISTINCT customer_id) with an order in the period |
| New customers | customers whose first-ever order falls in the period |

Change % = (current - previous) / previous, where previous is the period immediately before.

## Secrets and safety

- No credentials in code or config. SMTP settings come from `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
  `SMTP_PASSWORD`, `SMTP_FROM`; set them in the scheduler from a secret store (for example Azure Key Vault).
- `REPORT_EMAIL_MODE` defaults to `dry_run`; only `smtp` sends. `SmtpEmailSender.__repr__` never prints the password.
- Power BI: `PBI_TENANT_ID`, `PBI_CLIENT_ID`, `PBI_CLIENT_SECRET`, `PBI_WORKSPACE_ID`, `PBI_DATASET_ID`. The stub
  returns the request it would send; `trigger_refresh(dry_run=False)` raises `NotImplementedError`. The module
  docstring documents the service-principal token flow and the refresh-polling step.

## Use cases

- Monday-morning weekly sales pack for leadership, with the workbook attached.
- Month-end KPI snapshot that queues a semantic model refresh before the email links to the dashboard.
- Daily trading email for store operations, with a warning line when the period has no data (upstream load issue).

## Run

```bash
python -m reporting_automation --frequency monthly --run-date 2026-01-01 --refresh-powerbi
python -m reporting_automation --frequency weekly --run-date 2025-12-29 --recipients ops@example.com
```

Scheduling examples (paths are placeholders):

```text
# Linux cron, 07:00 every Monday
0 7 * * 1  cd /opt/python-automation-frameworks && .venv/bin/python -m reporting_automation --frequency weekly

# Windows Task Scheduler action
Program:   C:\path\to\python-automation-frameworks\.venv\Scripts\python.exe
Arguments: -m reporting_automation --frequency weekly
Start in:  C:\path\to\python-automation-frameworks
```

Demo output (synthetic data): `sample_output/reporting/` holds the December 2025 workbook, the HTML body and
the dry-run `.eml`.

## Tests

`tests/test_reporting.py` (13 tests): period arithmetic including leap-year February, KPI values reconciled
against direct SQL, empty-period note, workbook sheets and chart, inline-only HTML, dry-run `.eml` with
attachment, SMTP env validation and password masking, Power BI stub never calling out, end-to-end run.
