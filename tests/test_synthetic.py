import pandas as pd

from automation_common.synthetic import make_kpi_series, make_online_retail, make_orders, write_samples


def test_generators_are_deterministic():
    pd.testing.assert_frame_equal(make_orders(), make_orders())
    pd.testing.assert_frame_equal(make_online_retail(), make_online_retail())


def test_online_retail_schema():
    cols = ["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country"]
    assert list(make_online_retail().columns) == cols


def test_kpi_series_injects_requested_anomaly():
    base = make_kpi_series(anomalies={})
    shocked = make_kpi_series(anomalies={"2025-06-01": 2.0})
    d = pd.Timestamp("2025-06-01")
    assert shocked.loc[shocked.date == d, "revenue"].item() == round(base.loc[base.date == d, "revenue"].item() * 2, 2)


def test_samples_are_small(tmp_path):
    for p in write_samples(tmp_path):
        assert len(pd.read_csv(p)) <= 500
