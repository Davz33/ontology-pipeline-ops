#!/usr/bin/env python3
"""Map U.S. BTS on-time flight legs onto Nordkai shipment rows.

The monthly PREZIP file is U.S. Government work (public domain). Airport
codes are aliased to the fictional hub ids used in the ontology loop.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "fixtures" / "sources"
BENCH = ROOT / "fixtures" / "bench" / "data"
CACHE = ROOT / ".demo-output" / "bts-on-time.zip"

URL = (
    "https://transtats.bts.gov/PREZIP/"
    "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2026_9.zip"
)

AIRPORT_HUB = {
    "ORD": "HUB-HAM",
    "ATL": "HUB-RTM",
    "DFW": "HUB-HAM",
    "DEN": "HUB-RTM",
    "LAX": "HUB-RTM",
    "CLT": "HUB-HAM",
}

GOLDEN_IDS = {"SHP-1001", "SHP-1002", "SHP-1003", "SHP-1004", "SHP-1005"}


def download(dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file():
        request = urllib.request.Request(URL, headers={"User-Agent": "ontology-pipeline-ops"})
        with urllib.request.urlopen(request, timeout=600) as response:
            dest.write_bytes(response.read())
    return dest


def cargo_name(row: dict[str, str]) -> str:
    airline = (row.get("IATA_CODE_Reporting_Airline") or "cargo").strip()
    distance = row.get("Distance") or "0"
    try:
        miles = int(float(distance))
    except ValueError:
        miles = 0
    if miles > 1200:
        return "machine parts"
    if miles > 600:
        return "timber"
    if row.get("Dest") in ("ATL", "LAX"):
        return "cold chain food"
    return "packaging"


def map_row(row: dict[str, str], index: int) -> dict[str, str] | None:
    origin = (row.get("Origin") or "").strip()
    dest = (row.get("Dest") or "").strip()
    if origin not in AIRPORT_HUB or dest not in AIRPORT_HUB:
        return None
    if float(row.get("Cancelled") or 0) or float(row.get("Diverted") or 0):
        return None
    sched = int(float(row.get("CRSElapsedTime") or 1))
    actual = int(float(row.get("ActualElapsedTime") or sched))
    sched = max(sched, 1)
    actual = max(actual, 1)
    taxi = int(float(row.get("TaxiOut") or 0) + float(row.get("TaxiIn") or 0))
    dwell = max(1, min(taxi // 10, 24))
    reefer = "8" if cargo_name(row) == "cold chain food" else ""
    carbon = str(10 + int(float(row.get("Distance") or 0)) // 50)
    digest = hashlib.sha256(
        f"{row.get('FlightDate')}-{origin}-{dest}-{row.get('Flight_Number_Reporting_Airline')}-{index}".encode()
    ).hexdigest()[:8]
    return {
        "shipment_id": f"SHP-BTS-{digest}",
        "hub_id": AIRPORT_HUB[dest],
        "eta_hours": str(sched),
        "actual_hours": str(actual),
        "cargo": cargo_name(row),
        "origin_hub": AIRPORT_HUB[origin],
        "dest_hub": AIRPORT_HUB[dest],
        "via_hub": AIRPORT_HUB[origin] if origin != dest else "",
        "dwell_hours": str(dwell),
        "reefer_c": reefer,
        "carbon_kg": carbon,
    }


def read_rows(zip_path: Path, limit: int) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with zipfile.ZipFile(zip_path) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        with archive.open(name) as handle:
            text = io.TextIOWrapper(handle, encoding="utf-8", newline="")
            for index, raw in enumerate(csv.DictReader(text)):
                mapped = map_row(raw, index)
                if mapped is None:
                    continue
                rows.append(mapped)
                if len(rows) >= limit:
                    break
    return rows


def merge_demo(path: Path, incoming: list[dict[str, str]]) -> int:
    golden = [row for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines()) if row["shipment_id"] in GOLDEN_IDS]
    fieldnames = list(golden[0].keys()) if golden else list(incoming[0].keys())
    merged = {row["shipment_id"]: row for row in golden}
    for row in incoming:
        merged.setdefault(row["shipment_id"], row)
    ordered = sorted(merged.values(), key=lambda item: item["shipment_id"])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(ordered)
    return len(ordered)


def write_bench(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo-limit", type=int, default=500)
    parser.add_argument("--bench-limit", type=int, default=15000)
    parser.add_argument("--zip", type=Path, help="cached PREZIP file")
    args = parser.parse_args()
    zip_path = args.zip or download(CACHE)
    bench_rows = read_rows(zip_path, args.bench_limit)
    demo_rows = bench_rows[: args.demo_limit]
    public_demo = SOURCES / "public_shipments.csv"
    write_bench(demo_rows, public_demo)
    demo_count = sum(1 for _ in csv.DictReader(public_demo.open(encoding="utf-8")))
    write_bench(bench_rows, BENCH / "shipments.csv")
    shutil.copyfile(SOURCES / "hubs.csv", BENCH / "hubs.csv")
    print(f"demo rows={demo_count} bench rows={len(bench_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())