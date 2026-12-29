# Ontology pipeline ops

Shipment CSV → hub map → delay, lane, hop, dwell, cargo SLA, and hub capacity checks → operator report.

Fictional operator: Nordkai Logistics, Hamburg. The five golden shipments stay invented so the evals stay fixed. `fixtures/sources/public_shipments.csv` and the bench sample are mapped from U.S. BTS on-time flights. See `fixtures/SOURCES.md`.

This is a small operational data loop. It is not a vendor platform and not a customer case study.

![Live Shiny Nordkai control tower on a dark hydrographic chart plate with grouped KPI band, priority bars, delay chart, flag counts, status split, relationship map with quarantine dock, tiered shipment drill-down, validation ledger, ontology class catalogue, and exports dock](docs/screenshots/workbench.png)

![Hamburg operator report with shipment flags and close summary](docs/screenshots/report.png)

Live demo: <https://ontology-pipeline-ops-workbench.workbench-demos.workers.dev> — Cloudflare-hosted Shiny Nordkai logistics workbench (Cloudflare Containers; wakes on the first request after idle).

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,app]"
python -m ontology_pipeline_ops demo
python -m ontology_pipeline_ops evals
python -m ontology_pipeline_ops app
pytest
python -m ontology_pipeline_ops bench
```

`app` opens the control tower: filter by hub and by late, SLA, or congestion flags, search by shipment, cargo, or city, pick a shipment in the drill-down panel, and export JSON-LD or Turtle. `demo` also writes `.demo-output/shipments.csv` for `Rscript r/analyze.R`.

`demo` writes `.demo-output/report.html`. No API key.

The sample file includes one unknown hub, so `demo` and `run` exit 1 after printing the report. A file with every hub on the map exits 0.

## Workflow

```mermaid
flowchart LR
  A[shipments.csv + hubs.csv + lanes.csv + cargo_sla.csv + hub_capacity.csv] --> B[ingest]
  B --> C{hub on the map?}
  C -->|no| Q[quarantine raw hub code]
  C -->|yes| D[link shipment]
  D --> E{actual - eta > 0?}
  E --> F{lane hours over allowance?}
  F --> G{via hub missing?}
  G --> H{dwell over hub limit?}
  H --> I{cargo hours over class allowance?}
  I --> J{mapped volume over hub capacity?}
  J --> R[close summary]
  Q --> R
```

Same fixtures for every engine: `fixtures/sources/`.

- Delay: `actual_hours - eta_hours > 0`. Equal hours stay on time.
- Unknown hub: the shipment is left off the mapped list. The raw code is printed as `quarantine SHP-… raw=HUB-…`.
- Lane SLA: `fixtures/sources/lanes.csv` holds allowed hours for an origin and destination. A breach is separate from a late ETA. `SHP-1005` is on time against its ETA and still a lane breach.
- Hops: an empty `via_hub` is one hop. A filled via is two hops. If that code is not a hub, the row is `missing_hop=yes`.
- Dwell: hours at the last hub versus `dwell_limit_hours` on the hub. Over the limit is `over_dwell=yes`. Equal to the limit is not.
- Cargo SLA: `fixtures/sources/cargo_sla.csv` holds allowed hours for a cargo class. Cold chain food has a tighter allowance than timber. A cargo breach is separate from a late ETA and from a lane breach. `SHP-1001` is on time, lane SLA ok, and still `cargo_sla=breach`.
- Hub capacity: `fixtures/sources/hub_capacity.csv` holds `max_open` for a hub. Mapped volume over that number flags `congested=yes` on those rows. Equal to the cap is not congested. Unknown-hub rows do not count toward volume.
- Lane utilization: when a lane allowance exists, `lane_util` is `100 * actual_hours / allowed_hours` (integer percent). No lane row means `n/a`.
- Breach priority: weighted score across delay, lane SLA, cargo SLA, dwell, missing hop, congestion, reefer, and carbon flags. Summary includes `top_priority=SHP-…`.
- Reefer: optional `reefer_c` on shipments plus `reefer_limits.csv` for cold-chain cargo classes.
- Carbon: optional `carbon_kg` plus `carbon_budget.csv` per cargo class.
- NDJSON: `demo` writes `.demo-output/report.ndjson` (one JSON object per mapped shipment line).
- Evals: `python -m ontology_pipeline_ops evals` checks `fixtures/evals/golden.json` (delay links plus SLA, priority, lane util, reefer, and carbon counts).
- Close summary: ingested, mapped, unknown hub, SLA breach, missing hop, over-dwell, cargo breach, congested hubs, reefer breach, carbon breach, top priority. Exit status is 1 when any unknown hub remains.

## Report

The operator report is the Hamburg desk close. It opens with the unknown hub a human still has to map, the top-priority shipment, and the next action. Status and SLA flags are chips on the mapped table.

The control tower is the live filter desk, laid out as a dark hydrographic chart plate (harbour ink, parchment type, brass accent). The hero carries the close line and a desk register; the KPI band shows the filtered view beside the flag ledger. Below it the 12-column grid holds four charts (priority queue, delay bars, desk flags, status split), a relationship plate that pins every shipment under its hub with lanes arcing above the hub spine and a dashed quarantine dock on the right, and a three-tier shipment drill-down (identity and score stamp, route line with SLA chips, weighted priority breakdown). The validation report lists each check as a ledger row with an overall status bar, and the ontology class browser splits entities from rule tables in two columns. A search box in the sidebar filters the KPI strip, charts, and table by shipment ID, cargo, hub, or city. The Exports block in the sidebar downloads the filtered rows as CSV and the graph as JSON-LD or Turtle. On narrow screens the chart cards stack full width and the relationship plate scrolls sideways.

![Phone-width workbench at 390px](docs/screenshots/workbench-mobile.png)

Screenshots refreshed on 28 December 2026 from the local Shiny app (1440 px and 390 px) and the demo output.

## Ontology CLI

```bash
python -m ontology_pipeline_ops schema
python -m ontology_pipeline_ops validate
python -m ontology_pipeline_ops explain
python -m ontology_pipeline_ops export --format jsonld --output .demo-output/ontology.jsonld
python -m ontology_pipeline_ops export --format turtle
```

- `schema` lists classes, instance counts, relation counts, and rule-table types as `class …` / `relation …` / `type …` lines.
- `validate` runs data-quality checks and prints `check <name> status=ok|warn|fail detail=<n>`. Warnings cover unknown hubs and missing via hubs in the sample; duplicate IDs and negative hours fail with exit 1.
- `explain` prints each mapped shipment's priority total and the eight weighted components (`delayed=+40 lane=+25 cargo=+20 over_dwell=+15 missing_hop=+10 congested=+5 reefer=+12 carbon=+8`), then the top-priority shipment.
- `export` emits the mapped ABox as JSON-LD (`@graph` of Hub, Shipment, and quarantined UnknownHub nodes linked by `nk:hub-…`) or Turtle with the `nk:` prefix.

C++ and Rattle accept the same views as flags on the same binaries: `--schema`, `--validate`, `--explain`, `--export=jsonld`, and `--export=turtle`. Their stdout matches the Python output byte for byte on the sample fixtures.

Plain-text run and the new ontology views:

![CLI summary, schema, validation, explain, and Turtle export](docs/screenshots/cli.png)

## Three engines

| Engine | Where |
| --- | --- |
| Python | `src/ontology_pipeline_ops/` |
| C++ | `cpp/` |
| Rattle | `rattle/` |

`python -m ontology_pipeline_ops bench` times all three engines on the public sample under `fixtures/bench/data/` when that file has at least 1 000 rows. Otherwise it builds a generated CSV. The public sample has no unknown hubs, so the bench exits 0.

Rebuild the public sample:

```bash
python3 scripts/fetch_public_logistics.py --zip path/to/bts-month.zip
```

On this laptop, 26 December 2026, 14 172 public rows, mean of 3 runs:

| Engine | Mean wall time |
| --- | --- |
| Python | 92.4 ms |
| C++ | 123.8 ms |
| Rattle (rustc of dialect source) | 82.2 ms |

Faster host engine on that run: Rattle (rustc of dialect source). Counts: 10 318 on time, 3 854 delayed, 322 over dwell. Docker `rattle-run` on linux/amd64 was slower because of qemu, and is not the host ranking.

![Bench](docs/screenshots/bench.png)

## Cloudflare Containers

The hosted workbench runs on Cloudflare Containers (one `basic` instance, sleeps after 10 minutes idle). To redeploy from the repo root:

```bash
cd cloudflare
npm install
npx wrangler deploy
```

`wrangler.jsonc` builds the image from the repo root with `.dockerignore`, pins the public host in `src/index.ts`, and proxies WebSockets to Shiny.

For a Terraform-managed copy (separate Worker named `<repo>-workbench-tf`), see `cloudflare/terraform/README.md`. The script there builds and pushes the same Dockerfile, applies the Worker, Version and deployment with the Cloudflare Terraform provider, and registers the Durable Object container application through the API.

## Honesty

Golden eval rows are invented. The larger sample is public flight timing used as a stand-in for hub shipments. The loop shows ingest, modelling, and an action. It does not stand in for years on a commercial data platform.

## Language notes

- `cpp/README.md`
- `rattle/README.md`
