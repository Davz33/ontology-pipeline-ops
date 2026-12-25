from pathlib import Path

from ontology_pipeline_ops.__main__ import main
from ontology_pipeline_ops.loop import load_cargo_sla, run_pipeline
from ontology_pipeline_ops.paths import SOURCES


def test_cold_chain_allowance_is_tighter_than_timber() -> None:
    cargo_sla = load_cargo_sla(SOURCES / "cargo_sla.csv")
    assert cargo_sla["cold chain food"] < cargo_sla["timber"]


def test_cargo_breach_is_separate_from_delay_and_lane_sla() -> None:
    ontology = run_pipeline()
    machine = ontology.shipments["SHP-1001"]
    textiles = ontology.shipments["SHP-1005"]
    assert machine.status == "on_time"
    assert machine.sla_breach is False
    assert machine.cargo_sla_breach is True
    assert textiles.status == "on_time"
    assert textiles.sla_breach is True
    assert textiles.cargo_sla_breach is False


def test_hub_at_capacity_is_not_congested(tmp_path: Path) -> None:
    hubs = tmp_path / "hubs.csv"
    shipments = tmp_path / "shipments.csv"
    hubs.write_text(
        "hub_id,name,city,dwell_limit_hours\n"
        "HUB-HAM,Nordkai Hamburg,Hamburg,6\n",
        encoding="utf-8",
    )
    shipments.write_text(
        "shipment_id,hub_id,eta_hours,actual_hours,cargo,origin_hub,dest_hub,via_hub,dwell_hours\n"
        "SHP-A,HUB-HAM,8,8,packaging,HUB-HAM,HUB-HAM,,1\n"
        "SHP-B,HUB-HAM,8,8,packaging,HUB-HAM,HUB-HAM,,1\n",
        encoding="utf-8",
    )
    (tmp_path / "hub_capacity.csv").write_text(
        "hub_id,max_open\nHUB-HAM,2\n",
        encoding="utf-8",
    )
    ontology = run_pipeline(hubs_path=hubs, shipments_path=shipments)
    assert ontology.congested_hubs == []
    assert ontology.shipments["SHP-A"].congested is False


def test_unknown_hub_still_exits_one(hubs_csv, shipments_csv) -> None:
    assert main(["run", "--hubs", str(hubs_csv), "--shipments", str(shipments_csv)]) == 1
