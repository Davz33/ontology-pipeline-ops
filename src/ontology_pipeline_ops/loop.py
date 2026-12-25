from __future__ import annotations

from pathlib import Path

from ontology_pipeline_ops.actions import (
    apply_cargo_sla,
    apply_delay_actions,
    apply_dwell,
    apply_hops,
    apply_hub_capacity,
    apply_lane_sla,
)
from ontology_pipeline_ops.scoring import (
    apply_carbon_checks,
    apply_lane_util,
    apply_priority_scores,
    apply_reefer_checks,
    load_carbon_budget,
    load_reefer_limits,
)
from ontology_pipeline_ops.ingest import read_csv
from ontology_pipeline_ops.ontology import Ontology, build_ontology
from ontology_pipeline_ops.paths import SOURCES


def load_lanes(path: Path | None) -> dict[tuple[str, str], int]:
    if path is None or not path.is_file():
        return {}
    lanes: dict[tuple[str, str], int] = {}
    for row in read_csv(path):
        lanes[(row["origin_hub"], row["dest_hub"])] = int(row["allowed_hours"])
    return lanes


def load_cargo_sla(path: Path | None) -> dict[str, int]:
    if path is None or not path.is_file():
        return {}
    cargo_sla: dict[str, int] = {}
    for row in read_csv(path):
        cargo_sla[row["cargo"]] = int(row["allowed_hours"])
    return cargo_sla


def load_hub_capacity(path: Path | None) -> dict[str, int]:
    if path is None or not path.is_file():
        return {}
    capacity: dict[str, int] = {}
    for row in read_csv(path):
        capacity[row["hub_id"]] = int(row["max_open"])
    return capacity


def run_pipeline(
    sources: Path | None = None,
    hubs_path: Path | None = None,
    shipments_path: Path | None = None,
    lanes_path: Path | None = None,
    cargo_sla_path: Path | None = None,
    hub_capacity_path: Path | None = None,
) -> Ontology:
    root = sources if sources is not None else SOURCES
    hubs_file = hubs_path if hubs_path is not None else root / "hubs.csv"
    hubs = read_csv(hubs_file)
    shipments = read_csv(
        shipments_path if shipments_path is not None else root / "shipments.csv"
    )
    if lanes_path is None:
        lanes_path = hubs_file.parent / "lanes.csv"
    if cargo_sla_path is None:
        cargo_sla_path = hubs_file.parent / "cargo_sla.csv"
    if hub_capacity_path is None:
        hub_capacity_path = hubs_file.parent / "hub_capacity.csv"
    reefer_path = hubs_file.parent / "reefer_limits.csv"
    carbon_path = hubs_file.parent / "carbon_budget.csv"
    lane_table = load_lanes(lanes_path)
    ontology = build_ontology(hubs, shipments)
    ontology = apply_delay_actions(ontology)
    ontology = apply_lane_sla(ontology, lane_table)
    ontology = apply_lane_util(ontology, lane_table)
    ontology = apply_hops(ontology)
    ontology = apply_dwell(ontology)
    ontology = apply_cargo_sla(ontology, load_cargo_sla(cargo_sla_path))
    ontology = apply_hub_capacity(ontology, load_hub_capacity(hub_capacity_path))
    ontology = apply_reefer_checks(ontology, load_reefer_limits(reefer_path))
    ontology = apply_carbon_checks(ontology, load_carbon_budget(carbon_path))
    return apply_priority_scores(ontology)
