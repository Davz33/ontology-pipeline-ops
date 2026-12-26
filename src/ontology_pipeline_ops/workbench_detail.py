"""Relationship map, validation, schema, and shipment drill-down cards."""

from __future__ import annotations

from html import escape

from ontology_pipeline_ops.explain import shipment_components
from ontology_pipeline_ops.ontology import Ontology, Shipment
from ontology_pipeline_ops.schema_graph import schema_counts
from ontology_pipeline_ops.validation import validation_report

FLAG_LABELS = {
    "delayed": "late ETA",
    "lane": "lane SLA",
    "cargo": "cargo SLA",
    "over_dwell": "over dwell",
    "missing_hop": "missing hop",
    "congested": "hub congested",
    "reefer": "reefer",
    "carbon": "carbon",
}


def search_rows(rows: list[dict[str, object]], query: str) -> list[dict[str, object]]:
    needle = (query or "").strip().lower()
    if not needle:
        return rows
    out: list[dict[str, object]] = []
    for row in rows:
        haystack = " ".join(
            str(row.get(key, ""))
            for key in (
                "shipment_id",
                "hub_id",
                "hub",
                "city",
                "cargo",
                "status",
                "origin_hub",
                "dest_hub",
            )
        ).lower()
        if needle in haystack:
            out.append(row)
    return out


def shipment_choice_ids(rows: list[dict[str, object]], unknown: list[dict[str, str]]) -> list[str]:
    ids = ["auto (top priority)"]
    ids.extend(sorted(str(row["shipment_id"]) for row in rows))
    for item in sorted(unknown, key=lambda row: row["shipment_id"]):
        sid = str(item["shipment_id"])
        if sid not in ids:
            ids.append(sid)
    return ids


def _drill_card(title: str, note: str, body: str) -> str:
    note_html = f'<span class="wb-note">{escape(note)}</span>' if note else ""
    return (
        '<article class="wb-chart wb-detail" data-card="drilldown">'
        f'<header class="wb-head"><h3>{escape(title)}</h3>{note_html}</header>'
        f"{body}</article>"
    )


def _unknown_card(unknown: dict[str, str]) -> str:
    body = (
        '<div class="wb-detail-grid">'
        f'<div><span>Shipment</span><b>{escape(unknown["shipment_id"])}</b></div>'
        f'<div><span>Raw hub code</span><b class="hot">{escape(unknown["raw_hub"])}</b></div>'
        f'<div><span>Cargo</span><b>{escape(unknown.get("cargo", ""))}</b></div>'
        '<div><span>State</span><b class="hot">quarantined</b></div>'
        "</div>"
        '<p class="wb-detail-next">Next action: map this raw hub code onto '
        "hubs.csv, then rerun the close.</p>"
    )
    return _drill_card(
        f"Drill-down · {unknown['shipment_id']}", "unknown hub", body
    )


def _mapped_card(ontology: Ontology, row: dict[str, object]) -> str:
    shipment_id = str(row["shipment_id"])
    shipment: Shipment = ontology.shipments[shipment_id]
    hub = ontology.hubs[shipment.hub_id]
    model = ontology.hubs.get(shipment.via_hub.strip()) if shipment.via_hub.strip() else None
    via_label = shipment.via_hub.strip() or "none"
    if shipment.via_hub.strip() and model is None:
        via_label = f"{shipment.via_hub.strip()} (missing)"
    fields = [
        ("Hub", f"{hub.hub_id} · {hub.name}"),
        ("City", hub.city),
        ("Cargo", shipment.cargo),
        ("Status", shipment.status),
        ("Lane", f"{shipment.origin_hub} → {shipment.dest_hub}"),
        ("Lane SLA", "breach" if shipment.sla_breach else "ok"),
        ("Cargo SLA", "breach" if shipment.cargo_sla_breach else "ok"),
        ("Via hub", via_label),
        ("Hops", f"{shipment.hop_count} · missing={str(shipment.missing_hop).lower()}"),
        ("Dwell", f"{shipment.dwell_hours}h · limit={hub.dwell_limit_hours}h"),
        ("Lane util", "n/a" if shipment.lane_util_pct is None else f"{shipment.lane_util_pct}%"),
        ("Congested", "yes" if shipment.congested else "no"),
        ("Reefer", "breach" if shipment.reefer_breach else "ok"),
        ("Carbon", "breach" if shipment.carbon_breach else "ok"),
    ]
    grid = "".join(
        f'<div><span>{escape(label)}</span><b>{escape(value)}</b></div>'
        for label, value in fields
    )
    components = shipment_components(shipment)
    peak = max((int(item["weight"]) for item in components), default=1) or 1
    bars = "".join(
        '<div class="wb-comp-row">'
        f'<span class="wb-comp-label{"" if item["hit"] else " off"}">'
        f'{escape(FLAG_LABELS[str(item["key"])])}</span>'
        f'<div class="wb-track"><i class="wb-fill '
        f'{"bad" if item["hit"] else "muted"}" '
        f'style="width: {100.0 * int(item["points"]) / peak:.1f}%"></i></div>'
        f'<b class="wb-bar-value">+{item["points"]}</b></div>'
        for item in components
    )
    body = (
        f'<div class="wb-detail-grid">{grid}</div>'
        '<div class="wb-breakdown">'
        '<div class="wb-subhead">Priority breakdown</div>'
        f'<div class="wb-bars">{bars}</div>'
        '<p class="wb-detail-next">'
        f'Priority score <b>{shipment.priority_score}</b> across '
        f'{sum(1 for item in components if item["hit"])} active flags.</p>'
        "</div>"
    )
    return _drill_card(
        f"Drill-down · {shipment_id}",
        f"{shipment.cargo} · {shipment.priority_score} pts",
        body,
    )


def drilldown_html(
    ontology: Ontology,
    rows: list[dict[str, object]],
    unknown: list[dict[str, str]],
    selected: str = "auto (top priority)",
) -> str:
    chosen = selected
    if not chosen or chosen.startswith("auto"):
        chosen = ontology.top_priority_shipment or ""
    for item in unknown:
        if item["shipment_id"] == chosen:
            return _unknown_card(item)
    for row in rows:
        if str(row["shipment_id"]) == chosen:
            return _mapped_card(ontology, row)
    rows_sorted = sorted(rows, key=lambda row: str(row["shipment_id"]))
    if rows_sorted:
        return _mapped_card(ontology, rows_sorted[0])
    return _drill_card(
        "Drill-down", "no shipment", '<p class="wb-empty">No shortlisted shipment to show.</p>'
    )


def validation_card_html(report: dict[str, object] | None = None) -> str:
    data = report if report is not None else validation_report()
    checks = data["checks"]
    assert isinstance(checks, list)
    tone = {"ok": "good", "warn": "warn", "fail": "bad"}[str(data["status"])]
    rows = "".join(
        '<div class="wb-check-row">'
        f'<span class="wb-check-name">{escape(str(item["name"]))}</span>'
        f'<span class="wb-pill {item["status"]}">{escape(str(item["status"]))}</span>'
        f'<b class="wb-bar-value">{item["count"]}</b></div>'
        for item in checks
    )
    body = (
        f'<div class="wb-check-summary {tone}">'
        f'<span>Overall</span><b>{escape(str(data["status"]).upper())}</b>'
        f'<small>{data["failed"]} fail · {data["warned"]} warn</small></div>'
        f'<div class="wb-checks">{rows}</div>'
    )
    return (
        '<article class="wb-chart" data-card="validation">'
        '<header class="wb-head"><h3>Validation report</h3>'
        '<span class="wb-note">data quality checks</span></header>'
        f"{body}</article>"
    )


def schema_card_html(counts: dict[str, object] | None = None) -> str:
    data = counts if counts is not None else schema_counts()
    classes = [
        ("Hub", int(data["hub_rows"]), "hub_id, name, city, dwell_limit_hours"),
        ("Shipment", int(data["mapped"]), "hub, lane, cargo, status, priority"),
        ("UnknownHub", int(data["unknown"]), "shipment_id, raw_hub, cargo"),
        ("Lane", int(data["lanes"]), "origin_hub, dest_hub, allowed_hours"),
        ("CargoRule", int(data["cargo_rules"]), "cargo, allowed_hours"),
        ("ReeferRule", int(data["reefer_rules"]), "cargo, min_c, max_c"),
        ("CarbonBudget", int(data["carbon_rules"]), "cargo, max_kg_co2"),
        ("HubCapacity", int(data["capacity_rules"]), "hub_id, max_open"),
    ]
    rows = "".join(
        '<div class="wb-class-row">'
        f'<b>{escape(name)}</b><span>{escape(props)}</span>'
        f'<em>{count}</em></div>'
        for name, count, props in classes
    )
    return (
        '<article class="wb-chart" data-card="schema">'
        '<header class="wb-head"><h3>Ontology classes</h3>'
        f'<span class="wb-note">{len(classes)} classes · {int(data["mapped"])} mapped links</span></header>'
        f'<div class="wb-classes">{rows}</div></article>'
    )


def _lane_edges(ontology: Ontology) -> list[tuple[str, str]]:
    lanes: set[tuple[str, str]] = set()
    for shipment in ontology.shipments.values():
        origin, dest = shipment.origin_hub, shipment.dest_hub
        if origin and dest and origin != dest and origin in ontology.hubs and dest in ontology.hubs:
            lanes.add((origin, dest))
    return sorted(lanes)


def relationship_svg(ontology: Ontology, lanes: list[tuple[str, str]] | None = None) -> str:
    width, height = 760.0, 320.0
    hub_ids = sorted(ontology.hubs)
    hub_x = {
        hub_id: 150.0 + index * 230.0
        for index, hub_id in enumerate(hub_ids)
    } if len(hub_ids) <= 2 else {
        hub_id: 70.0 + index * (620.0 / max(len(hub_ids), 1))
        for index, hub_id in enumerate(hub_ids)
    }
    parts = [
        f'<svg class="wb-rel" viewBox="0 0 {width:.0f} {height:.0f}" '
        'role="img" aria-label="Hub and shipment relationship view">',
        '<defs><marker id="rel-arrow" markerWidth="8" markerHeight="8" '
        'refX="6" refY="3" orient="auto"><path d="M0,0 L6,3 L0,6 Z" '
        'fill="#94a3b8"/></marker></defs>',
    ]
    lane_pairs = _lane_edges(ontology) if lanes is None else lanes
    for origin, dest in lane_pairs:
        x1, x2 = hub_x.get(origin), hub_x.get(dest)
        if x1 is None or x2 is None:
            continue
        parts.append(
            f'<path d="M{x1 + 14:.1f},94 Q{(x1 + x2) / 2:.1f},130 {x2 - 14:.1f},94" '
            'fill="none" stroke="#94a3b8" stroke-width="1.4" '
            'stroke-dasharray="4 3" marker-end="url(#rel-arrow)"/>'
        )
        parts.append(
            f'<text x="{(x1 + x2) / 2:.1f}" y="128" text-anchor="middle" '
            'class="wb-rel-note">lane</text>'
        )
    for hub_id in hub_ids:
        hub = ontology.hubs[hub_id]
        cx = hub_x[hub_id]
        mapped = sum(1 for ship in ontology.shipments.values() if ship.hub_id == hub_id)
        tone = "bad" if hub_id in ontology.congested_hubs else "ok"
        parts.append(
            '<g><title>'
            f'{escape(hub.hub_id)} · {escape(hub.name)} · {mapped} mapped · '
            f'{escape(hub.city)}</title>'
            f'<rect class="wb-rel-hub {tone}" x="{cx - 68:.1f}" y="46" width="136" '
            'height="48" rx="9"/>'
            f'<text x="{cx:.1f}" y="65" text-anchor="middle" class="wb-rel-hub-id">'
            f'{escape(hub.hub_id)}</text>'
            f'<text x="{cx:.1f}" y="81" text-anchor="middle" class="wb-rel-hub-sub">'
            f'{escape(hub.city)} · {mapped} mapped</text></g>'
        )
    shipment_ids = sorted(ontology.shipments)
    slot = 700.0 / max(len(shipment_ids) + len(ontology.unknown_hubs), 1)
    y = 232.0
    for index, shipment_id in enumerate(shipment_ids):
        ship = ontology.shipments[shipment_id]
        cx = 30.0 + slot * (index + 0.5)
        hub_cx = hub_x.get(ship.hub_id, cx)
        status = "delayed" if ship.status == "delayed" else "on_time"
        edge_color = "#b91c1c" if status == "delayed" else "#0f766e"
        parts.append(
            f'<line x1="{cx:.1f}" y1="{y - 18:.1f}" x2="{hub_cx:.1f}" y2="96" '
            f'stroke="{edge_color}" stroke-width="1.6" stroke-opacity="0.62"/>'
        )
        parts.append(
            '<g><title>'
            f'{escape(shipment_id)} · {escape(ship.cargo)} · {escape(status)} · '
            f'priority {ship.priority_score}</title>'
            f'<rect class="wb-rel-ship {status}" x="{cx - 40:.1f}" y="{y - 18:.1f}" '
            'width="80" height="30" rx="7"/>'
            f'<text x="{cx:.1f}" y="{y - 1:.1f}" text-anchor="middle" '
            f'class="wb-rel-ship-id">{escape(shipment_id)}</text></g>'
        )
    offset = len(shipment_ids)
    for index, item in enumerate(sorted(ontology.unknown_hubs, key=lambda row: row.shipment_id)):
        cx = 30.0 + slot * (offset + index + 0.5)
        parts.append(
            '<g><title>'
            f'{escape(item.shipment_id)} · raw {escape(item.raw_hub)} · quarantined</title>'
            f'<rect class="wb-rel-ship unknown" x="{cx - 44:.1f}" y="{y - 22:.1f}" '
            'width="88" height="38" rx="7"/>'
            f'<text x="{cx:.1f}" y="{y - 6:.1f}" text-anchor="middle" '
            f'class="wb-rel-ship-id">{escape(item.shipment_id)}</text>'
            f'<text x="{cx:.1f}" y="{y + 9:.1f}" text-anchor="middle" '
            f'class="wb-rel-note">raw {escape(item.raw_hub)}</text></g>'
        )
    legend_y = 298.0
    parts.append(
        f'<g><rect x="30" y="{legend_y - 12:.1f}" width="14" height="10" rx="3" '
        'class="wb-rel-ship on_time"/>'
        f'<text x="50" y="{legend_y - 3:.1f}" class="wb-rel-note">on time</text>'
        f'<rect x="116" y="{legend_y - 12:.1f}" width="14" height="10" rx="3" '
        'class="wb-rel-ship delayed"/>'
        f'<text x="136" y="{legend_y - 3:.1f}" class="wb-rel-note">delayed</text>'
        f'<rect x="196" y="{legend_y - 12:.1f}" width="14" height="10" rx="3" '
        'class="wb-rel-ship unknown"/>'
        f'<text x="216" y="{legend_y - 3:.1f}" class="wb-rel-note">quarantined</text>'
        f'<rect x="300" y="{legend_y - 12:.1f}" width="14" height="10" rx="3" '
        'class="wb-rel-hub bad"/>'
        f'<text x="320" y="{legend_y - 3:.1f}" class="wb-rel-note">congested hub</text>'
        f'<rect x="418" y="{legend_y - 12:.1f}" width="14" height="10" rx="3" '
        'class="wb-rel-hub ok"/>'
        f'<text x="438" y="{legend_y - 3:.1f}" class="wb-rel-note">hub on map</text>'
        "</g>"
    )
    parts.append("</svg>")
    return "".join(parts)


def relationship_card_html(ontology: Ontology | None = None) -> str:
    from ontology_pipeline_ops.loop import run_pipeline

    data = ontology if ontology is not None else run_pipeline()
    mapped = len(data.shipments)
    unknown = len(data.unknown_hubs)
    note = f"{len(data.hubs)} hubs · {mapped} linked · {unknown} quarantine"
    return (
        '<article class="wb-chart wb-rel-card" data-card="relationships">'
        '<header class="wb-head"><h3>Relationship view</h3>'
        f'<span class="wb-note">{escape(note)}</span></header>'
        f"{relationship_svg(data)}</article>"
    )
