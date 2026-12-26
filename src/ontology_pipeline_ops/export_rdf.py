"""RDF as JSON-LD and Turtle for the mapped shipment graph."""

from __future__ import annotations

import json

from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.ontology import Ontology

CONTEXT = {
    "nk": "https://nordkai.example/ontology#",
    "hub": {"@id": "nk:hub", "@type": "@id"},
}


def jsonld_document(ontology: Ontology | None = None) -> dict[str, object]:
    data = ontology if ontology is not None else run_pipeline()
    graph: list[dict[str, object]] = []
    for hub_id in sorted(data.hubs):
        hub = data.hubs[hub_id]
        node: dict[str, object] = {
            "@id": f"nk:hub-{hub.hub_id}",
            "@type": "nk:Hub",
            "hubId": hub.hub_id,
            "name": hub.name,
            "city": hub.city,
        }
        if hub.dwell_limit_hours is not None:
            node["dwellLimitHours"] = hub.dwell_limit_hours
        graph.append(node)
    for shipment_id in sorted(data.shipments):
        ship = data.shipments[shipment_id]
        node = {
            "@id": f"nk:shipment-{ship.shipment_id}",
            "@type": "nk:Shipment",
            "shipmentId": ship.shipment_id,
            "hub": {"@id": f"nk:hub-{ship.hub_id}"},
            "cargo": ship.cargo,
            "originHub": ship.origin_hub,
            "destHub": ship.dest_hub,
            "status": ship.status,
            "priorityScore": ship.priority_score,
            "congested": ship.congested,
            "slaBreach": ship.sla_breach,
            "cargoSlaBreach": ship.cargo_sla_breach,
            "overDwell": ship.over_dwell,
            "missingHop": ship.missing_hop,
            "reeferBreach": ship.reefer_breach,
            "carbonBreach": ship.carbon_breach,
        }
        if ship.via_hub.strip():
            node["viaHub"] = ship.via_hub
        if ship.lane_util_pct is not None:
            node["laneUtilPct"] = ship.lane_util_pct
        graph.append(node)
    for item in sorted(data.unknown_hubs, key=lambda row: row.shipment_id):
        graph.append(
            {
                "@id": f"nk:unknown-{item.shipment_id}",
                "@type": "nk:UnknownHub",
                "shipmentId": item.shipment_id,
                "rawHub": item.raw_hub,
                "cargo": item.cargo,
                "quarantined": True,
            }
        )
    return {"@context": CONTEXT, "@graph": graph}


def render_jsonld(ontology: Ontology | None = None) -> str:
    return json.dumps(jsonld_document(ontology), indent=2) + "\n"


def _ttl_str(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ttl_bool(value: bool) -> str:
    return "true" if value else "false"


def _turtle_subject(
    subject: str, rdf_type: str, pairs: list[tuple[str, str]]
) -> list[str]:
    lines = [f"nk:{subject} a nk:{rdf_type} ;"]
    for index, (predicate, obj) in enumerate(pairs):
        ending = " ." if index == len(pairs) - 1 else " ;"
        lines.append(f"    nk:{predicate} {obj}{ending}")
    return lines


def render_turtle(ontology: Ontology | None = None) -> str:
    data = ontology if ontology is not None else run_pipeline()
    lines = ["@prefix nk: <https://nordkai.example/ontology#> .", ""]
    for hub_id in sorted(data.hubs):
        hub = data.hubs[hub_id]
        pairs: list[tuple[str, str]] = [
            ("hubId", _ttl_str(hub.hub_id)),
            ("name", _ttl_str(hub.name)),
            ("city", _ttl_str(hub.city)),
        ]
        if hub.dwell_limit_hours is not None:
            pairs.append(("dwellLimitHours", str(hub.dwell_limit_hours)))
        lines.extend(_turtle_subject(f"hub-{hub.hub_id}", "Hub", pairs))
    for shipment_id in sorted(data.shipments):
        ship = data.shipments[shipment_id]
        pairs = [
            ("shipmentId", _ttl_str(ship.shipment_id)),
            ("hub", f"nk:hub-{ship.hub_id}"),
            ("cargo", _ttl_str(ship.cargo)),
            ("originHub", _ttl_str(ship.origin_hub)),
            ("destHub", _ttl_str(ship.dest_hub)),
        ]
        if ship.via_hub.strip():
            pairs.append(("viaHub", _ttl_str(ship.via_hub)))
        pairs.extend(
            [
                ("status", _ttl_str(ship.status)),
                ("priorityScore", str(ship.priority_score)),
            ]
        )
        if ship.lane_util_pct is not None:
            pairs.append(("laneUtilPct", str(ship.lane_util_pct)))
        pairs.extend(
            [
                ("congested", _ttl_bool(ship.congested)),
                ("slaBreach", _ttl_bool(ship.sla_breach)),
                ("cargoSlaBreach", _ttl_bool(ship.cargo_sla_breach)),
                ("overDwell", _ttl_bool(ship.over_dwell)),
                ("missingHop", _ttl_bool(ship.missing_hop)),
                ("reeferBreach", _ttl_bool(ship.reefer_breach)),
                ("carbonBreach", _ttl_bool(ship.carbon_breach)),
            ]
        )
        lines.extend(_turtle_subject(f"shipment-{ship.shipment_id}", "Shipment", pairs))
    for item in sorted(data.unknown_hubs, key=lambda row: row.shipment_id):
        pairs = [
            ("shipmentId", _ttl_str(item.shipment_id)),
            ("rawHub", _ttl_str(item.raw_hub)),
            ("cargo", _ttl_str(item.cargo)),
            ("quarantined", "true"),
        ]
        lines.extend(_turtle_subject(f"unknown-{item.shipment_id}", "UnknownHub", pairs))
    return "\n".join(lines) + "\n"
