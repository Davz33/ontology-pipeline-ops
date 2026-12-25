from __future__ import annotations

import json
from pathlib import Path

from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.paths import GOLDEN


def build_snapshot() -> dict[str, object]:
    ontology = run_pipeline()
    delayed = sorted(
        sid for sid, ship in ontology.shipments.items() if ship.status == "delayed"
    )
    on_time = sorted(
        sid for sid, ship in ontology.shipments.items() if ship.status == "on_time"
    )
    links = {sid: ship.hub_id for sid, ship in ontology.shipments.items()}
    sla_breach = sorted(
        sid for sid, ship in ontology.shipments.items() if ship.sla_breach
    )
    lane_utils = {
        sid: ship.lane_util_pct
        for sid, ship in sorted(ontology.shipments.items())
        if ship.lane_util_pct is not None
    }
    return {
        "on_time": on_time,
        "delayed": delayed,
        "links": links,
        "sla_breach": sla_breach,
        "top_priority": ontology.top_priority_shipment,
        "reefer_breach": sum(1 for s in ontology.shipments.values() if s.reefer_breach),
        "carbon_breach": sum(1 for s in ontology.shipments.values() if s.carbon_breach),
        "lane_util": lane_utils,
        "priority": {
            sid: ship.priority_score for sid, ship in sorted(ontology.shipments.items())
        },
    }


def compare_snapshot(snapshot: dict[str, object], golden: dict[str, object]) -> list[str]:
    errors: list[str] = []
    for key in ("on_time", "delayed", "sla_breach", "top_priority", "reefer_breach", "carbon_breach"):
        if snapshot.get(key) != golden.get(key):
            errors.append(f"{key}: got {snapshot.get(key)!r}, want {golden.get(key)!r}")
    for key in ("links", "lane_util", "priority"):
        if snapshot.get(key) != golden.get(key):
            errors.append(f"{key} mismatch")
    return errors


def run_evals(golden_path: Path | None = None) -> tuple[bool, list[str]]:
    path = golden_path if golden_path is not None else GOLDEN
    golden = json.loads(path.read_text(encoding="utf-8"))
    snapshot = build_snapshot()
    errors = compare_snapshot(snapshot, golden)
    return not errors, errors