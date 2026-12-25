# Public fixture sources

Retrieved **2026-12-24**.

| Asset | Source | License |
|-------|--------|---------|
| `fixtures/sources/public_shipments.csv` (demo sample) | Same BTS on-time month as lakehouse (`2026_9`) | U.S. Government work (public domain) |
| `fixtures/bench/data/shipments.csv` | Mapped flight legs (14k+ rows) | U.S. Government work (public domain) |
| Golden five-row `fixtures/sources/shipments.csv` | Unchanged fictional eval fixtures | Demo-only |

Airport → hub mapping: `ORD`/`CLT`/`DFW` → `HUB-HAM`, `ATL`/`LAX`/`DEN` → `HUB-RTM`. Scheduled and actual elapsed times become `eta_hours` and `actual_hours`; distance drives `cargo` and `carbon_kg`. These are passenger flights standing in for shipments.

Regenerate:

```bash
python3 scripts/fetch_public_logistics.py --zip path/to/bts-month.zip
```