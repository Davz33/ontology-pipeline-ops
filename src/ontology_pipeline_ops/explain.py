"""Priority score breakdown for each mapped shipment."""

from __future__ import annotations

from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.ontology import Ontology, Shipment

COMPONENTS: tuple[tuple[str, int], ...] = (
    ("delayed", 40),
    ("lane", 25),
    ("cargo", 20),
    ("over_dwell", 15),
    ("missing_hop", 10),
    ("congested", 5),
    ("reefer", 12),
    ("carbon", 8),
)


def shipment_components(shipment: Shipment) -> list[dict[str, object]]:
    hits = {
        "delayed": shipment.status == "delayed",
        "lane": shipment.sla_breach,
        "cargo": shipment.cargo_sla_breach,
        "over_dwell": shipment.over_dwell,
        "missing_hop": shipment.missing_hop,
        "congested": shipment.congested,
        "reefer": shipment.reefer_breach,
        "carbon": shipment.carbon_breach,
    }
    return [
        {
            "key": key,
            "weight": weight,
            "hit": bool(hits[key]),
            "points": weight if hits[key] else 0,
        }
        for key, weight in COMPONENTS
    ]


def explain_lines(ontology: Ontology | None = None) -> list[str]:
    data = ontology if ontology is not None else run_pipeline()
    lines: list[str] = []
    for shipment_id in sorted(data.shipments):
        shipment = data.shipments[shipment_id]
        parts = " ".join(
            f"{item['key']}=+{item['points']}"
            for item in shipment_components(shipment)
        )
        lines.append(
            f"explain {shipment_id} total={shipment.priority_score} {parts}"
        )
    top = data.top_priority_shipment or "none"
    top_score = data.shipments[top].priority_score if top in data.shipments else 0
    lines.append(f"explain top={top} total={top_score}")
    return lines
