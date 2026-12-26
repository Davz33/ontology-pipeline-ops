from __future__ import annotations

from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.workbench import pipeline_rows, unknown_hubs
from ontology_pipeline_ops.workbench_detail import (
    drilldown_html,
    relationship_card_html,
    relationship_svg,
    schema_card_html,
    search_rows,
    shipment_choice_ids,
    validation_card_html,
)


def test_search_rows_matches_shipment_cargo_and_city() -> None:
    rows = pipeline_rows()
    assert [row["shipment_id"] for row in search_rows(rows, "shp-1002")] == ["SHP-1002"]
    assert [row["shipment_id"] for row in search_rows(rows, "cold chain")] == ["SHP-1002"]
    assert [row["shipment_id"] for row in search_rows(rows, "Rotterdam")] == ["SHP-1002"]
    assert search_rows(rows, "  ") == rows
    assert search_rows(rows, "no-such-shipment") == []


def test_shipment_choice_ids_include_auto_unknown_and_mapped() -> None:
    choices = shipment_choice_ids(pipeline_rows(), unknown_hubs())
    assert choices[0] == "auto (top priority)"
    assert "SHP-1002" in choices
    assert "SHP-1004" in choices
    assert choices.index("SHP-1001") < choices.index("SHP-1002")


def test_drilldown_highlights_top_priority_and_unknown() -> None:
    ontology = run_pipeline()
    rows = pipeline_rows()
    unknown = unknown_hubs()
    auto = drilldown_html(ontology, rows, unknown, "auto (top priority)")
    assert "Drill-down · SHP-1002" in auto
    assert "Priority score <b>122</b>" in auto
    assert "Nordkai Rotterdam" in auto
    mapped = drilldown_html(ontology, rows, unknown, "SHP-1001")
    assert "SHP-1001" in mapped and "machine parts" in mapped
    assert "carbon" in mapped
    quarantined = drilldown_html(ontology, rows, unknown, "SHP-1004")
    assert "SHP-1004" in quarantined
    assert "HUB-OSL" in quarantined
    assert "quarantined" in quarantined
    assert "map this raw hub code" in quarantined.lower()


def test_validation_and_schema_cards_render_checks() -> None:
    val = validation_card_html()
    assert 'data-card="validation"' in val
    assert "validation" in val.lower()
    assert "unknown_hubs" in val
    assert 'class="wb-pill warn"' in val
    assert "2 warn" in val
    schema = schema_card_html()
    assert 'data-card="schema"' in schema
    assert "Hub" in schema and "Shipment" in schema
    assert "UnknownHub" in schema
    assert "HubCapacity" in schema
    assert "8 classes" in schema


def test_relationship_view_draws_hubs_lane_and_quarantine() -> None:
    ontology = run_pipeline()
    svg = relationship_svg(ontology)
    assert 'aria-label="Hub and shipment relationship view"' in svg
    assert "HUB-HAM" in svg and "HUB-RTM" in svg
    assert "SHP-1001" in svg and "SHP-1002" in svg
    assert "raw HUB-OSL" in svg
    assert 'class="wb-rel-ship delayed"' in svg
    assert 'class="wb-rel-hub bad"' in svg
    assert "lane" in svg
    card = relationship_card_html(ontology)
    assert 'data-card="relationships"' in card
    assert "2 hubs · 4 linked · 1 quarantine" in card
