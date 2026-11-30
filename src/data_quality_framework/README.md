# data_quality_framework

Config-driven data quality checks: rules live in YAML, the engine evaluates them, writes a results table plus
Markdown/HTML reports, and splits every dataset into clean rows and quarantined rows (with the failed rules listed
per row). The pandas backend is implemented and tested; a PySpark backend for Microsoft Fabric notebooks is
documented in `spark_backend.py` but **not executed** (pyspark is not installed in this repo's environment).

## Architecture

```mermaid
flowchart LR
    Y["YAML config<br/>datasets + rules + severity"] --> L["load_config<br/>validates rule types"]
    D[("CSV / Parquet<br/>or DataFrames")] --> E
    L --> E["ValidationEngine.run"]
    H[("dq_history.json<br/>previous row counts")] <--> E
    E --> R["Rule registry<br/>not_null, unique, range, regex,<br/>allowed_values, referential_integrity,<br/>freshness, row_count_drift, plugins"]
    R --> E
    E --> T["results table<br/>dq_results.csv"]
    E --> C["clean rows"]
    E --> Q["quarantine rows<br/>+ _dq_failed_rules"]
    T --> M["dq_report.md / .html"]
    T --> X["exit code 0/1<br/>for the scheduler"]
```

## Rules

| type | level | parameters |
|---|---|---|
| `not_null` | row | `column` |
| `unique` | row (all copies of a duplicated key fail) | `column` or `columns` |
| `range` | row | `column`, `min`, `max`, `inclusive`, `allow_null` |
| `regex` | row (full match) | `column`, `pattern`, `allow_null` |
| `allowed_values` | row | `column`, `values` |
| `referential_integrity` | row (nulls ignored by default) | `column`, `reference_dataset`, `reference_column` |
| `freshness` | dataset | `column`, `max_age_hours` |
| `row_count_drift` | dataset | `max_pct_change`, optional fixed `baseline` (else previous run) |

`severity: error` fails the run and quarantines rows; `severity: warning` only reports. A rule that crashes
(for example a misspelled column) is reported with status `ERROR` instead of stopping the whole run.

Add a rule without touching the engine:

```python
from data_quality_framework import register
from data_quality_framework.rules import RuleOutcome

@register("even_only")
def even_only(df, params, ctx):
    mask = df[params["column"]] % 2 != 0
    return RuleOutcome(len(df), int(mask.sum()), mask)
```

## Use cases

- Gate a nightly load: run after staging, stop downstream steps when the exit code is 1.
- Keep the business running on partial data: load clean rows, park quarantined rows for the data owner.
- Build a quality trend: append `dq_results.csv` to a table and chart pass rate per rule in Power BI.
- Catch silent upstream failures: freshness and row-count drift flag a feed that stopped or halved.

## Run

```bash
python -m data_quality_framework --demo --now 2026-01-01T06:00 --out output/dq     # planted defects
python -m data_quality_framework --config examples/data_quality/sales_rules.yaml   # sample CSVs
```

Demo result (synthetic data, from `scripts/run_demos.py`): 15 rules, 9 pass, 6 fail; all six planted defects
detected; 6 order rows and 1 customer row quarantined. See `sample_output/data_quality/`.

## PySpark / Fabric (documented, not executed)

`spark_backend.run_spark(spark, cfg, tables)` maps the same YAML to Spark column expressions, uses a left-anti
style join for referential integrity and returns `(results_df, clean, quarantine)` Spark DataFrames ready to be
written to Delta tables (`dq_results`, `dq_quarantine_<table>`). In Fabric, store the YAML in the Lakehouse
`Files/` area and row-count history in a Delta table. Validate on a DEV workspace before use.

## Tests

`tests/test_data_quality.py` (12 tests): each rule type, warning vs error behaviour, broken-rule handling,
plugin registration, drift history, all planted defects detected, clean + quarantine = input, report rendering,
CLI exit code and output files.
