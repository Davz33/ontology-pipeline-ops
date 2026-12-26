from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ontology_pipeline_ops.eval_harness import run_evals
from ontology_pipeline_ops.export_ndjson import write_shipment_ndjson
from ontology_pipeline_ops.bench import (
    default_html_path,
    run_bench,
    write_html as write_bench_html,
    write_json,
)
from ontology_pipeline_ops.explain import explain_lines
from ontology_pipeline_ops.export_rdf import render_jsonld, render_turtle
from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.paths import DEMO_OUT, GOLDEN, ROOT
from ontology_pipeline_ops.report import (
    format_line,
    quarantine_lines,
    shipment_rows,
    write_html,
)
from ontology_pipeline_ops.schema_graph import schema_lines
from ontology_pipeline_ops.validation import validation_lines, validation_report


def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def _totals(ontology, rows: list[dict[str, object]]) -> dict[str, int | str | None]:
    delayed = sum(1 for row in rows if row["status"] == "delayed")
    unknown = len(ontology.unknown_hubs)
    mapped = len(rows)
    return {
        "ingested": mapped + unknown,
        "mapped": mapped,
        "on_time": mapped - delayed,
        "delayed": delayed,
        "unknown_hub": unknown,
        "sla_breach": sum(1 for row in rows if row.get("sla") == "breach"),
        "missing_hop": sum(1 for row in rows if row.get("missing_hop") == "yes"),
        "over_dwell": sum(1 for row in rows if row.get("over_dwell") == "yes"),
        "cargo_breach": sum(1 for row in rows if row.get("cargo_sla") == "breach"),
        "congested_hubs": len(ontology.congested_hubs),
        "reefer_breach": sum(1 for row in rows if row.get("reefer") == "breach"),
        "carbon_breach": sum(1 for row in rows if row.get("carbon") == "breach"),
        "top_priority": ontology.top_priority_shipment or "none",
    }


def _print_rows(ontology, rows: list[dict[str, object]], counts_only: bool) -> int:
    totals = _totals(ontology, rows)
    if counts_only:
        print(f"rows\t{totals['mapped']}")
        for key in (
            "ingested",
            "mapped",
            "on_time",
            "delayed",
            "unknown_hub",
            "sla_breach",
            "missing_hop",
            "over_dwell",
            "cargo_breach",
            "congested_hubs",
            "reefer_breach",
            "carbon_breach",
            "top_priority",
        ):
            print(f"{key}\t{totals[key]}")
    else:
        for row in rows:
            print(format_line(row))
        for line in quarantine_lines(ontology):
            print(line)
        congested = ",".join(ontology.congested_hubs) if ontology.congested_hubs else "none"
        print(
            "summary "
            f"ingested={totals['ingested']} mapped={totals['mapped']} "
            f"unknown_hub={totals['unknown_hub']} sla_breach={totals['sla_breach']} "
            f"missing_hop={totals['missing_hop']} over_dwell={totals['over_dwell']} "
            f"cargo_breach={totals['cargo_breach']} congested_hubs={congested} "
            f"reefer_breach={totals['reefer_breach']} carbon_breach={totals['carbon_breach']} "
            f"top_priority={totals['top_priority']}"
        )
    return 1 if totals["unknown_hub"] else 0


def _parse_source_args(command: str, rest: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog=f"ontology_pipeline_ops {command}")
    parser.add_argument("--hubs", type=Path)
    parser.add_argument("--shipments", type=Path)
    if command == "export":
        parser.add_argument("--format", choices=("jsonld", "turtle"), default="jsonld")
        parser.add_argument("--output", type=Path)
    return parser.parse_args(rest)


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    command = args[0] if args else "demo"

    if command == "app":
        import subprocess

        port = "8004"
        if len(args) >= 3 and args[1] == "--port":
            port = args[2]
        app = ROOT / "app" / "app.py"
        return subprocess.call(
            [sys.executable, "-m", "shiny", "run", str(app), "--port", port]
        )

    if command == "demo":
        ontology = run_pipeline()
        rows = shipment_rows(ontology)
        DEMO_OUT.mkdir(exist_ok=True)
        report = DEMO_OUT / "report.json"
        html = DEMO_OUT / "report.html"
        payload = {
            "shipments": rows,
            "unknown_hubs": [
                {
                    "shipment_id": item.shipment_id,
                    "raw_hub": item.raw_hub,
                    "cargo": item.cargo,
                }
                for item in ontology.unknown_hubs
            ],
        }
        report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        ndjson = DEMO_OUT / "report.ndjson"
        write_shipment_ndjson(rows, ndjson)
        csv_path = DEMO_OUT / "shipments.csv"
        if rows:
            import csv

            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
        write_html(rows, html, payload["unknown_hubs"], ontology.congested_hubs)
        code = _print_rows(ontology, rows, counts_only=False)
        print(f"wrote {_shown(report)}")
        print(f"wrote {_shown(ndjson)}")
        print(f"wrote {_shown(csv_path)}")
        print(f"wrote {_shown(html)}")
        return code

    if command == "evals":
        ok, errors = run_evals(GOLDEN)
        if ok:
            print("evals ok")
            return 0
        print("evals failed")
        for item in errors:
            print(item)
        return 1

    if command == "run":
        parser = argparse.ArgumentParser(prog="ontology_pipeline_ops run")
        parser.add_argument("--hubs", type=Path)
        parser.add_argument("--shipments", type=Path)
        parser.add_argument("--counts", action="store_true")
        parsed = parser.parse_args(args[1:])
        ontology = run_pipeline(hubs_path=parsed.hubs, shipments_path=parsed.shipments)
        return _print_rows(ontology, shipment_rows(ontology), counts_only=parsed.counts)

    if command in ("schema", "validate", "explain", "export"):
        parsed = _parse_source_args(command, args[1:])
        if command == "schema":
            lines = schema_lines(
                hubs_path=parsed.hubs, shipments_path=parsed.shipments
            )
            print("\n".join(lines))
            return 0
        if command == "validate":
            report = validation_report(
                hubs_path=parsed.hubs, shipments_path=parsed.shipments
            )
            print("\n".join(validation_lines(report)))
            return 1 if report["failed"] else 0
        if command == "explain":
            ontology = run_pipeline(
                hubs_path=parsed.hubs, shipments_path=parsed.shipments
            )
            print("\n".join(explain_lines(ontology)))
            return 0
        ontology = run_pipeline(hubs_path=parsed.hubs, shipments_path=parsed.shipments)
        text = (
            render_turtle(ontology)
            if parsed.format == "turtle"
            else render_jsonld(ontology)
        )
        if parsed.output is None:
            sys.stdout.write(text)
            return 0
        parsed.output.parent.mkdir(parents=True, exist_ok=True)
        parsed.output.write_text(text, encoding="utf-8")
        print(f"wrote {_shown(parsed.output)}")
        return 0

    if command == "bench":
        parser = argparse.ArgumentParser(prog="ontology_pipeline_ops bench")
        parser.add_argument("--n", type=int, default=20_000)
        parser.add_argument("--repeats", type=int, default=3)
        parsed = parser.parse_args(args[1:])
        report = run_bench(n=parsed.n, repeats=parsed.repeats)
        DEMO_OUT.mkdir(exist_ok=True)
        write_json(report, DEMO_OUT / "bench.json")
        write_bench_html(report, default_html_path())
        print(f"n={report['n']} repeats={report['repeats']}")
        for run in report["runs"]:
            ms = float(run["seconds"]) * 1000
            print(f"{run['engine']}: {ms:.1f} ms  counts={run['counts']}")
        print(f"faster: {report['faster']}")
        print(f"wrote {_shown(DEMO_OUT / 'bench.json')}")
        return 0

    print(f"unknown command {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
