from __future__ import annotations

from html import escape
from pathlib import Path

from ontology_pipeline_ops.desk_charts import PALETTE, bars, chart_row, donut
from ontology_pipeline_ops.html_embed import fstring_css
from ontology_pipeline_ops.ontology import Ontology


def shipment_rows(ontology: Ontology) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for shipment in ontology.shipments.values():
        hub = ontology.hub_for(shipment.shipment_id)
        late = shipment.actual_hours - shipment.eta_hours
        rows.append(
            {
                "shipment_id": shipment.shipment_id,
                "hub_id": shipment.hub_id,
                "hub": hub.name,
                "city": hub.city,
                "cargo": shipment.cargo,
                "hours_late": late,
                "status": shipment.status,
                "sla": "breach" if shipment.sla_breach else "ok",
                "hops": shipment.hop_count,
                "missing_hop": "yes" if shipment.missing_hop else "no",
                "dwell_hours": shipment.dwell_hours,
                "over_dwell": "yes" if shipment.over_dwell else "no",
                "cargo_sla": "breach" if shipment.cargo_sla_breach else "ok",
                "congested": "yes" if shipment.congested else "no",
                "origin_hub": shipment.origin_hub,
                "dest_hub": shipment.dest_hub,
                "lane_util_pct": shipment.lane_util_pct,
                "priority_score": shipment.priority_score,
                "reefer": "breach" if shipment.reefer_breach else "ok",
                "carbon": "breach" if shipment.carbon_breach else "ok",
            }
        )
    return rows


def quarantine_lines(ontology: Ontology) -> list[str]:
    return [
        f"quarantine {item.shipment_id} raw={item.raw_hub}"
        for item in ontology.unknown_hubs
    ]


def format_line(row: dict[str, object]) -> str:
    return (
        f"{row['shipment_id']}  {row['hub']}  {row['cargo']}  "
        f"{row['status']}  late={row['hours_late']}h  sla={row['sla']}  "
        f"hops={row['hops']}  missing_hop={row['missing_hop']}  "
        f"dwell={row['dwell_hours']}h  over_dwell={row['over_dwell']}  "
        f"cargo_sla={row.get('cargo_sla', 'ok')}  "
        f"congested={row.get('congested', 'no')}  "
        f"lane_util={_lane_util_label(row)}  "
        f"priority={row.get('priority_score', 0)}  "
        f"reefer={row.get('reefer', 'ok')}  "
        f"carbon={row.get('carbon', 'ok')}"
    )


def _lane_util_label(row: dict[str, object]) -> str:
    pct = row.get("lane_util_pct")
    if pct is None:
        return "n/a"
    return f"{pct}%"


def _kpi_tile(label: str, value: int, tone: str) -> str:
    return (
        f"<div class='tile {tone}'>"
        f"<span class='label'>{escape(label)}</span>"
        f"<span class='value'>{value}</span>"
        "</div>"
    )


def _chip(label: str, kind: str) -> str:
    return f"<span class='pill {kind}'>{escape(label)}</span>"


def _flag_chip(value: str, hot: str, ok_kind: str = "ok") -> str:
    if value == hot:
        kind = "bad" if hot in ("yes", "delayed") else "warn"
        return _chip(value, kind)
    return _chip(value, ok_kind)


def operator_close_html(
    rows: list[dict[str, object]],
    unknown: list[dict[str, str]],
    congested_hubs: list[str],
) -> str:
    delayed = sum(1 for row in rows if row["status"] == "delayed")
    top = "none"
    if rows:
        top_row = max(rows, key=lambda row: int(row.get("priority_score") or 0))
        top = str(top_row.get("shipment_id", "none"))
    if unknown:
        raw = ", ".join(
            f"{item['shipment_id']} raw={item['raw_hub']}" for item in unknown
        )
        verdict = (
            f"Close failed. {len(unknown)} unknown hub, {delayed} delayed, "
            f"{len(congested_hubs)} congested hub(s)."
        )
        next_line = (
            f"A human should map {raw}. Top priority mapped shipment: {top}. "
            "demo exits 1 while an unknown hub remains."
        )
        tone = "needs-human"
    elif delayed or congested_hubs:
        verdict = f"{delayed} delayed, {len(congested_hubs)} congested. Top priority {top}."
        next_line = "Next: the desk works the flagged mapped rows."
        tone = "needs-human"
    elif not rows:
        verdict = "No mapped shipments in this run."
        next_line = "Next: load fixtures/sources/shipments.csv and run demo."
        tone = "needs-human"
    else:
        verdict = f"All {len(rows)} mapped shipments are on the desk with no unknown hub."
        next_line = "Next: file the mapped list."
        tone = ""
    return (
        f'<section class="operator-close {tone}">'
        "<h2>Operator close</h2>"
        f'<p class="verdict">{escape(verdict)}</p>'
        f'<p class="next">{escape(next_line)}</p>'
        "</section>"
    )


def render_html(
    rows: list[dict[str, object]],
    unknown: list[dict[str, str]] | None = None,
    congested_hubs: list[str] | None = None,
) -> str:
    body = []
    for row in rows:
        status = str(row["status"])
        css = "delayed" if status == "delayed" else "ontime"
        sla = str(row.get("sla", "ok"))
        cargo_sla = str(row.get("cargo_sla", "ok"))
        congested = str(row.get("congested", "no"))
        reefer = str(row.get("reefer", "ok"))
        carbon = str(row.get("carbon", "ok"))
        missing = str(row.get("missing_hop", "no"))
        over = str(row.get("over_dwell", "no"))
        lane_util = _lane_util_label(row)
        status_chip = _chip(status, "bad" if status == "delayed" else "ok")
        body.append(
            "<tr class='{css}'>"
            "<td>{sid}</td><td class='wrap'>{hub}</td><td>{city}</td>"
            "<td class='wrap'>{cargo}</td><td>{late}</td><td class='status'>{status}</td>"
            "<td>{sla}</td>"
            "<td>{hops}</td><td>{missing}</td><td>{dwell}</td><td>{over}</td>"
            "<td>{cargo_sla}</td>"
            "<td>{congested}</td>"
            "<td>{lane_util}</td><td>{priority}</td>"
            "<td>{reefer}</td><td>{carbon}</td>"
            "</tr>".format(
                css=css,
                sid=escape(str(row["shipment_id"])),
                hub=escape(str(row["hub"])),
                city=escape(str(row["city"])),
                cargo=escape(str(row["cargo"])),
                late=escape(str(row["hours_late"])),
                status=status_chip,
                sla=_flag_chip(sla, "breach"),
                hops=escape(str(row.get("hops", 1))),
                missing=_flag_chip(missing, "yes"),
                dwell=escape(str(row.get("dwell_hours", 0))),
                over=_flag_chip(over, "yes"),
                cargo_sla=_flag_chip(cargo_sla, "breach"),
                congested=_flag_chip(congested, "yes"),
                lane_util=escape(lane_util),
                priority=escape(str(row.get("priority_score", 0))),
                reefer=_flag_chip(reefer, "breach"),
                carbon=_flag_chip(carbon, "breach"),
            )
        )
    delayed = sum(1 for row in rows if row["status"] == "delayed")
    on_time = len(rows) - delayed
    unknown = unknown or []
    sla_n = sum(1 for row in rows if row.get("sla") == "breach")
    cargo_n = sum(1 for row in rows if row.get("cargo_sla") == "breach")
    miss_n = sum(1 for row in rows if row.get("missing_hop") == "yes")
    over_n = sum(1 for row in rows if row.get("over_dwell") == "yes")
    reefer_n = sum(1 for row in rows if row.get("reefer") == "breach")
    carbon_n = sum(1 for row in rows if row.get("carbon") == "breach")
    if congested_hubs is None:
        congested_hubs = sorted(
            {
                str(row.get("hub_id", ""))
                for row in rows
                if row.get("congested") == "yes" and row.get("hub_id")
            }
        )
    cong_n = len(congested_hubs)
    ingested = on_time + delayed + len(unknown)
    tiles = "".join(
        [
            _kpi_tile("Ingested", ingested, "neutral"),
            _kpi_tile("Delayed", delayed, "bad" if delayed else "good"),
            _kpi_tile("Unknown hub", len(unknown), "bad" if unknown else "good"),
            _kpi_tile("Lane breach", sla_n, "warn" if sla_n else "good"),
            _kpi_tile("Cargo breach", cargo_n, "warn" if cargo_n else "good"),
            _kpi_tile("Congested hubs", cong_n, "bad" if cong_n else "good"),
            _kpi_tile("Reefer breach", reefer_n, "warn" if reefer_n else "good"),
            _kpi_tile("Carbon breach", carbon_n, "warn" if carbon_n else "good"),
        ]
    )
    qbody = []
    for item in unknown:
        qbody.append(
            "<tr class='quarantine'><td>{sid}</td><td>{raw}</td><td>{cargo}</td></tr>".format(
                sid=escape(item["shipment_id"]),
                raw=escape(item["raw_hub"]),
                cargo=escape(item.get("cargo", "")),
            )
        )
    if qbody:
        qtable = (
            "<section class='card'>"
            "<h2>Unknown hub quarantine</h2>"
            "<table><thead><tr><th>Shipment</th><th>Raw hub</th><th>Cargo</th></tr></thead>"
            f"<tbody>{''.join(qbody)}</tbody></table>"
            "</section>"
        )
    else:
        qtable = (
            "<section class='card'>"
            "<h2>Unknown hub quarantine</h2>"
            "<p class='empty-state'>Every shipment hub is on the map.</p>"
            "</section>"
        )
    mapped_body = "".join(body) or (
        "<tr><td colspan='17' class='empty-state'>"
        "No mapped shipments. Unknown hubs stay in quarantine above."
        "</td></tr>"
    )
    cong_note = (
        "Congested hubs: " + ", ".join(escape(hub) for hub in congested_hubs)
        if congested_hubs
        else "Congested hubs: none"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Nordkai operator report</title>
  <style>
{fstring_css()}
  </style>
</head>
<body>
  <div class="shell">
  <header class="topbar">
    <div>
      <div class="brand">Nordkai Logistics · Hamburg desk</div>
      <h1>Nordkai Logistics — Hamburg desk</h1>
      <p class="lead">Fictional shipments. Delay is actual hours minus ETA hours &gt; 0. Lane SLA, cargo-class SLA, and hub congestion are separate flags.</p>
    </div>
  </header>
  {operator_close_html(rows, unknown, congested_hubs)}
  <div class="kpis">{tiles}</div>
  {chart_row(
      donut("Mapped status", [
          ("On time", on_time, PALETTE["ok"]),
          ("Delayed", delayed, PALETTE["bad"]),
          ("Unknown hub", len(unknown), PALETTE["warn"]),
      ]),
      bars("Desk flags", [
          ("Lane breach", sla_n, PALETTE["warn"]),
          ("Cargo breach", cargo_n, PALETTE["warn"]),
          ("Missing hop", miss_n, PALETTE["bad"]),
          ("Over dwell", over_n, PALETTE["bad"]),
          ("Reefer", reefer_n, PALETTE["accent"]),
          ("Carbon", carbon_n, PALETTE["alt"]),
      ]),
  )}
  {qtable}
  <section class="card">
    <h2>Mapped shipments</h2>
    <div class="table-scroll">
    <table>
      <thead>
        <tr><th>Shipment</th><th>Hub</th><th>City</th><th>Cargo</th><th>Hours late</th><th>Status</th><th>Lane SLA</th><th>Hops</th><th>Missing hop</th><th>Dwell hours</th><th>Over dwell</th><th>Cargo SLA</th><th>Congested</th><th>Lane util</th><th>Priority</th><th>Reefer</th><th>Carbon</th></tr>
      </thead>
      <tbody>
        {mapped_body}
      </tbody>
    </table>
    </div>
    <p class="note">Mapped: {on_time + delayed}. On time: {on_time}. Missing hop: {miss_n}. Over dwell: {over_n}. {cong_note}.</p>
  </section>
  </div>
</body>
</html>
"""


def write_html(
    rows: list[dict[str, object]],
    path: Path,
    unknown: list[dict[str, str]] | None = None,
    congested_hubs: list[str] | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(rows, unknown, congested_hubs), encoding="utf-8")
    return path
