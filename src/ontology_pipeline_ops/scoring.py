from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ontology_pipeline_ops.ingest import read_csv
from ontology_pipeline_ops.ontology import Ontology, Shipment


@dataclass(frozen=True)
class ReeferLimit:
    min_c: int
    max_c: int


def load_reefer_limits(path: Path | None) -> dict[str, ReeferLimit]:
    if path is None or not path.is_file():
        return {}
    limits: dict[str, ReeferLimit] = {}
    for row in read_csv(path):
        limits[row["cargo"]] = ReeferLimit(
            int(row["min_c"]),
            int(row["max_c"]),
        )
    return limits


def load_carbon_budget(path: Path | None) -> dict[str, int]:
    if path is None or not path.is_file():
        return {}
    budget: dict[str, int] = {}
    for row in read_csv(path):
        budget[row["cargo"]] = int(row["max_kg_co2"])
    return budget


def lane_util_percent(actual_hours: int, allowed_hours: int | None) -> int | None:
    if allowed_hours is None or allowed_hours <= 0:
        return None
    return 100 * actual_hours // allowed_hours


def shipment_priority(shipment: Shipment) -> int:
    score = 0
    if shipment.status == "delayed":
        score += 40
    if shipment.sla_breach:
        score += 25
    if shipment.cargo_sla_breach:
        score += 20
    if shipment.over_dwell:
        score += 15
    if shipment.missing_hop:
        score += 10
    if shipment.congested:
        score += 5
    if shipment.reefer_breach:
        score += 12
    if shipment.carbon_breach:
        score += 8
    return score


def apply_lane_util(ontology: Ontology, lanes: dict[tuple[str, str], int]) -> Ontology:
    for shipment in ontology.shipments.values():
        allowed = lanes.get((shipment.origin_hub, shipment.dest_hub))
        shipment.lane_util_pct = lane_util_percent(shipment.actual_hours, allowed)
    return ontology


def apply_priority_scores(ontology: Ontology) -> Ontology:
    top_id: str | None = None
    top_score = -1
    for shipment in ontology.shipments.values():
        score = shipment_priority(shipment)
        shipment.priority_score = score
        if score > top_score or (score == top_score and (top_id is None or shipment.shipment_id < top_id)):
            top_score = score
            top_id = shipment.shipment_id
    ontology.top_priority_shipment = top_id
    return ontology


def apply_reefer_checks(
    ontology: Ontology, limits: dict[str, ReeferLimit]
) -> Ontology:
    for shipment in ontology.shipments.values():
        limit = limits.get(shipment.cargo)
        if limit is None or shipment.reefer_c is None:
            shipment.reefer_breach = False
            continue
        shipment.reefer_breach = (
            shipment.reefer_c < limit.min_c or shipment.reefer_c > limit.max_c
        )
    return ontology


def apply_carbon_checks(ontology: Ontology, budget: dict[str, int]) -> Ontology:
    for shipment in ontology.shipments.values():
        cap = budget.get(shipment.cargo)
        if cap is None or shipment.carbon_kg is None:
            shipment.carbon_breach = False
            continue
        shipment.carbon_breach = shipment.carbon_kg > cap
    return ontology