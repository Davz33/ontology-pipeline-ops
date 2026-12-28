"""Reactive chart markup for the Shiny control tower."""

from __future__ import annotations

from html import escape

FLAG_DEFS: tuple[tuple[str, str, str], ...] = (
    ("late", "Late ETA", "bad"),
    ("sla", "Lane SLA", "warn"),
    ("cargo_sla", "Cargo SLA", "warn"),
    ("over_dwell", "Over dwell", "warn"),
    ("missing_hop", "Missing hop", "bad"),
    ("congested", "Congested", "bad"),
    ("reefer", "Reefer", "accent"),
    ("carbon", "Carbon", "alt"),
)

STATUS_COLORS = {
    "on_time": "#5ed3c6",
    "delayed": "#ff6b57",
    "unknown": "#d9a441",
}


def _flag_hit(row: dict[str, object], key: str) -> bool:
    if key == "late":
        return float(row.get("hours_late") or 0) > 0
    value = row.get(key)
    if key in ("sla", "cargo_sla", "reefer", "carbon"):
        return value == "breach"
    return value == "yes"


def _hours_label(hours: float) -> str:
    if hours > 0:
        return f"+{hours:g}h"
    return f"{hours:g}h"


def flag_counts(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for key, label, tone in FLAG_DEFS:
        count = sum(1 for row in rows if _flag_hit(row, key))
        out.append({"key": key, "label": label, "count": count, "tone": tone})
    return out


def priority_series(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    ordered = sorted(
        rows,
        key=lambda row: (
            -int(row.get("priority_score") or 0),
            str(row.get("shipment_id", "")),
        ),
    )
    out: list[dict[str, object]] = []
    for row in ordered:
        score = int(row.get("priority_score") or 0)
        if score >= 80:
            tone = "bad"
        elif score >= 25:
            tone = "warn"
        else:
            tone = "good"
        out.append(
            {
                "shipment_id": str(row.get("shipment_id", "")),
                "city": str(row.get("city") or row.get("hub") or ""),
                "score": score,
                "tone": tone,
            }
        )
    return out


def delay_series(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    ordered = sorted(
        rows,
        key=lambda row: (
            -float(row.get("hours_late") or 0),
            str(row.get("shipment_id", "")),
        ),
    )
    return [
        {
            "shipment_id": str(row.get("shipment_id", "")),
            "hub": str(row.get("hub") or ""),
            "hours_late": float(row.get("hours_late") or 0),
            "tone": "bad" if float(row.get("hours_late") or 0) > 0 else "good",
        }
        for row in ordered
    ]


def status_parts(
    rows: list[dict[str, object]],
    unknown_count: int,
) -> dict[str, int]:
    delayed = sum(1 for row in rows if row.get("status") == "delayed")
    on_time = len(rows) - delayed
    unknown = max(int(unknown_count), 0)
    return {
        "on_time": on_time,
        "delayed": delayed,
        "unknown": unknown,
        "total": on_time + delayed + unknown,
    }


def view_kpis(
    rows: list[dict[str, object]],
    unknown_count: int,
    mapped_count: int | None = None,
) -> list[dict[str, object]]:
    counts = {item["key"]: int(item["count"]) for item in flag_counts(rows)}
    unknown = max(int(unknown_count), 0)
    mapped = len(rows) if mapped_count is None else int(mapped_count)
    return [
        {"label": "In view", "value": len(rows), "tone": "neutral", "note": "filtered"},
        {"label": "Mapped", "value": mapped, "tone": "neutral", "note": "on hub map"},
        {
            "label": "Late",
            "value": counts["late"],
            "tone": "bad" if counts["late"] else "good",
            "note": "eta slip",
        },
        {
            "label": "Lane SLA",
            "value": counts["sla"],
            "tone": "warn" if counts["sla"] else "good",
            "note": "over allowance",
        },
        {
            "label": "Cargo SLA",
            "value": counts["cargo_sla"],
            "tone": "warn" if counts["cargo_sla"] else "good",
            "note": "class rule",
        },
        {
            "label": "Over dwell",
            "value": counts["over_dwell"],
            "tone": "warn" if counts["over_dwell"] else "good",
            "note": "hub limit",
        },
        {
            "label": "Congested",
            "value": counts["congested"],
            "tone": "bad" if counts["congested"] else "good",
            "note": "over cap",
        },
        {
            "label": "Unknown hub",
            "value": unknown,
            "tone": "bad" if unknown else "good",
            "note": "quarantine",
        },
    ]


def _empty(message: str) -> str:
    return f'<p class="wb-empty">{escape(message)}</p>'


def _card(chart_key: str, title: str, note: str, body: str) -> str:
    note_html = f'<span class="wb-note">{escape(note)}</span>' if note else ""
    return (
        f'<article class="wb-chart" data-chart="{escape(chart_key)}">'
        f'<header class="wb-head"><h3>{escape(title)}</h3>{note_html}</header>'
        f"{body}</article>"
    )


def live_header_html(mapped: int, late: int, unknown: int, hubs: int) -> str:
    close = (
        f"Close: {mapped} mapped, {late} late, {unknown} unknown hub. "
        "Map the unknown hub before the run can exit 0."
    )
    register = (
        '<dl class="wb-hero-register">'
        f"<div><dt>Hubs wired</dt><dd>{hubs}</dd></div>"
        f"<div><dt>Late</dt><dd>{late}</dd></div>"
        f'<div class="{"bad" if unknown else ""}"><dt>Quarantine</dt><dd>{unknown}</dd></div>'
        "</dl>"
    )
    return (
        '<header class="wb-hero">'
        '<div class="wb-hero-top">'
        '<span class="wb-brand">Nordkai Logistics · Hamburg control tower</span>'
        f'<span class="wb-live"><i aria-hidden="true"></i>'
        f"Live workbench · {hubs} hubs wired</span>"
        "</div>"
        '<div class="wb-hero-body">'
        '<div class="wb-hero-copy">'
        "<h1>Nordkai Logistics — control tower</h1>"
        f'<p class="wb-close">{escape(close)}</p>'
        "</div>"
        f"{register}"
        "</div>"
        "</header>"
    )


def kpi_strip_html(
    rows: list[dict[str, object]],
    unknown_count: int,
    mapped_count: int | None = None,
) -> str:
    tiles = []
    for tile in view_kpis(rows, unknown_count, mapped_count):
        slug = str(tile["label"]).lower().replace(" ", "-")
        tone = str(tile["tone"])
        share = ""
        if slug == "late" and rows and int(tile["value"]) > 0:
            share = f"{tile['value']} of {len(rows)}"
        tiles.append(
            f'<div class="wb-tile {tone}" data-kpi="{escape(slug)}">'
            f'<span class="wb-tile-label">{escape(str(tile["label"]))}</span>'
            f'<span class="wb-tile-value">{tile["value"]}</span>'
            f'<span class="wb-tile-note">{escape(share or str(tile.get("note", "")))}</span>'
            "</div>"
        )
    return f'<section class="wb-kpis">{"".join(tiles)}</section>'


def priority_card_html(
    rows: list[dict[str, object]],
    limit: int = 6,
) -> str:
    series = priority_series(rows)
    if not series:
        return _card(
            "priority",
            "Priority queue",
            "weighted score",
            _empty("No mapped rows match this view."),
        )
    shown = series[:limit]
    hidden = len(series) - len(shown)
    peak = max((int(item["score"]) for item in shown), default=0) or 1
    bars = []
    for item in shown:
        width = 100.0 * int(item["score"]) / peak
        bars.append(
            '<div class="wb-bar-row">'
            '<span class="wb-bar-label">'
            f'<b>{escape(str(item["shipment_id"]))}</b>'
            f'<small>{escape(str(item["city"]))}</small>'
            "</span>"
            f'<div class="wb-track"><i class="wb-fill {item["tone"]}" '
            f'style="width: {width:.1f}%"></i></div>'
            f'<b class="wb-bar-value">{item["score"]}</b>'
            "</div>"
        )
    note = "weighted score" if hidden <= 0 else f"weighted score · +{hidden} more"
    return _card(
        "priority",
        "Priority queue",
        note,
        f'<div class="wb-bars">{"".join(bars)}</div>',
    )


def _delay_svg(series: list[dict[str, object]]) -> str:
    width, height = 360.0, 200.0
    baseline = 98.0
    amp = 52.0
    left, right = 52.0, 350.0
    max_abs = max((abs(float(item["hours_late"])) for item in series), default=0.0)
    scale = amp / max_abs if max_abs else 0.0
    parts = [
        f'<svg class="wb-svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        'role="img" aria-label="Delay hours by shipment">'
    ]
    for tick in (max_abs, -max_abs):
        if tick == 0:
            continue
        y = baseline - tick * scale
        parts.append(
            f'<line x1="{left:.1f}" y1="{y:.1f}" x2="{right:.1f}" '
            f'y2="{y:.1f}" class="wb-grid"/>'
        )
        parts.append(
            f'<text x="{left - 6:.1f}" y="{y + 3:.1f}" text-anchor="end" '
            f'class="wb-axis">{escape(_hours_label(tick))}</text>'
        )
    parts.append(
        f'<line x1="{left:.1f}" y1="{baseline:.1f}" x2="{right:.1f}" '
        f'y2="{baseline:.1f}" class="wb-zero"/>'
    )
    parts.append(
        f'<text x="{left - 6:.1f}" y="{baseline + 3:.1f}" text-anchor="end" '
        'class="wb-axis">0h</text>'
    )
    slot = (right - left) / max(len(series), 1)
    bar_w = min(38.0, slot * 0.58)
    for index, item in enumerate(series):
        hours = float(item["hours_late"])
        cx = left + slot * (index + 0.5)
        y_end = baseline - hours * scale
        top = min(baseline, y_end)
        bar_h = abs(y_end - baseline)
        title = (
            f'{item["shipment_id"]} · {item["hub"]} · {_hours_label(hours)}'
        )
        if bar_h < 1.0:
            parts.append(
                f"<g><title>{escape(title)}</title>"
                f'<rect x="{cx - bar_w / 2:.1f}" y="{baseline - 1.5:.1f}" '
                f'width="{bar_w:.1f}" height="3" rx="1" fill="#5d7b78"/></g>'
            )
            label_y = baseline - 8.0
        else:
            color = "#ff6b57" if hours > 0 else "#5ed3c6"
            parts.append(
                f"<g><title>{escape(title)}</title>"
                f'<rect x="{cx - bar_w / 2:.1f}" y="{top:.1f}" '
                f'width="{bar_w:.1f}" height="{bar_h:.1f}" rx="3" '
                f'fill="{color}"/></g>'
            )
            label_y = (top - 7.0) if hours > 0 else (y_end + 14.0)
        parts.append(
            f'<text x="{cx:.1f}" y="{label_y:.1f}" text-anchor="middle" '
            f'class="wb-value">{escape(_hours_label(hours))}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="184" text-anchor="middle" class="wb-cat">'
            f'{escape(str(item["shipment_id"]))}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def delay_card_html(
    rows: list[dict[str, object]],
    limit: int = 8,
) -> str:
    series = delay_series(rows)
    if not series:
        return _card(
            "delay",
            "Delay hours by shipment",
            "actual minus ETA",
            _empty("No mapped rows match this view."),
        )
    shown = series[:limit]
    hidden = len(series) - len(shown)
    note = "actual minus ETA" if hidden <= 0 else f"actual minus ETA · +{hidden} more"
    return _card("delay", "Delay hours by shipment", note, _delay_svg(shown))


def flags_card_html(rows: list[dict[str, object]]) -> str:
    if not rows:
        return _card(
            "flags",
            "Desk flags",
            "counts in view",
            _empty("No mapped rows match this view."),
        )
    counts = flag_counts(rows)
    peak = max((int(item["count"]) for item in counts), default=0) or 1
    bars = []
    for item in counts:
        width = 100.0 * int(item["count"]) / peak
        bars.append(
            '<div class="wb-bar-row">'
            f'<span class="wb-bar-label"><b>{escape(str(item["label"]))}</b></span>'
            f'<div class="wb-track"><i class="wb-fill {item["tone"]}" '
            f'style="width: {width:.1f}%"></i></div>'
            f'<b class="wb-bar-value">{item["count"]}</b>'
            "</div>"
        )
    row_word = "row" if len(rows) == 1 else "rows"
    return _card(
        "flags",
        "Desk flags",
        f"{len(rows)} {row_word} in view",
        f'<div class="wb-bars">{"".join(bars)}</div>',
    )


def _status_svg(parts: dict[str, int]) -> str:
    total = parts["total"]
    slices = (
        ("On time", parts["on_time"], STATUS_COLORS["on_time"]),
        ("Delayed", parts["delayed"], STATUS_COLORS["delayed"]),
        ("Quarantine", parts["unknown"], STATUS_COLORS["unknown"]),
    )
    rings = []
    if total > 0:
        offset = 25.0
        for _, value, color in slices:
            if value <= 0:
                continue
            pct = 100.0 * value / total
            rings.append(
                f'<circle cx="21" cy="21" r="15.915" fill="transparent" '
                f'stroke="{color}" stroke-width="4.2" '
                f'stroke-dasharray="{pct:.2f} {100.0 - pct:.2f}" '
                f'stroke-dashoffset="{offset:.2f}"></circle>'
            )
            offset -= pct
    return (
        '<svg class="wb-donut" viewBox="0 0 42 42" role="img" '
        f'aria-label="Status split, {total} in view">'
        '<circle cx="21" cy="21" r="15.915" fill="transparent" '
        'stroke="#16343a" stroke-width="4.2"></circle>'
        + "".join(rings)
        + f'<text x="21" y="22.2" text-anchor="middle" class="wb-donut-total">'
        f"{total}</text>"
        '<text x="21" y="27" text-anchor="middle" class="wb-donut-sub">'
        "in view</text></svg>"
    )


def status_card_html(
    rows: list[dict[str, object]],
    unknown_count: int,
) -> str:
    parts = status_parts(rows, unknown_count)
    legend = []
    for label, key in (
        ("On time", "on_time"),
        ("Delayed", "delayed"),
        ("Quarantine", "unknown"),
    ):
        legend.append(
            '<li><span><i class="wb-swatch" style="background:'
            f'{STATUS_COLORS[key]}"></i>{label}</span>'
            f'<b>{parts[key]}</b></li>'
        )
    return _card(
        "status",
        "Status split",
        "filtered + quarantine",
        '<div class="wb-donut-wrap">'
        f'{_status_svg(parts)}<ul class="wb-legend">{"".join(legend)}</ul>'
        "</div>",
    )


def charts_html(
    rows: list[dict[str, object]],
    unknown_count: int,
    hub: str = "all",
    flag: str = "all",
    total: int = 0,
) -> str:
    view = (
        '<div class="wb-view">'
        f'<span class="wb-view-chip">Hub <b>{escape(str(hub))}</b></span>'
        f'<span class="wb-view-chip">Flag <b>{escape(str(flag))}</b></span>'
        f'<span class="wb-view-count">{len(rows)} of {total} mapped rows in view</span>'
        "</div>"
    )
    cards = [
        priority_card_html(rows),
        delay_card_html(rows),
        flags_card_html(rows),
        status_card_html(rows, unknown_count),
    ]
    return view + f'<section class="wb-charts">{"".join(cards)}</section>'
