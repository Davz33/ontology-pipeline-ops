"""Class and property browser over the shipment ontology fixtures."""

from __future__ import annotations

from pathlib import Path

from ontology_pipeline_ops.ingest import read_csv
from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.paths import SOURCES

SHIPMENT_PROPERTIES = (
    "shipment_id,hub_id,eta_hours,actual_hours,cargo,origin_hub,dest_hub,"
    "via_hub,dwell_hours,status,sla_breach,hop_count,missing_hop,over_dwell,"
    "cargo_sla_breach,congested,lane_util_pct,priority_score,reefer_c,"
    "reefer_breach,carbon_kg,carbon_breach"
)


def _row_count(path: Path) -> int:
    if not path.is_file():
        return 0
    return len(read_csv(path))


def schema_counts(
    hubs_path: Path | None = None,
    shipments_path: Path | None = None,
) -> dict[str, object]:
    hubs_file = hubs_path if hubs_path is not None else SOURCES / "hubs.csv"
    shipments_file = (
        shipments_path if shipments_path is not None else SOURCES / "shipments.csv"
    )
    root = hubs_file.parent
    ontology = run_pipeline(hubs_path=hubs_file, shipments_path=shipments_file)
    mapped = list(ontology.shipments.values())
    return {
        "hub_rows": _row_count(hubs_file),
        "shipment_rows": _row_count(shipments_file),
        "mapped": len(mapped),
        "unknown": len(ontology.unknown_hubs),
        "origins": sum(1 for ship in mapped if ship.origin_hub),
        "dests": sum(1 for ship in mapped if ship.dest_hub),
        "vias": sum(1 for ship in mapped if ship.via_hub.strip()),
        "lanes": _row_count(root / "lanes.csv"),
        "cargo_rules": _row_count(root / "cargo_sla.csv"),
        "reefer_rules": _row_count(root / "reefer_limits.csv"),
        "carbon_rules": _row_count(root / "carbon_budget.csv"),
        "capacity_rules": _row_count(root / "hub_capacity.csv"),
    }


def schema_lines(
    hubs_path: Path | None = None,
    shipments_path: Path | None = None,
) -> list[str]:
    counts = schema_counts(hubs_path=hubs_path, shipments_path=shipments_path)
    return [
        f"class Hub instances={counts['hub_rows']} properties=hub_id,name,city,dwell_limit_hours",
        f"class Shipment instances={counts['mapped']} properties={SHIPMENT_PROPERTIES}",
        f"class UnknownHub instances={counts['unknown']} properties=shipment_id,raw_hub,cargo",
        f"relation Shipment->Hub via hub_id count={counts['mapped']}",
        f"relation Shipment->Hub via origin_hub count={counts['origins']}",
        f"relation Shipment->Hub via dest_hub count={counts['dests']}",
        f"relation Shipment->Hub via via_hub count={counts['vias']}",
        f"relation UnknownHub->Hub via raw_hub quarantined={counts['unknown']}",
        f"type Lane instances={counts['lanes']} properties=origin_hub,dest_hub,allowed_hours",
        f"type CargoRule instances={counts['cargo_rules']} properties=cargo,allowed_hours",
        f"type ReeferRule instances={counts['reefer_rules']} properties=cargo,min_c,max_c",
        f"type CarbonBudget instances={counts['carbon_rules']} properties=cargo,max_kg_co2",
        f"type HubCapacity instances={counts['capacity_rules']} properties=hub_id,max_open",
    ]
