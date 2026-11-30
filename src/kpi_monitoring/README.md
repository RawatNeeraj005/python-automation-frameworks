# kpi_monitoring

KPI anomaly detection with persisted state and pluggable notifiers. Each KPI in a YAML config gets a detector
(rolling z-score, IQR fences, seasonal same-weekday baseline, or static business thresholds). Runs are
incremental: only dates newer than the last evaluated date can alert, and a date never alerts twice. Alerts go to
the console and, optionally, a Microsoft Teams incoming webhook (**dry-run stub by default**, URL read from the
`TEAMS_WEBHOOK_URL` environment variable; not exercised against a real channel).

## Architecture

```mermaid
flowchart LR
    D[("daily KPI table<br/>date + KPI columns")] --> M["KpiMonitor.run"]
    C["monitor.yaml<br/>KPI -> detector + severity"] --> M
    S[("state.json<br/>last_evaluated_date,<br/>alerted dates")] <--> M
    M --> DET["detectors<br/>RollingZScore | IQRDetector |<br/>SeasonalBaseline | StaticThreshold"]
    DET --> M
    M --> F{"new date and<br/>not alerted yet?"}
    F -->|yes| N["Notifiers"]
    N --> CO["ConsoleNotifier"]
    N --> T["TeamsWebhookNotifier<br/>Adaptive Card, dry_run default"]
    F --> S
```

## Detectors

| Method | Expected value | Band | Best for |
|---|---|---|---|
| `rolling_zscore` | mean of previous `window` days | mean +/- `threshold` x std | KPIs without weekly pattern |
| `iqr` | median of previous `window` days | [Q1 - k x IQR, Q3 + k x IQR] | skewed KPIs, robust to outliers |
| `seasonal_baseline` | median of the same weekday over previous `weeks` | median +/- `threshold` x max(1.4826 x MAD, 4% of median) | KPIs with weekly seasonality |
| `static_threshold` | none | [`min_value`, `max_value`] | business guard-rails (conversion rate) |

All statistical baselines use only past observations (window shifted by one day), so a spike never inflates the
baseline it is judged against.

## What the demo and tests show (synthetic data)

- The synthetic 2025 series has three injected shocks (14 Mar -55%, 4 Jul +80%, 20 Oct -50%). The
  seasonal baseline (revenue), rolling z-score (orders) and IQR detectors all flag all three.
- A 25% drop on a Saturday is caught by the seasonal baseline and missed by a 3-sigma rolling z-score, because
  the weekly pattern widens the z-score band (tested on three different Saturdays).
- Trade-off measured on the demo backfill: the seasonal baseline also raised 1 alert on a non-injected day and the
  z-score 1 on a busy Saturday. Thresholds are a precision/recall choice to tune per KPI.

## Use cases

- Morning check on yesterday's revenue, orders and conversion before leadership sees the dashboard.
- Pipeline health: alert when a loaded table's daily row count collapses (often a broken upstream feed).
- Promotion monitoring: confirm a campaign day spiked, and catch the day after when it reverses.

## Run

```bash
python -m kpi_monitoring --demo --backfill --teams          # whole year, Teams in dry-run
python -m kpi_monitoring --data my_kpis.csv                 # daily incremental run
# live Teams post (only when you have a webhook you own):
#   set TEAMS_WEBHOOK_URL in the environment, then add --teams --send
```

Outputs: `alerts.csv`, `state.json`, `teams_payload_dry_run.json` (see `sample_output/kpi_monitoring/`).

## Tests

`tests/test_kpi_monitoring.py` (15 tests): injected anomalies found by each detector, seasonal vs z-score on
weekend drops, past-only baselines, warm-up period, static thresholds, alert-once state, incremental run,
first-run lookback, Teams payload shape with an injected transport, missing-URL error.
