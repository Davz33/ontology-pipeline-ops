from ontology_pipeline_ops.loop import run_pipeline


def test_delay_rule_and_hub_links() -> None:
    ontology = run_pipeline()
    assert ontology.shipments["SHP-1001"].status == "on_time"
    assert ontology.shipments["SHP-1002"].status == "delayed"
    assert ontology.shipments["SHP-1003"].status == "on_time"
    assert ontology.hub_for("SHP-1002").city == "Rotterdam"
    assert len(ontology.unknown_hubs) == 1
    assert ontology.unknown_hubs[0].shipment_id == "SHP-1004"
    assert ontology.unknown_hubs[0].raw_hub == "HUB-OSL"
    assert "SHP-1004" not in ontology.shipments
    assert ontology.shipments["SHP-1002"].sla_breach is True
    assert ontology.shipments["SHP-1005"].status == "on_time"
    assert ontology.shipments["SHP-1005"].sla_breach is True
    assert ontology.shipments["SHP-1001"].sla_breach is False
    assert ontology.shipments["SHP-1001"].hop_count == 1
    assert ontology.shipments["SHP-1002"].hop_count == 2
    assert ontology.shipments["SHP-1002"].missing_hop is True
    assert ontology.shipments["SHP-1003"].missing_hop is False
    assert ontology.shipments["SHP-1001"].over_dwell is False
    assert ontology.shipments["SHP-1003"].over_dwell is False
    assert ontology.shipments["SHP-1002"].over_dwell is True
    assert ontology.shipments["SHP-1005"].dwell_hours == 9
    assert ontology.shipments["SHP-1005"].over_dwell is True
    assert ontology.shipments["SHP-1001"].cargo_sla_breach is True
    assert ontology.shipments["SHP-1001"].status == "on_time"
    assert ontology.shipments["SHP-1001"].sla_breach is False
    assert ontology.shipments["SHP-1002"].cargo_sla_breach is True
    assert ontology.shipments["SHP-1003"].cargo_sla_breach is False
    assert ontology.shipments["SHP-1005"].cargo_sla_breach is False
    assert ontology.shipments["SHP-1005"].sla_breach is True
    assert ontology.congested_hubs == ["HUB-HAM"]
    assert ontology.shipments["SHP-1001"].congested is True
    assert ontology.shipments["SHP-1003"].congested is True
    assert ontology.shipments["SHP-1005"].congested is True
    assert ontology.shipments["SHP-1002"].congested is False
    assert ontology.shipments["SHP-1001"].lane_util_pct == 68
    assert ontology.shipments["SHP-1002"].priority_score == 122
    assert ontology.shipments["SHP-1002"].reefer_breach is True
    assert ontology.shipments["SHP-1001"].carbon_breach is True
    assert ontology.top_priority_shipment == "SHP-1002"


def test_delay_when_actual_exceeds_eta() -> None:
    ontology = run_pipeline()
    late = (
        ontology.shipments["SHP-1002"].actual_hours
        - ontology.shipments["SHP-1002"].eta_hours
    )
    assert late > 0
    on_time = (
        ontology.shipments["SHP-1003"].actual_hours
        - ontology.shipments["SHP-1003"].eta_hours
    )
    assert on_time == 0
