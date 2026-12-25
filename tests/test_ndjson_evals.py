from pathlib import Path

from ontology_pipeline_ops.__main__ import main
from ontology_pipeline_ops.eval_harness import build_snapshot, run_evals
from ontology_pipeline_ops.export_ndjson import write_shipment_ndjson
from ontology_pipeline_ops.loop import run_pipeline
from ontology_pipeline_ops.report import shipment_rows


def test_ndjson_one_line_per_shipment(tmp_path: Path) -> None:
    rows = shipment_rows(run_pipeline())
    out = tmp_path / "rows.ndjson"
    write_shipment_ndjson(rows, out)
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == len(rows)
    assert '"shipment_id":"SHP-1001"' in lines[0] or '"shipment_id": "SHP-1001"' in lines[0]


def test_eval_harness_matches_golden() -> None:
    ok, errors = run_evals()
    assert ok, errors


def test_eval_snapshot_priority() -> None:
    snap = build_snapshot()
    assert snap["top_priority"] == "SHP-1002"
    assert snap["lane_util"]["SHP-1005"] == 122


def test_demo_writes_ndjson(tmp_path: Path, monkeypatch) -> None:
    import ontology_pipeline_ops.__main__ as cli

    monkeypatch.setattr(cli, "DEMO_OUT", tmp_path)
    assert main(["demo"]) == 1
    ndjson = tmp_path / "report.ndjson"
    assert ndjson.is_file()
    assert "SHP-1002" in ndjson.read_text(encoding="utf-8")