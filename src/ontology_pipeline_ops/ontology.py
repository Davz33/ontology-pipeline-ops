from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Hub:
    hub_id: str
    name: str
    city: str
    dwell_limit_hours: int | None = None


@dataclass
class Shipment:
    shipment_id: str
    hub_id: str
    eta_hours: int
    actual_hours: int
    cargo: str
    origin_hub: str = ""
    dest_hub: str = ""
    via_hub: str = ""
    status: str = "on_time"
    sla_breach: bool = False
    hop_count: int = 1
    missing_hop: bool = False
    dwell_hours: int = 0
    over_dwell: bool = False
    cargo_sla_breach: bool = False
    congested: bool = False
    lane_util_pct: int | None = None
    priority_score: int = 0
    reefer_c: int | None = None
    reefer_breach: bool = False
    carbon_kg: int | None = None
    carbon_breach: bool = False


@dataclass(frozen=True)
class UnknownHub:
    shipment_id: str
    raw_hub: str
    cargo: str


@dataclass
class Ontology:
    hubs: dict[str, Hub]
    shipments: dict[str, Shipment]
    unknown_hubs: list[UnknownHub]
    congested_hubs: list[str] = field(default_factory=list)
    top_priority_shipment: str | None = None

    def hub_for(self, shipment_id: str) -> Hub:
        shipment = self.shipments[shipment_id]
        return self.hubs[shipment.hub_id]


def build_ontology(hub_rows: list[dict[str, str]], shipment_rows: list[dict[str, str]]) -> Ontology:
    hubs = {
        row["hub_id"]: Hub(
            row["hub_id"],
            row["name"],
            row["city"],
            int(row["dwell_limit_hours"]) if row.get("dwell_limit_hours") else None,
        )
        for row in hub_rows
    }
    shipments: dict[str, Shipment] = {}
    unknown: list[UnknownHub] = []
    for row in shipment_rows:
        hub_id = row["hub_id"]
        if hub_id not in hubs:
            unknown.append(
                UnknownHub(
                    shipment_id=row["shipment_id"],
                    raw_hub=hub_id,
                    cargo=row.get("cargo", ""),
                )
            )
            continue
        shipments[row["shipment_id"]] = Shipment(
            shipment_id=row["shipment_id"],
            hub_id=hub_id,
            eta_hours=int(row["eta_hours"]),
            actual_hours=int(row["actual_hours"]),
            cargo=row["cargo"],
            origin_hub=row.get("origin_hub", ""),
            dest_hub=row.get("dest_hub", ""),
            via_hub=row.get("via_hub", ""),
            dwell_hours=int(row["dwell_hours"]) if row.get("dwell_hours") else 0,
            reefer_c=int(row["reefer_c"]) if row.get("reefer_c") else None,
            carbon_kg=int(row["carbon_kg"]) if row.get("carbon_kg") else None,
        )
    return Ontology(hubs=hubs, shipments=shipments, unknown_hubs=unknown)
