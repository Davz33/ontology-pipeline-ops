"""Logistics workbench helpers over the shipment ontology."""

from __future__ import annotations

import csv
import io

from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.report import shipment_rows


def pipeline_rows() -> list[dict[str, object]]:
    return shipment_rows(run_pipeline())


def unknown_hubs() -> list[dict[str, str]]:
    ontology = run_pipeline()
    return [
        {
            "shipment_id": item.shipment_id,
            "raw_hub": item.raw_hub,
            "cargo": item.cargo,
        }
        for item in ontology.unknown_hubs
    ]


def filter_rows(
    rows: list[dict[str, object]],
    hub: str = "all",
    flag: str = "all",
) -> list[dict[str, object]]:
    out = rows
    if hub and hub != "all":
        out = [row for row in out if str(row.get("hub_id")) == hub or str(row.get("hub")) == hub]
    if flag == "late":
        out = [row for row in out if float(row.get("hours_late") or 0) > 0]
    elif flag == "sla":
        out = [row for row in out if row.get("sla") == "breach"]
    elif flag == "congested":
        out = [row for row in out if row.get("congested") == "yes"]
    return out


def hub_choices(rows: list[dict[str, object]] | None = None) -> list[str]:
    data = rows if rows is not None else pipeline_rows()
    return sorted({str(row.get("hub_id")) for row in data if row.get("hub_id")})


def rows_to_csv(rows: list[dict[str, object]]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()
