"""Data-quality checks over hubs, shipments, and the rule tables beside them."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ontology_pipeline_ops.ingest import read_csv
from ontology_pipeline_ops.loop import (
    load_cargo_sla,
    load_hub_capacity,
    load_lanes,
    run_pipeline,
)
from ontology_pipeline_ops.paths import SOURCES
from ontology_pipeline_ops.scoring import load_carbon_budget, load_reefer_limits


def _duplicates(ids: list[str]) -> int:
    return sum(count - 1 for count in Counter(ids).values() if count > 1)


def validation_report(
    hubs_path: Path | None = None,
    shipments_path: Path | None = None,
) -> dict[str, object]:
    hubs_file = hubs_path if hubs_path is not None else SOURCES / "hubs.csv"
    shipments_file = (
        shipments_path if shipments_path is not None else SOURCES / "shipments.csv"
    )
    root = hubs_file.parent
    hub_rows = read_csv(hubs_file)
    shipment_rows = read_csv(shipments_file)
    ontology = run_pipeline(hubs_path=hubs_file, shipments_path=shipments_file)
    mapped = list(ontology.shipments.values())
    lanes = load_lanes(root / "lanes.csv")
    cargo_sla = load_cargo_sla(root / "cargo_sla.csv")
    capacity = load_hub_capacity(root / "hub_capacity.csv")
    reefer = load_reefer_limits(root / "reefer_limits.csv")
    carbon = load_carbon_budget(root / "carbon_budget.csv")

    dup_hubs = _duplicates([row["hub_id"] for row in hub_rows])
    dup_ships = _duplicates([row["shipment_id"] for row in shipment_rows])
    unknown = len(ontology.unknown_hubs)
    missing_via = sum(1 for ship in mapped if ship.missing_hop)
    missing_lane = sum(
        1 for ship in mapped if (ship.origin_hub, ship.dest_hub) not in lanes
    )
    missing_cargo = sum(1 for ship in mapped if ship.cargo not in cargo_sla)
    missing_capacity = sum(1 for hub_id in ontology.hubs if hub_id not in capacity)
    missing_reefer = sum(
        1
        for ship in mapped
        if ship.reefer_c is not None and ship.cargo not in reefer
    )
    missing_carbon = sum(
        1
        for ship in mapped
        if ship.carbon_kg is not None and ship.cargo not in carbon
    )
    negative = sum(
        1
        for row in shipment_rows
        if int(row["eta_hours"]) < 0
        or int(row["actual_hours"]) < 0
        or int(row["dwell_hours"] or 0) < 0
    )

    checks = [
        {"name": "duplicate_hub_ids", "count": dup_hubs, "failed": dup_hubs > 0},
        {"name": "duplicate_shipment_ids", "count": dup_ships, "failed": dup_ships > 0},
        {"name": "unknown_hubs", "count": unknown, "failed": False},
        {"name": "missing_via_hub", "count": missing_via, "failed": False},
        {"name": "missing_lane_rule", "count": missing_lane, "failed": False},
        {"name": "missing_cargo_rule", "count": missing_cargo, "failed": False},
        {"name": "missing_capacity_rule", "count": missing_capacity, "failed": False},
        {"name": "missing_reefer_rule", "count": missing_reefer, "failed": False},
        {"name": "missing_carbon_rule", "count": missing_carbon, "failed": False},
        {"name": "negative_hours", "count": negative, "failed": negative > 0},
    ]
    for check in checks:
        if check["failed"]:
            check["status"] = "fail"
        elif int(check["count"]) > 0:
            check["status"] = "warn"
        else:
            check["status"] = "ok"
    failed = sum(1 for check in checks if check["status"] == "fail")
    warned = sum(1 for check in checks if check["status"] == "warn")
    overall = "fail" if failed else "warn" if warned else "ok"
    return {
        "checks": checks,
        "failed": failed,
        "warned": warned,
        "status": overall,
    }


def validation_lines(report: dict[str, object] | None = None) -> list[str]:
    data = report if report is not None else validation_report()
    checks = data["checks"]
    assert isinstance(checks, list)
    lines = [
        f"check {item['name']} status={item['status']} detail={item['count']}"
        for item in checks
    ]
    lines.append(
        f"validate status={data['status']} fail={data['failed']} warn={data['warned']}"
    )
    return lines
