# Ontology pipeline ops

Shipment CSV → hub map → delay, lane, hop, dwell, cargo SLA, and hub capacity checks → operator report.

Fictional operator: Nordkai Logistics, Hamburg. The five golden shipments stay invented so the evals stay fixed. `fixtures/sources/public_shipments.csv` and the bench sample are mapped from U.S. BTS on-time flights. See `fixtures/SOURCES.md`.

This is a small operational data loop. It is not a vendor platform and not a customer case study.

![Hamburg operator report with shipment flags and close summary](docs/screenshots/report.png)

![Live Shiny Nordkai control tower with filter-linked KPI strip, priority bars, delay chart, flag counts, and status split](docs/screenshots/workbench.png)

Live demo: <https://ontology-pipeline-ops-workbench.telezueri.workers.dev> — Cloudflare-hosted Shiny Nordkai logistics workbench (Cloudflare Containers; wakes on the first request after idle).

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

`app` opens the control tower: filter by hub and by late, SLA, or congestion flags. `demo` also writes `.demo-output/shipments.csv` for `Rscript r/analyze.R`.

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

The control tower is the live filter desk. `demo` writes the HTML report.

Plain-text run of the same fixtures:

![CLI summary](docs/screenshots/cli.png)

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

On this laptop, 24 December 2026, 14 172 public rows, mean of 3 runs:

| Engine | Mean wall time |
| --- | --- |
| Python | 112.4 ms |
| C++ | 139.1 ms |
| Rattle (rustc of dialect source) | 77.4 ms |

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
