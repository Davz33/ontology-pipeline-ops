# Delay loop in Rattle

The same CSV path lives here as a Rattle program (`delay_loop/src/main.rt`). Join hubs to shipments, quarantine an unknown hub code, then mark delay, lane SLA, hop count, a missing middle hub, over-dwell, cargo-class SLA, and hub congestion.

[Rattle](https://github.com/anthropics/rattle) is a Rust-like language. The compiler targets **x86-64 Linux**. Unproved builds make no safety guarantees. The dialect is Rust, so `main.rs` is the host build of the same program.

```mermaid
flowchart LR
  A[hubs.csv] --> C[hub table]
  B[shipments.csv] --> D[shipment rows]
  C --> E{known hub?}
  D --> E
  E -->|no| Q[quarantine raw code]
  E -->|yes| F[delay, lane, hops, dwell, cargo SLA, capacity]
  F --> S[summary]
  Q --> S
```

`lanes.csv`, `cargo_sla.csv`, `hub_capacity.csv`, `reefer_limits.csv`, and `carbon_budget.csv` are read from the same directory as `hubs.csv` when the file is there. Output lines add lane utilization, breach priority, reefer, and carbon flags. The sample fixtures leave one unknown hub, so the program exits 1 after the summary line.

## Run

```bash
# Linux x86-64 with rattle-run
rattle-run rattle/delay_loop -- fixtures/sources/hubs.csv fixtures/sources/shipments.csv

# This laptop: rustc of the dialect source
rustc -C opt-level=3 -o rattle/delay_loop/delay_loop rattle/delay_loop/src/main.rs
./rattle/delay_loop/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv
```

`pytest tests/test_rattle.py` builds the host binary and checks the golden fixtures.

The host binary also accepts `--schema`, `--validate`, `--explain`, `--export=jsonld`, and `--export=turtle` with the same output as the Python CLI and the C++ binary. `main.rt` stays in sync with `main.rs`.

`python -m ontology_pipeline_ops bench` times Python, C++, and this host binary on the same generated CSVs.
