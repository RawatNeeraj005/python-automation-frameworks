"""Render a KpiPack to an Excel workbook (openpyxl) and an HTML email body."""
from __future__ import annotations

import html
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .kpis import KpiPack

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)
FORMATS = {
    "Revenue": "#,##0.00", "Average order value": "#,##0.00", "Gross margin %": "0.0",
    "Orders": "#,##0", "Units": "#,##0", "Active customers": "#,##0", "New customers": "#,##0",
}


def _fmt_value(kpi: str, v: float) -> str:
    if kpi in ("Revenue", "Average order value"):
        return f"{v:,.2f}"
    if kpi == "Gross margin %":
        return f"{v:.1f}%"
    return f"{v:,.0f}"


def _fmt_change(kpi: str, ch) -> str:
    if ch is None or ch != ch:
        return "n/a"
    return f"{ch:+.1f} pts" if kpi == "Gross margin %" else f"{ch:+.1f}%"


def _write_table(ws, start_row: int, headers: list[str], rows: list[list], formats: dict[int, str] | None = None):
    for j, h in enumerate(headers, start=1):
        c = ws.cell(row=start_row, column=j, value=h)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    for i, r in enumerate(rows, start=start_row + 1):
        for j, v in enumerate(r, start=1):
            c = ws.cell(row=i, column=j, value=v)
            if formats and j in formats:
                c.number_format = formats[j]
    for j, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(f"{r[j - 1]}") for r in rows]) + 2
        ws.column_dimensions[get_column_letter(j)].width = min(max(width, 10), 40)


def render_excel(pack: KpiPack, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"Sales KPI report - {pack.period.label}"
    ws["A1"].font = Font(size=14, bold=True)
    ws["A2"] = (f"Period {pack.period.start} to {pack.period.end}, compared with "
                f"{pack.previous.start} to {pack.previous.end}. Synthetic data.")
    rows = []
    for r in pack.headline.itertuples(index=False):
        rows.append([r.kpi, r.current, r.previous, _fmt_change(r.kpi, r.change_pct)])
    _write_table(ws, 4, ["KPI", "Current", "Previous", "Change"], rows)
    for i, r in enumerate(pack.headline.itertuples(index=False), start=5):
        for col in (2, 3):
            ws.cell(row=i, column=col).number_format = FORMATS.get(r.kpi, "#,##0.00")
        ws.cell(row=i, column=4).alignment = Alignment(horizontal="right")
    if pack.notes:
        ws.cell(row=6 + len(rows), column=1, value="Notes: " + " ".join(pack.notes)).font = Font(italic=True)

    ws2 = wb.create_sheet("By region")
    _write_table(ws2, 1, ["Region", "Revenue", "Orders", "Share %"],
                 pack.by_region[["region", "revenue", "orders", "share_pct"]].values.tolist(),
                 {2: "#,##0.00", 3: "#,##0", 4: "0.0"})

    ws3 = wb.create_sheet("Top products")
    _write_table(ws3, 1, ["Product", "Category", "Revenue", "Units"],
                 pack.top_products[["product_id", "category", "revenue", "units"]].values.tolist(),
                 {3: "#,##0.00", 4: "#,##0"})

    ws4 = wb.create_sheet("Daily trend")
    daily_rows = [[d.date(), float(v)] for d, v in zip(pack.daily["date"], pack.daily["revenue"])]
    _write_table(ws4, 1, ["Date", "Revenue"], daily_rows, {1: "yyyy-mm-dd", 2: "#,##0.00"})
    if len(daily_rows) > 1:
        chart = LineChart()
        chart.title = "Daily revenue"
        chart.y_axis.title = "Revenue"
        chart.legend = None
        data = Reference(ws4, min_col=2, min_row=1, max_row=len(daily_rows) + 1)
        cats = Reference(ws4, min_col=1, min_row=2, max_row=len(daily_rows) + 1)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        chart.height, chart.width = 8, 18
        ws4.add_chart(chart, "D2")
    wb.save(path)
    return path


def render_email_html(pack: KpiPack, report_url: str | None = None) -> str:
    """Inline-styled HTML (email clients ignore <style> blocks and external CSS)."""
    td = 'style="padding:6px 10px;border-bottom:1px solid #d0d7de"'
    th = 'style="padding:6px 10px;background:#1f3864;color:#ffffff;text-align:left"'
    kpi_rows = []
    for r in pack.headline.itertuples(index=False):
        ch = r.change_pct
        color = "#57606a" if ch is None or ch != ch else ("#1a7f37" if ch >= 0 else "#cf222e")
        kpi_rows.append(f"<tr><td {td}>{html.escape(r.kpi)}</td>"
                        f'<td {td} align="right">{_fmt_value(r.kpi, r.current)}</td>'
                        f'<td {td} align="right">{_fmt_value(r.kpi, r.previous)}</td>'
                        f'<td {td} align="right" style="color:{color}">{_fmt_change(r.kpi, ch)}</td></tr>')
    region_rows = "".join(
        f"<tr><td {td}>{html.escape(str(r.region))}</td><td {td} align=\"right\">{r.revenue:,.2f}</td>"
        f"<td {td} align=\"right\">{r.share_pct:.1f}%</td></tr>" for r in pack.by_region.itertuples(index=False))
    notes = "".join(f'<p style="color:#9a6700">{html.escape(n)}</p>' for n in pack.notes)
    link = (f'<p><a href="{html.escape(report_url)}">Open the full report</a></p>' if report_url else "")
    return f"""<html><body style="font-family:Segoe UI,Arial,sans-serif;color:#1f2328">
<h2 style="margin-bottom:4px">Sales KPI report - {html.escape(pack.period.label)}</h2>
<p style="color:#57606a;margin-top:0">{pack.period.start} to {pack.period.end} vs {pack.previous.start} to {pack.previous.end}</p>
{notes}
<table cellspacing="0" style="border-collapse:collapse">
<tr><th {th}>KPI</th><th {th}>Current</th><th {th}>Previous</th><th {th}>Change</th></tr>
{''.join(kpi_rows)}
</table>
<h3>Revenue by region</h3>
<table cellspacing="0" style="border-collapse:collapse">
<tr><th {th}>Region</th><th {th}>Revenue</th><th {th}>Share</th></tr>
{region_rows}
</table>
{link}
<p style="color:#57606a;font-size:12px">Automated report generated from synthetic data. The Excel workbook is attached.</p>
</body></html>"""
