from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "cpp" / "src" / "main.cpp"
BINARY = ROOT / "cpp" / "build" / "delay_loop"


def _compiler() -> str | None:
    return shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")


@pytest.fixture(scope="module")
def cpp_bin() -> Path:
    compiler = _compiler()
    if compiler is None:
        pytest.skip("no C++ compiler")
    BINARY.parent.mkdir(parents=True, exist_ok=True)
    built = subprocess.run(
        [compiler, "-O2", "-std=c++17", "-o", str(BINARY), str(SRC)],
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, built.stderr
    return BINARY


def test_cpp_fixture_delay_rule(cpp_bin: Path, hubs_csv: Path, shipments_csv: Path) -> None:
    proc = subprocess.run(
        [str(cpp_bin), str(hubs_csv), str(shipments_csv)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    lines = proc.stdout.strip().splitlines()
    assert any(line.startswith("SHP-1001") and "on_time" in line for line in lines)
    assert any(line.startswith("SHP-1002") and "delayed" in line for line in lines)
    assert any(line.startswith("SHP-1003") and "on_time" in line for line in lines)
    assert any(
        line.startswith("SHP-1002") and "sla=breach" in line and "hops=2" in line and "missing_hop=yes" in line
        for line in lines
    )
    assert any(
        line.startswith("SHP-1005") and "on_time" in line and "sla=breach" in line
        for line in lines
    )
    assert any("Nordkai Rotterdam" in line for line in lines)
    assert any(line.startswith("SHP-1005") and "over_dwell=yes" in line for line in lines)
    assert any(line.startswith("SHP-1001") and "over_dwell=no" in line for line in lines)
    assert any(
        line.startswith("SHP-1001")
        and "cargo_sla=breach" in line
        and "congested=yes" in line
        and "lane_util=68%" in line
        and "carbon=breach" in line
        for line in lines
    )
    assert any(
        line.startswith("SHP-1002") and "priority=122" in line and "reefer=breach" in line
        for line in lines
    )
    assert any(
        line.startswith("SHP-1005") and "cargo_sla=ok" in line and "sla=breach" in line
        for line in lines
    )
    assert any(line.startswith("SHP-1002") and "congested=no" in line for line in lines)
    assert any(line.startswith("summary ") and "unknown_hub=1" in line and "ingested=5" in line for line in lines)
    assert any(
        line.startswith("summary ")
        and "cargo_breach=2" in line
        and "congested_hubs=HUB-HAM" in line
        and "top_priority=SHP-1002" in line
        for line in lines
    )
    assert any(line.startswith("quarantine SHP-1004") and "raw=HUB-OSL" in line for line in lines)


def test_cpp_counts(cpp_bin: Path, hubs_csv: Path, shipments_csv: Path) -> None:
    proc = subprocess.run(
        [str(cpp_bin), str(hubs_csv), str(shipments_csv), "--counts"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "rows\t4" in proc.stdout
    assert "on_time\t3" in proc.stdout
    assert "delayed\t1" in proc.stdout
    assert "unknown_hub\t1" in proc.stdout
    assert "sla_breach\t2" in proc.stdout
    assert "missing_hop\t1" in proc.stdout
    assert "over_dwell\t2" in proc.stdout
    assert "ingested\t5" in proc.stdout
    assert "mapped\t4" in proc.stdout
    assert "cargo_breach\t2" in proc.stdout
    assert "congested_hubs\t1" in proc.stdout
    assert "reefer_breach\t1" in proc.stdout
    assert "carbon_breach\t1" in proc.stdout
    assert "top_priority\tSHP-1002" in proc.stdout


def test_cpp_ontology_views_match_python(
    cpp_bin: Path, hubs_csv: Path, shipments_csv: Path
) -> None:
    from ontology_pipeline_ops.explain import explain_lines
    from ontology_pipeline_ops.export_rdf import render_jsonld, render_turtle
    from ontology_pipeline_ops.schema_graph import schema_lines
    from ontology_pipeline_ops.validation import validation_lines

    def run(flag: str) -> str:
        proc = subprocess.run(
            [str(cpp_bin), str(hubs_csv), str(shipments_csv), flag],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        return proc.stdout

    assert run("--schema") == "\n".join(schema_lines()) + "\n"
    assert run("--validate") == "\n".join(validation_lines()) + "\n"
    assert run("--explain") == "\n".join(explain_lines()) + "\n"
    assert run("--export=turtle") == render_turtle()
    assert run("--export=jsonld") == render_jsonld()
