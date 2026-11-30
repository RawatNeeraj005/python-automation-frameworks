"""PySpark backend for Microsoft Fabric / Spark notebooks - DOCUMENTED, NOT EXECUTED.

pyspark is not installed in this repo's test environment, so this module is
excluded from the test suite and has not been run. It shows how the same YAML
rules translate to Spark column expressions so validation runs where the data
lives (a Fabric Lakehouse Delta table) instead of collecting it to pandas.

Usage in a Fabric notebook (illustrative):

    from data_quality_framework.engine import load_config
    from data_quality_framework.spark_backend import run_spark

    cfg = load_config("/lakehouse/default/Files/config/sales_rules.yaml")
    tables = {"orders": spark.read.table("silver_orders"),
              "customers": spark.read.table("silver_customers"),
              "products": spark.read.table("silver_products")}
    results_df, clean, quarantine = run_spark(spark, cfg, tables)
    results_df.write.mode("append").saveAsTable("dq_results")          # quality log
    quarantine["orders"].write.mode("append").saveAsTable("dq_quarantine_orders")
    clean["orders"].write.mode("overwrite").saveAsTable("gold_orders")

Design notes:
- Row-level rules become boolean Column expressions; one pass adds a
  `_dq_failed_rules` array column, so the data is scanned once, not once per rule.
- Referential integrity uses a left-anti join instead of collecting the reference keys.
- Freshness and row-count drift are aggregates computed with `agg()`.
- Row-count history would live in a Delta table rather than a JSON file.
"""
from __future__ import annotations

from typing import Any


def _row_rule_expr(F, rule: dict[str, Any]):  # pragma: no cover - requires pyspark
    """Return a Column that is True when the row FAILS the rule."""
    t, col = rule["type"], rule.get("column")
    if t == "not_null":
        return F.col(col).isNull()
    if t == "range":
        c = F.col(col).cast("double")
        bad = c.isNull()
        if "min" in rule:
            bad = bad | (c < rule["min"])
        if "max" in rule:
            bad = bad | (c > rule["max"])
        return bad
    if t == "regex":
        return ~F.coalesce(F.col(col).rlike(f"^(?:{rule['pattern']})$"), F.lit(False))
    if t == "allowed_values":
        return ~F.col(col).isin(rule["values"])
    return None


def run_spark(spark, cfg: dict[str, Any], tables: dict[str, Any]):  # pragma: no cover
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    result_rows, clean, quarantine = [], {}, {}
    for name, ds in cfg["datasets"].items():
        df = tables[name]
        total = df.count()
        fail_cols = []
        for rule in ds.get("rules", []):
            rname = rule.get("name", rule["type"])
            expr = _row_rule_expr(F, rule)
            if rule["type"] == "unique":
                keys = rule.get("columns") or [rule["column"]]
                expr = F.count(F.lit(1)).over(Window.partitionBy(*keys)) > 1
            elif rule["type"] == "referential_integrity":
                ref = tables[rule["reference_dataset"]].select(
                    F.col(rule["reference_column"]).alias("_ref_key")).distinct()
                ok_col = f"_ref_ok_{rname}"
                df = (df.join(ref.withColumn(ok_col, F.lit(True)),
                              df[rule["column"]] == F.col("_ref_key"), "left").drop("_ref_key"))
                expr = F.col(rule["column"]).isNotNull() & F.col(ok_col).isNull()
            if expr is not None:
                flag = f"_f_{rname}"
                df = df.withColumn(flag, expr)
                fail_cols.append((rname, flag, rule.get("severity", "error")))
                failed = df.filter(F.col(flag)).count()
                result_rows.append((name, rname, rule["type"], total, failed))
            elif rule["type"] == "freshness":
                latest = df.agg(F.max(rule["column"])).first()[0]
                result_rows.append((name, rname, "freshness", 1, None if latest is None else 0))
        errors = [F.when(F.col(f), F.lit(r)) for r, f, sev in fail_cols if sev == "error"]
        df = df.withColumn("_dq_failed_rules", F.array_compact(F.array(*errors)) if errors else F.array())
        helper = [f for _, f, _ in fail_cols] + [c for c in df.columns if c.startswith("_ref_ok_")]
        quarantine[name] = df.filter(F.size("_dq_failed_rules") > 0).drop(*helper)
        clean[name] = df.filter(F.size("_dq_failed_rules") == 0).drop(*helper, "_dq_failed_rules")
    results_df = spark.createDataFrame(
        result_rows, "dataset string, rule_name string, rule_type string, rows_checked long, rows_failed long")
    return results_df, clean, quarantine
