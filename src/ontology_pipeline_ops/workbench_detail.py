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


def _flag(label: str, value: str, tone: str) -> str:
    return (
        f'<div class="wb-flag {tone}"><span>{escape(label)}</span>'
        f"<b>{escape(value)}</b></div>"
    )


def _route_bar(shipment: Shipment, hub) -> str:
    """Origin, via, destination nodes in one scan line."""
    via = shipment.via_hub.strip()
    nodes = [f'<span class="wb-route-node">{escape(shipment.origin_hub or "—")}</span>']
    if via:
        nodes.append("<i>→</i>")
        if via not in ("", "—"):
            via_cls = "wb-route-node via"
            nodes.append(f'<span class="{via_cls}">{escape(via)}</span>')
            nodes.append("<i>→</i>")
    nodes.append(f'<span class="wb-route-node">{escape(shipment.dest_hub or "—")}</span>')
    meta = (
        f"hub {escape(hub.hub_id)} · {shipment.hop_count} hop"
        f"{'s' if shipment.hop_count != 1 else ''} · "
        f"dwell {shipment.dwell_hours}h / {hub.dwell_limit_hours}h"
    )
    return (
        f'<div class="wb-route">{"".join(nodes)}'
        f'<span class="wb-route-meta">{meta}</span></div>'
    )


def _mapped_card(ontology: Ontology, row: dict[str, object]) -> str:
    shipment_id = str(row["shipment_id"])
    shipment: Shipment = ontology.shipments[shipment_id]
    hub = ontology.hubs[shipment.hub_id]
    model = ontology.hubs.get(shipment.via_hub.strip()) if shipment.via_hub.strip() else None
    via_label = shipment.via_hub.strip() or "none"
    if shipment.via_hub.strip() and model is None:
        via_label = f"{shipment.via_hub.strip()} (missing)"
    components = shipment_components(shipment)
    active = sum(1 for item in components if item["hit"])
    score_tone = "bad" if shipment.priority_score >= 80 else "warn" if shipment.priority_score >= 25 else ""
    late = shipment.actual_hours - shipment.eta_hours
    late_tone = "bad" if shipment.status == "delayed" else ""
    flags = [
        _flag("Late ETA", f"{late:+d}h" if late else "0h", late_tone),
        _flag("Lane SLA", "breach" if shipment.sla_breach else "ok", "warn" if shipment.sla_breach else ""),
        _flag("Cargo SLA", "breach" if shipment.cargo_sla_breach else "ok", "warn" if shipment.cargo_sla_breach else ""),
        _flag("Dwell", f"{shipment.dwell_hours}h / {hub.dwell_limit_hours}h", "warn" if shipment.over_dwell else ""),
        _flag("Missing hop", "yes" if shipment.missing_hop else "no", "bad" if shipment.missing_hop else ""),
        _flag("Congested", "yes" if shipment.congested else "no", "bad" if shipment.congested else ""),
        _flag("Reefer", "breach" if shipment.reefer_breach else "ok", "warn" if shipment.reefer_breach else ""),
        _flag("Carbon", "breach" if shipment.carbon_breach else "ok", "warn" if shipment.carbon_breach else ""),
    ]
    record = "".join(
        f'<div><span>{escape(label)}</span><b>{escape(value)}</b></div>'
        for label, value in (
            ("Hub", f"{hub.hub_id} · {hub.name}"),
            ("City", hub.city),
            ("Via hub", via_label),
            ("Lane util", "n/a" if shipment.lane_util_pct is None else f"{shipment.lane_util_pct}%"),
        )
    )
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
        '<div class="wb-drill-hero">'
        '<div class="wb-drill-id">'
        "<span>shipment</span>"
        f"<b>{escape(shipment_id)}</b>"
        f"<small>{escape(shipment.cargo)} · {escape(hub.city)}</small>"
        "</div>"
        f'<div class="wb-score-badge {score_tone}">'
        f'<b>{shipment.priority_score}</b><span>pts · {active} flags</span></div>'
        "</div>"
        f"{_route_bar(shipment, hub)}"
        f'<div class="wb-flag-grid">{"".join(flags)}</div>'
        f'<div class="wb-detail-grid">{record}</div>'
        '<div class="wb-breakdown">'
        '<div class="wb-subhead">Priority breakdown</div>'
        f'<div class="wb-bars">{bars}</div>'
        '<p class="wb-detail-next">'
        f'Priority score <b>{shipment.priority_score}</b> across '
        f'{active} active flags.</p>'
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
        ("entity", "Hub", int(data["hub_rows"]), "hub_id, name, city, dwell_limit_hours"),
        ("entity", "Shipment", int(data["mapped"]), "hub, lane, cargo, status, priority"),
        ("entity", "UnknownHub", int(data["unknown"]), "shipment_id, raw_hub, cargo"),
        ("rule", "Lane", int(data["lanes"]), "origin_hub, dest_hub, allowed_hours"),
        ("rule", "CargoRule", int(data["cargo_rules"]), "cargo, allowed_hours"),
        ("rule", "ReeferRule", int(data["reefer_rules"]), "cargo, min_c, max_c"),
        ("rule", "CarbonBudget", int(data["carbon_rules"]), "cargo, max_kg_co2"),
        ("rule", "HubCapacity", int(data["capacity_rules"]), "hub_id, max_open"),
    ]
    columns: dict[str, list[str]] = {"entity": [], "rule": []}
    for kind, name, count, props in classes:
        columns[kind].append(
            f'<div class="wb-class-row" data-kind="{kind}">'
            f'<b>{escape(name)}</b><span>{escape(props)}</span>'
            f"<em>{count}</em></div>"
        )
    blocks = (
        ("Entities", columns["entity"]),
        ("Rule tables", columns["rule"]),
    )
    body = "".join(
        '<div class="wb-class-col">'
        f'<div class="wb-class-group">{label}</div>'
        f'{"".join(rows)}</div>'
        for label, rows in blocks
    )
    return (
        '<article class="wb-chart" data-card="schema">'
        '<header class="wb-head"><h3>Ontology classes</h3>'
        f'<span class="wb-note">{len(classes)} classes · {int(data["mapped"])} mapped links</span></header>'
        f'<div class="wb-class-columns">{body}</div></article>'
    )


def _lane_edges(ontology: Ontology) -> list[tuple[str, str]]:
    lanes: set[tuple[str, str]] = set()
    for shipment in ontology.shipments.values():
        origin, dest = shipment.origin_hub, shipment.dest_hub
        if origin and dest and origin != dest and origin in ontology.hubs and dest in ontology.hubs:
            lanes.add((origin, dest))
    return sorted(lanes)


def _hub_columns(ontology: Ontology, width: float, left: float, plot_w: float) -> dict[str, float]:
    hub_ids = sorted(ontology.hubs)
    if not hub_ids:
        return {}
    if len(hub_ids) == 1:
        return {hub_ids[0]: left + plot_w / 2}
    gap = plot_w / len(hub_ids)
    return {hub_id: left + gap * (index + 0.5) for index, hub_id in enumerate(hub_ids)}


def relationship_svg(ontology: Ontology, lanes: list[tuple[str, str]] | None = None) -> str:
    width = 760.0
    unknown = sorted(ontology.unknown_hubs, key=lambda row: row.shipment_id)
    dock_w = 116.0
    left = 24.0
    right = 24.0 + (dock_w + 14.0 if unknown else 0.0)
    plot_w = width - left - right
    hub_x = _hub_columns(ontology, width, left, plot_w)
    by_hub = {
        hub_id: sorted(
            sid for sid, ship in ontology.shipments.items() if ship.hub_id == hub_id
        )
        for hub_id in sorted(ontology.hubs)
    }
    rows = max((len(ids) for ids in by_hub.values()), default=0)
    hub_y = 70.0
    first_ship_y = 168.0
    step_y = 44.0
    legend_y = first_ship_y + max(rows - 1, 0) * step_y + 60.0
    height = legend_y + 20.0
    parts = [
        f'<svg class="wb-rel" viewBox="0 0 {width:.0f} {height:.0f}" '
        'role="img" aria-label="Hub and shipment relationship view">',
        '<defs><marker id="rel-arrow" markerWidth="8" markerHeight="8" '
        'refX="6" refY="3" orient="auto"><path d="M0,0 L6,3 L0,6 Z" '
        'fill="#7d9a97"/></marker></defs>',
    ]
    # Lane arcs ride above the hub spine so shipment drops stay clean below.
    lane_pairs = _lane_edges(ontology) if lanes is None else lanes
    for origin, dest in lane_pairs:
        x1, x2 = hub_x.get(origin), hub_x.get(dest)
        if x1 is None or x2 is None:
            continue
        start_x = x1 + 68.0 if x2 > x1 else x1 - 68.0
        end_x = x2 - 68.0 if x2 > x1 else x2 + 68.0
        mid = (start_x + end_x) / 2
        parts.append(
            f'<path class="wb-rel-arc" d="M{start_x:.1f},{hub_y - 12:.1f} '
            f'Q{mid:.1f},{hub_y - 54:.1f} {end_x:.1f},{hub_y - 12:.1f}" '
            'marker-end="url(#rel-arrow)"/>'
        )
        label = "lane" if len(lane_pairs) == 1 else f"{origin[-3:]}→{dest[-3:]} lane"
        parts.append(
            f'<text x="{mid:.1f}" y="{hub_y - 44:.1f}" text-anchor="middle" '
            f'class="wb-rel-note">{escape(label)}</text>'
        )
    for hub_id in sorted(ontology.hubs):
        hub = ontology.hubs[hub_id]
        cx = hub_x[hub_id]
        mapped = sum(1 for ship in ontology.shipments.values() if ship.hub_id == hub_id)
        tone = "bad" if hub_id in ontology.congested_hubs else "ok"
        parts.append(
            '<g><title>'
            f'{escape(hub.hub_id)} · {escape(hub.name)} · {mapped} mapped · '
            f'{escape(hub.city)}</title>'
            f'<rect class="wb-rel-hub {tone}" x="{cx - 68:.1f}" y="{hub_y - 26:.1f}" '
            'width="136" height="50" rx="3"/>'
            f'<text x="{cx:.1f}" y="{hub_y - 6:.1f}" text-anchor="middle" '
            f'class="wb-rel-hub-id">{escape(hub.hub_id)}</text>'
            f'<text x="{cx:.1f}" y="{hub_y + 11:.1f}" text-anchor="middle" '
            f'class="wb-rel-hub-sub">{escape(hub.city)} · {mapped} mapped</text></g>'
        )
        ids = by_hub.get(hub_id, [])
        if ids:
            last_y = first_ship_y + (len(ids) - 1) * step_y
            parts.append(
                f'<line class="wb-rel-spine" x1="{cx:.1f}" y1="{hub_y + 26:.1f}" '
                f'x2="{cx:.1f}" y2="{last_y - 17:.1f}"/>'
            )
        for index, shipment_id in enumerate(ids):
            ship = ontology.shipments[shipment_id]
            cy = first_ship_y + index * step_y
            status = "delayed" if ship.status == "delayed" else "on_time"
            parts.append(
                f'<line class="wb-rel-link {status}" x1="{cx:.1f}" y1="{hub_y + 26:.1f}" '
                f'x2="{cx:.1f}" y2="{cy - 17:.1f}"/>'
            )
            cargo = ship.cargo if len(ship.cargo) <= 18 else ship.cargo[:17] + "…"
            parts.append(
                '<g><title>'
                f'{escape(shipment_id)} · {escape(ship.cargo)} · {escape(status)} · '
                f'priority {ship.priority_score}</title>'
                f'<rect class="wb-rel-ship {status}" x="{cx - 56:.1f}" y="{cy - 17:.1f}" '
                'width="112" height="36" rx="3"/>'
                f'<text x="{cx:.1f}" y="{cy - 3:.1f}" text-anchor="middle" '
                f'class="wb-rel-ship-id">{escape(shipment_id)}</text>'
                f'<text x="{cx:.1f}" y="{cy + 10:.1f}" text-anchor="middle" '
                f'class="wb-rel-cargo">{escape(cargo)} · {ship.priority_score}</text></g>'
            )
    if unknown:
        dock_x = left + plot_w + 12.0
        dock_h = legend_y - 54.0
        parts.append(
            f'<rect class="wb-rel-dock" x="{dock_x:.1f}" y="36" width="{dock_w:.1f}" '
            f'height="{dock_h:.1f}" rx="3"/>'
        )
        parts.append(
            f'<text x="{dock_x + dock_w / 2:.1f}" y="54" text-anchor="middle" '
            'class="wb-rel-note">quarantine</text>'
        )
        dx = dock_x + dock_w / 2
        for index, item in enumerate(unknown):
            cy = 94.0 + index * 46.0
            parts.append(
                '<g><title>'
                f'{escape(item.shipment_id)} · raw {escape(item.raw_hub)} · quarantined</title>'
                f'<line class="wb-rel-link quarantine" x1="{dx:.1f}" y1="62" '
                f'x2="{dx:.1f}" y2="{cy - 20:.1f}"/>'
                f'<rect class="wb-rel-ship unknown" x="{dx - 48:.1f}" y="{cy - 20:.1f}" '
                'width="96" height="40" rx="3"/>'
                f'<text x="{dx:.1f}" y="{cy - 5:.1f}" text-anchor="middle" '
                f'class="wb-rel-ship-id">{escape(item.shipment_id)}</text>'
                f'<text x="{dx:.1f}" y="{cy + 8:.1f}" text-anchor="middle" '
                f'class="wb-rel-note">raw {escape(item.raw_hub)}</text></g>'
            )
    parts.extend(
        [
            f'<g transform="translate(24, {legend_y - 10:.1f})">',
            '<rect x="0" y="0" width="14" height="10" rx="2" class="wb-rel-ship on_time"/>',
            '<text x="20" y="9" class="wb-rel-note">on time</text>',
            '<rect x="86" y="0" width="14" height="10" rx="2" class="wb-rel-ship delayed"/>',
            '<text x="106" y="9" class="wb-rel-note">delayed</text>',
            '<rect x="172" y="0" width="14" height="10" rx="2" class="wb-rel-ship unknown"/>',
            '<text x="192" y="9" class="wb-rel-note">quarantined</text>',
            '<rect x="282" y="0" width="14" height="10" rx="2" class="wb-rel-hub bad"/>',
            '<text x="302" y="9" class="wb-rel-note">congested hub</text>',
            '<rect x="400" y="0" width="14" height="10" rx="2" class="wb-rel-hub ok"/>',
            '<text x="420" y="9" class="wb-rel-note">hub on map</text>',
            '<line x1="510" y1="5" x2="536" y2="5" class="wb-rel-spine"/>',
            '<text x="542" y="9" class="wb-rel-note">shipment link</text>',
            "</g>",
        ]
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
        f'<div class="wb-rel-plate">{relationship_svg(data)}</div>'
        '<p class="wb-rel-hint">Swipe the plate sideways for the quarantine dock.</p>'
        "</article>"
    )
