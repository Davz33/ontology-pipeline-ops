# Delay loop in C++

Same core path as the Python kit.

Read `hubs.csv`, `shipments.csv`, and `lanes.csv`, `cargo_sla.csv`, `hub_capacity.csv`, `reefer_limits.csv`, and `carbon_budget.csv` when they sit next to the hubs file. Join a shipment whose hub is on the map. A hub code that is not on the map becomes a quarantine line with the raw code, and the process exits 1 after the summary.

Then:

- delayed when `actual_hours - eta_hours > 0`
- `sla=breach` when actual hours exceed the lane allowance
- `hops=1` with an empty via, `hops=2` when a via hub is named, `missing_hop=yes` if that via is not on the map
- `over_dwell=yes` when dwell hours at the last hub exceed that hub's limit
- `cargo_sla=breach` when actual hours exceed the cargo-class allowance
- `congested=yes` when mapped volume at that hub exceeds `max_open`

```mermaid
flowchart LR
  A[hubs.csv] --> C[hub table]
  B[shipments.csv] --> D[shipment rows]
  C --> E{known hub?}
  D --> E
  E -->|no| Q[quarantine]
  E -->|yes| F[delay, lane, hops, dwell, cargo SLA, capacity]
  F --> S[summary]
  Q --> S
```

## Build and run

```bash
make -C cpp
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv --counts
```

`--counts` prints `rows`, `ingested`, `mapped`, `on_time`, `delayed`, `unknown_hub`, `sla_breach`, `missing_hop`, `over_dwell`, `cargo_breach`, and `congested_hubs`. The bench uses that mode so a large file is not printed line by line.

The same binary also prints the ontology views described in the root README:

```bash
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv --schema
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv --validate
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv --explain
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv --export=jsonld
./cpp/build/delay_loop fixtures/sources/hubs.csv fixtures/sources/shipments.csv --export=turtle
```

The helpers for these views live in `src/extras.h` so `main.cpp` stays under the 800-line cap.

From the repo root, `pytest tests/test_cpp.py` compiles this binary and checks the golden fixtures.
