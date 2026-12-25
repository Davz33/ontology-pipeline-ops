from __future__ import annotations

from ontology_pipeline_ops.ontology import Ontology


def apply_delay_actions(ontology: Ontology) -> Ontology:
    for shipment in ontology.shipments.values():
        late = shipment.actual_hours - shipment.eta_hours
        shipment.status = "delayed" if late > 0 else "on_time"
    return ontology


def apply_lane_sla(ontology: Ontology, lanes: dict[tuple[str, str], int]) -> Ontology:
    for shipment in ontology.shipments.values():
        key = (shipment.origin_hub, shipment.dest_hub)
        allowed = lanes.get(key)
        shipment.sla_breach = allowed is not None and shipment.actual_hours > allowed
    return ontology


def apply_hops(ontology: Ontology) -> Ontology:
    for shipment in ontology.shipments.values():
        via = shipment.via_hub.strip()
        if not via:
            shipment.hop_count = 1
            shipment.missing_hop = False
            continue
        shipment.hop_count = 2
        shipment.missing_hop = via not in ontology.hubs
    return ontology


def apply_dwell(ontology: Ontology) -> Ontology:
    for shipment in ontology.shipments.values():
        limit = ontology.hubs[shipment.hub_id].dwell_limit_hours
        shipment.over_dwell = limit is not None and shipment.dwell_hours > limit
    return ontology


def apply_cargo_sla(ontology: Ontology, cargo_sla: dict[str, int]) -> Ontology:
    for shipment in ontology.shipments.values():
        allowed = cargo_sla.get(shipment.cargo)
        shipment.cargo_sla_breach = (
            allowed is not None and shipment.actual_hours > allowed
        )
    return ontology


def apply_hub_capacity(ontology: Ontology, capacity: dict[str, int]) -> Ontology:
    counts: dict[str, int] = {}
    for shipment in ontology.shipments.values():
        counts[shipment.hub_id] = counts.get(shipment.hub_id, 0) + 1
    congested: list[str] = []
    for hub_id, open_count in counts.items():
        limit = capacity.get(hub_id)
        if limit is not None and open_count > limit:
            congested.append(hub_id)
    congested.sort()
    ontology.congested_hubs = congested
    congested_set = set(congested)
    for shipment in ontology.shipments.values():
        shipment.congested = shipment.hub_id in congested_set
    return ontology
