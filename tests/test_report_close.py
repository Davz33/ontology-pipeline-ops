"""Operator HTML opens with a close that names the unknown hub."""

from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.report import render_html, shipment_rows


def test_report_close_names_unknown_hub() -> None:
    ontology = run_pipeline()
    rows = shipment_rows(ontology)
    unknown = [
        {"shipment_id": item.shipment_id, "raw_hub": item.raw_hub, "cargo": item.cargo}
        for item in ontology.unknown_hubs
    ]
    html = render_html(rows, unknown, ontology.congested_hubs)
    assert "Operator close" in html
    assert "HUB-OSL" in html
    assert "pill" in html
    assert html.find("Operator close") < html.find("Mapped shipments")
    assert ":root {{" not in html
