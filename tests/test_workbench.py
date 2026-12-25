"""Logistics workbench helpers."""

from ontology_pipeline_ops.workbench import filter_rows, pipeline_rows, unknown_hubs
from ontology_pipeline_ops.workbench_charts import (
    charts_html,
    delay_series,
    flag_counts,
    kpi_strip_html,
    priority_series,
    status_parts,
)


def test_pipeline_rows_include_hub() -> None:
    rows = pipeline_rows()
    assert rows
    assert "hub_id" in rows[0]
    assert unknown_hubs()


def test_filter_late() -> None:
    rows = pipeline_rows()
    late = filter_rows(rows, flag="late")
    assert all(float(row["hours_late"]) > 0 for row in late)


def test_flag_counts_match_rows() -> None:
    rows = pipeline_rows()
    counts = {item["key"]: item["count"] for item in flag_counts(rows)}
    assert counts["late"] == 1
    assert counts["sla"] == 2
    assert counts["cargo_sla"] == 2
    assert counts["over_dwell"] == 2
    assert counts["missing_hop"] == 1
    assert counts["congested"] == 3


def test_priority_series_orders_by_score() -> None:
    rows = pipeline_rows()
    series = priority_series(rows)
    scores = [item["score"] for item in series]
    assert scores == sorted(scores, reverse=True)
    assert series[0]["shipment_id"] == "SHP-1002"
    assert series[0]["tone"] == "bad"


def test_delay_series_orders_by_hours_late() -> None:
    rows = pipeline_rows()
    series = delay_series(rows)
    hours = [item["hours_late"] for item in series]
    assert hours == sorted(hours, reverse=True)
    assert series[0]["shipment_id"] == "SHP-1002"
    assert series[-1]["hours_late"] == -8


def test_status_parts_count_unknown() -> None:
    rows = pipeline_rows()
    parts = status_parts(rows, len(unknown_hubs()))
    assert parts["delayed"] == 1
    assert parts["on_time"] == len(rows) - 1
    assert parts["unknown"] == 1
    assert parts["total"] == len(rows) + 1


def test_charts_html_reflects_filters() -> None:
    rows = pipeline_rows()
    all_html = charts_html(rows, 1, hub="all", flag="all", total=len(rows))
    assert all_html.count('data-chart="') == 4
    assert "SHP-1002" in all_html
    assert "4 of 4 mapped rows in view" in all_html

    late_rows = filter_rows(rows, flag="late")
    late_html = charts_html(late_rows, 1, hub="all", flag="late", total=len(rows))
    assert "1 of 4 mapped rows in view" in late_html
    assert "SHP-1001" not in late_html
    assert "SHP-1002" in late_html

    empty_html = charts_html([], 1, hub="HUB-HAM", flag="late", total=len(rows))
    assert empty_html.count("No mapped rows match this view.") == 3
    assert "0 of 4 mapped rows in view" in empty_html


def test_kpi_strip_tracks_filtered_view() -> None:
    rows = pipeline_rows()
    all_html = kpi_strip_html(rows, 1, mapped_count=len(rows))
    assert 'data-kpi="in-view"' in all_html
    assert 'data-kpi="mapped"' in all_html
    assert 'data-kpi="unknown-hub"' in all_html
    assert '<span class="wb-tile-value">4</span>' in all_html
    late_html = kpi_strip_html(filter_rows(rows, flag="late"), 1, mapped_count=len(rows))
    assert late_html != all_html
    assert '<span class="wb-tile-value">1</span>' in late_html
