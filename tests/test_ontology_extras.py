from __future__ import annotations

import json
from pathlib import Path

from ontology_pipeline_ops.__main__ import main
from ontology_pipeline_ops.explain import explain_lines, shipment_components
from ontology_pipeline_ops.export_rdf import jsonld_document, render_jsonld, render_turtle
from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.schema_graph import schema_counts, schema_lines
from ontology_pipeline_ops.validation import validation_lines, validation_report


def test_schema_browser_lists_classes_relations_and_rules() -> None:
    lines = schema_lines()
    joined = "\n".join(lines)
    assert "class Hub instances=2 properties=hub_id,name,city,dwell_limit_hours" in joined
    assert "class Shipment instances=4" in joined
    assert "class UnknownHub instances=1" in joined
    assert "relation Shipment->Hub via hub_id count=4" in joined
    assert "relation Shipment->Hub via via_hub count=2" in joined
    assert "relation UnknownHub->Hub via raw_hub quarantined=1" in joined
    assert "type Lane instances=3" in joined
    assert "type CargoRule instances=5" in joined
    assert "type HubCapacity instances=2" in joined
    counts = schema_counts()
    assert counts["mapped"] == 4
    assert counts["unknown"] == 1
    assert counts["capacity_rules"] == 2


def test_validation_report_flags_unknown_and_missing_via() -> None:
    report = validation_report()
    by_name = {item["name"]: item for item in report["checks"]}
    assert by_name["unknown_hubs"]["status"] == "warn"
    assert by_name["unknown_hubs"]["count"] == 1
    assert by_name["missing_via_hub"]["status"] == "warn"
    assert by_name["duplicate_hub_ids"]["status"] == "ok"
    assert by_name["missing_lane_rule"]["status"] == "ok"
    assert report["failed"] == 0
    assert report["warned"] == 2
    assert report["status"] == "warn"
    lines = validation_lines(report)
    assert lines[-1] == "validate status=warn fail=0 warn=2"


def test_validation_fails_on_duplicate_and_negative_hours(tmp_path: Path) -> None:
    hubs = tmp_path / "hubs.csv"
    shipments = tmp_path / "shipments.csv"
    hubs.write_text(
        "hub_id,name,city,dwell_limit_hours\n"
        "HUB-HAM,Nordkai Hamburg,Hamburg,6\n"
        "HUB-HAM,Nordkai Hamburg,Hamburg,6\n",
        encoding="utf-8",
    )
    shipments.write_text(
        "shipment_id,hub_id,eta_hours,actual_hours,cargo,origin_hub,dest_hub,via_hub,dwell_hours\n"
        "SHP-A,HUB-HAM,8,8,packaging,HUB-HAM,HUB-HAM,,-2\n"
        "SHP-A,HUB-HAM,8,8,packaging,HUB-HAM,HUB-HAM,,1\n",
        encoding="utf-8",
    )
    report = validation_report(hubs_path=hubs, shipments_path=shipments)
    by_name = {item["name"]: item for item in report["checks"]}
    assert by_name["duplicate_hub_ids"]["status"] == "fail"
    assert by_name["duplicate_shipment_ids"]["status"] == "fail"
    assert by_name["negative_hours"]["status"] == "fail"
    assert report["status"] == "fail"
    assert main(["validate", "--hubs", str(hubs), "--shipments", str(shipments)]) == 1


def test_explain_components_sum_to_priority() -> None:
    ontology = run_pipeline()
    for shipment_id, shipment in ontology.shipments.items():
        parts = shipment_components(shipment)
        assert sum(int(item["points"]) for item in parts) == shipment.priority_score
        assert shipment_id
    lines = explain_lines(ontology)
    top = next(line for line in lines if line.startswith("explain SHP-1002 "))
    assert top == (
        "explain SHP-1002 total=122 delayed=+40 lane=+25 cargo=+20 "
        "over_dwell=+15 missing_hop=+10 congested=+0 reefer=+12 carbon=+0"
    )
    assert lines[-1] == "explain top=SHP-1002 total=122"


def test_jsonld_export_links_hubs_and_quarantine() -> None:
    doc = jsonld_document()
    assert doc["@context"]["nk"] == "https://nordkai.example/ontology#"
    graph = doc["@graph"]
    assert isinstance(graph, list)
    ids = {node["@id"]: node for node in graph}
    assert ids["nk:hub-HUB-HAM"]["city"] == "Hamburg"
    ship = ids["nk:shipment-SHP-1002"]
    assert ship["hub"] == {"@id": "nk:hub-HUB-RTM"}
    assert ship["priorityScore"] == 122
    assert ship["reeferBreach"] is True
    unknown = ids["nk:unknown-SHP-1004"]
    assert unknown["@type"] == "nk:UnknownHub"
    assert unknown["rawHub"] == "HUB-OSL"
    assert unknown["quarantined"] is True
    parsed = json.loads(render_jsonld())
    assert len(parsed["@graph"]) == 7


def test_turtle_export_round_trips_main_nodes() -> None:
    ttl = render_turtle()
    assert ttl.startswith("@prefix nk: <https://nordkai.example/ontology#> .")
    assert "nk:hub-HUB-HAM a nk:Hub ;" in ttl
    assert 'nk:city "Hamburg" ;' in ttl
    assert "nk:shipment-SHP-1002 a nk:Shipment ;" in ttl
    assert "nk:hub nk:hub-HUB-RTM ;" in ttl
    assert "nk:unknown-SHP-1004 a nk:UnknownHub ;" in ttl
    assert 'nk:rawHub "HUB-OSL" ;' in ttl


def test_cli_extras_commands(tmp_path: Path, capsys) -> None:
    assert main(["schema"]) == 0
    out = capsys.readouterr().out
    assert "class Hub instances=2" in out
    assert main(["validate"]) == 0
    assert "validate status=warn fail=0 warn=2" in capsys.readouterr().out
    assert main(["explain"]) == 0
    assert "explain top=SHP-1002 total=122" in capsys.readouterr().out
    out_path = tmp_path / "graph.jsonld"
    assert main(["export", "--format", "jsonld", "--output", str(out_path)]) == 0
    assert json.loads(out_path.read_text(encoding="utf-8"))["@graph"]
    assert main(["export", "--format", "turtle"]) == 0
    assert "@prefix nk:" in capsys.readouterr().out
