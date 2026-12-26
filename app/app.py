from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd
from shiny import reactive, render
from shiny.express import input, ui

from ontology_pipeline_ops.dashboard_theme import DASHBOARD_CSS
from ontology_pipeline_ops.export_rdf import render_jsonld, render_turtle
from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.workbench import (
    filter_rows,
    hub_choices,
    pipeline_rows,
    rows_to_csv,
    unknown_hubs,
)
from ontology_pipeline_ops.workbench_charts import (
    charts_html,
    kpi_strip_html,
    live_header_html,
)
from ontology_pipeline_ops.workbench_detail import (
    drilldown_html,
    relationship_card_html,
    schema_card_html,
    search_rows,
    shipment_choice_ids,
    validation_card_html,
)

ui.page_opts(title="Nordkai logistics workbench", fillable=False)
ui.tags.style(DASHBOARD_CSS)
ui.tags.style(".shiny-page, .bslib-page-sidebar { background: var(--canvas); color: var(--text); }")
ui.tags.style(".bslib-sidebar-layout > .main { padding: 1.1rem 1.2rem 1.8rem; min-width: 0; }")

ROWS = pipeline_rows()
UNKNOWN = unknown_hubs()
HUBS = ["all", *hub_choices(ROWS)]
LATE_N = sum(1 for row in ROWS if float(row.get("hours_late") or 0) > 0)
ONTOLOGY = run_pipeline()
SHIPMENT_CHOICES = shipment_choice_ids(ROWS, UNKNOWN)


def _grid_frame(rows: list[dict[str, object]]) -> pd.DataFrame:
    slim = [
        {
            "shipment_id": row.get("shipment_id"),
            "hub": row.get("hub"),
            "city": row.get("city"),
            "cargo": row.get("cargo"),
            "hours_late": row.get("hours_late"),
            "status": row.get("status"),
            "sla": row.get("sla"),
            "cargo_sla": row.get("cargo_sla"),
            "congested": row.get("congested"),
            "priority": row.get("priority_score"),
        }
        for row in rows
    ]
    return pd.DataFrame(slim)


with ui.layout_sidebar():
    with ui.sidebar(title="Control tower"):
        ui.input_text(
            "search",
            "Search shipments",
            placeholder="SHP-1002, cold chain, Rotterdam",
        )
        ui.input_select("hub", "Hub", HUBS)
        ui.input_select("flag", "Flag", ["all", "late", "sla", "congested"])
        ui.input_select("shipment", "Drill-down shipment", SHIPMENT_CHOICES)
        ui.markdown(
            "Hub map, delay, SLA, dwell, and capacity checks. "
            "Unknown hubs stay in quarantine."
        )

        @render.download_button(filename="shipments.csv", label="Download rows")
        def download_rows():
            yield rows_to_csv(filtered())

        @render.download_button(filename="ontology.jsonld", label="Export JSON-LD")
        def download_jsonld():
            yield render_jsonld(ONTOLOGY)

        @render.download_button(filename="ontology.ttl", label="Export Turtle")
        def download_turtle():
            yield render_turtle(ONTOLOGY)

    @reactive.calc
    def filtered() -> list[dict[str, object]]:
        rows = filter_rows(ROWS, hub=input.hub(), flag=input.flag())
        return search_rows(rows, input.search())

    @render.ui
    def hero_header():
        return ui.HTML(live_header_html(len(ROWS), LATE_N, len(UNKNOWN), len(HUBS) - 1))

    @render.ui
    def kpi_strip():
        return ui.HTML(
            kpi_strip_html(filtered(), len(UNKNOWN), mapped_count=len(ROWS))
        )

    @render.ui
    def chart_board():
        return ui.HTML(
            charts_html(
                filtered(),
                len(UNKNOWN),
                hub=input.hub(),
                flag=input.flag(),
                total=len(ROWS),
            )
        )

    @render.ui
    def ontology_board():
        return ui.HTML(
            '<section class="wb-charts wb-detail-board">'
            f"{relationship_card_html(ONTOLOGY)}"
            f"{drilldown_html(ONTOLOGY, filtered(), UNKNOWN, input.shipment())}"
            f"{validation_card_html()}"
            f"{schema_card_html()}"
            "</section>"
        )

    ui.h3("Mapped shipments")

    @render.data_frame
    def shipment_table():
        rows = filtered()
        if not rows:
            return render.DataGrid(
                pd.DataFrame({"note": ["No mapped shipments match this hub and flag."]})
            )
        return render.DataGrid(_grid_frame(rows), filters=True, height="320px")

    ui.h3("Unknown hub quarantine")

    @render.data_frame
    def quarantine_table():
        if not UNKNOWN:
            return render.DataGrid(
                pd.DataFrame({"note": ["Every shipment hub is on the map."]})
            )
        return render.DataGrid(pd.DataFrame(UNKNOWN), height="150px")
