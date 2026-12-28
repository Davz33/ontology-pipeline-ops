"""Time Python, C++, and Rattle on the same fictional CSVs."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from ontology_pipeline_ops.html_embed import fstring_css_bench
from ontology_pipeline_ops.paths import DEMO_OUT, ROOT

DEFAULT_N = 20_000
DATA_DIR = ROOT / "fixtures" / "bench" / "data"
CPP_SRC = ROOT / "cpp" / "src" / "main.cpp"
CPP_BIN = ROOT / "cpp" / "build" / "delay_loop"
RATTLE_SRC = ROOT / "rattle" / "delay_loop" / "src" / "main.rs"
RATTLE_RT = ROOT / "rattle" / "delay_loop" / "src" / "main.rt"
RATTLE_BIN = ROOT / "rattle" / "delay_loop" / "delay_loop"


def write_dataset(folder: Path, n: int) -> dict[str, int]:
    folder.mkdir(parents=True, exist_ok=True)
    hubs = folder / "hubs.csv"
    shipments = folder / "shipments.csv"
    hubs.write_text(
        "hub_id,name,city\n"
        "HUB-HAM,Nordkai Hamburg,Hamburg\n"
        "HUB-RTM,Nordkai Rotterdam,Rotterdam\n",
        encoding="utf-8",
    )
    delayed = 0
    on_time = 0
    lines = ["shipment_id,hub_id,eta_hours,actual_hours,cargo"]
    for i in range(n):
        hub = "HUB-HAM" if i % 2 == 0 else "HUB-RTM"
        eta = 8 + (i % 12)
        # Every third row is late. The rest meet or beat the ETA.
        if i % 3 == 0:
            actual = eta + 1 + (i % 5)
            delayed += 1
        else:
            actual = eta - (i % 2)
            on_time += 1
        cargo = "machine parts" if i % 2 == 0 else "cold chain food"
        lines.append(f"SHP-{i:05d},{hub},{eta},{actual},{cargo}")
    shipments.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"rows": n, "on_time": on_time, "delayed": delayed}


def _compile_cpp() -> Path | None:
    compiler = shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
    if compiler is None or not CPP_SRC.is_file():
        return None
    CPP_BIN.parent.mkdir(parents=True, exist_ok=True)
    cmd = [compiler, "-O2", "-std=c++17", "-o", str(CPP_BIN), str(CPP_SRC)]
    built = subprocess.run(cmd, capture_output=True, text=True)
    if built.returncode != 0:
        raise RuntimeError(built.stderr or "C++ compile failed")
    return CPP_BIN


def _compile_rattle_host() -> Path | None:
    rustc = shutil.which("rustc")
    if rustc is None or not RATTLE_SRC.is_file():
        return None
    RATTLE_BIN.parent.mkdir(parents=True, exist_ok=True)
    cmd = [rustc, "-C", "opt-level=3", "-o", str(RATTLE_BIN), str(RATTLE_SRC)]
    built = subprocess.run(cmd, capture_output=True, text=True)
    if built.returncode != 0:
        raise RuntimeError(built.stderr or "rustc of Rattle dialect failed")
    return RATTLE_BIN


def _time_command(cmd: list[str], repeats: int) -> tuple[float, str]:
    started = time.perf_counter()
    stdout = ""
    for _ in range(repeats):
        proc = subprocess.run(cmd, capture_output=True, check=False, timeout=180)
        stdout = proc.stdout.decode("utf-8", errors="replace")
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace")
            raise RuntimeError(err or f"command failed: {cmd}")
    elapsed = time.perf_counter() - started
    return elapsed / repeats, stdout


def _parse_counts(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        if "\t" not in line:
            continue
        name, value = line.split("\t", 1)
        if name == "top_priority":
            continue
        out[name] = int(value)
    return out


def _python_cmd(hubs: Path, shipments: Path) -> list[str]:
    return [
        sys.executable,
        "-m",
        "ontology_pipeline_ops",
        "run",
        "--hubs",
        str(hubs),
        "--shipments",
        str(shipments),
        "--counts",
    ]


def _try_rattle_docker(hubs: Path, shipments: Path) -> dict[str, Any] | None:
    if shutil.which("docker") is None:
        return None
    ping = subprocess.run(["docker", "info"], capture_output=True)
    if ping.returncode != 0:
        return None
    image = "ghcr.io/nwnuyhs/rattle"
    crate = "rattle/delay_loop"
    hubs_rel = hubs.relative_to(ROOT).as_posix()
    ship_rel = shipments.relative_to(ROOT).as_posix()
    cmd = [
        "docker",
        "run",
        "--rm",
        "--platform",
        "linux/amd64",
        "-v",
        f"{ROOT}:/work",
        "-w",
        "/work",
        image,
        "rattle-run",
        "--release",
        crate,
        "--",
        hubs_rel,
        ship_rel,
        "--counts",
    ]
    try:
        elapsed, stdout = _time_command(cmd, 1)
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return None
    return {
        "engine": "rattle-run (docker linux/amd64, unproved)",
        "seconds": elapsed,
        "counts": _parse_counts(stdout),
    }


def _public_ready() -> bool:
    shipments = DATA_DIR / "shipments.csv"
    hubs = DATA_DIR / "hubs.csv"
    if not shipments.is_file() or not hubs.is_file():
        return False
    with shipments.open(encoding="utf-8") as handle:
        rows = sum(1 for line in handle if line.strip()) - 1
    return rows >= 1000


def run_bench(n: int = DEFAULT_N, repeats: int = 3) -> dict[str, Any]:
    source = "generated"
    if _public_ready():
        source = "public"
        with (DATA_DIR / "shipments.csv").open(encoding="utf-8") as handle:
            n = sum(1 for line in handle if line.strip()) - 1
        expected = {"rows": n, "source": source}
    else:
        expected = write_dataset(DATA_DIR, n)
    hubs = DATA_DIR / "hubs.csv"
    shipments = DATA_DIR / "shipments.csv"
    py_seconds, py_out = _time_command(_python_cmd(hubs, shipments), repeats)
    runs: list[dict[str, Any]] = [
        {
            "engine": "python",
            "seconds": py_seconds,
            "rows_per_sec": n / py_seconds if py_seconds else None,
            "counts": _parse_counts(py_out),
        }
    ]
    cpp = _compile_cpp()
    if cpp is not None:
        sec, stdout = _time_command(
            [str(cpp), str(hubs), str(shipments), "--counts"], repeats
        )
        runs.append(
            {
                "engine": "c++",
                "seconds": sec,
                "rows_per_sec": n / sec if sec else None,
                "counts": _parse_counts(stdout),
            }
        )
    native = _compile_rattle_host()
    if native is not None:
        sec, stdout = _time_command(
            [str(native), str(hubs), str(shipments), "--counts"], repeats
        )
        runs.append(
            {
                "engine": "rattle (rustc of dialect source)",
                "seconds": sec,
                "rows_per_sec": n / sec if sec else None,
                "counts": _parse_counts(stdout),
            }
        )
    rattle = _try_rattle_docker(hubs, shipments)
    if rattle is not None:
        sec = float(rattle["seconds"])
        rattle["rows_per_sec"] = n / sec if sec else None
        runs.append(rattle)
    host_runs = [run for run in runs if not str(run["engine"]).startswith("rattle-run")]
    faster = min(host_runs, key=lambda run: float(run["seconds"]))
    return {
        "n": n,
        "repeats": repeats,
        "dataset": source,
        "expected": expected,
        "runs": runs,
        "faster": faster["engine"],
        "note": (
            "Same hubs.csv and shipments.csv for every engine. "
            "Delay when actual_hours - eta_hours > 0. "
            "Rattle's compiler targets x86-64 Linux; on this laptop the "
            "host Rattle row is rustc of the dialect source."
        ),
    }


def write_html(report: dict[str, Any], path: Path) -> Path:
    rows = []
    for run in report["runs"]:
        rps = run.get("rows_per_sec")
        rps_s = f"{rps:,.0f}" if isinstance(rps, float) else "—"
        rows.append(
            f"<tr><td>{run['engine']}</td><td>{run['seconds']*1000:.1f} ms</td>"
            f"<td>{rps_s}</td></tr>"
        )
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Nordkai bench</title>
  <style>
{fstring_css_bench()}
  </style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div>
        <div class="brand">Nordkai Logistics · bench</div>
        <h1>Bench — {report['n']} {report.get('dataset', 'generated')} shipments</h1>
        <p class="lead">{report['note']}</p>
      </div>
    </header>
    <section class="card">
      <h2>Host engine ranking</h2>
      <p class="note">Faster on this run: <strong>{report['faster']}</strong></p>
      <div class="table-scroll">
      <table>
        <thead><tr><th>Engine</th><th>Mean wall time</th><th>Rows / s</th></tr></thead>
        <tbody>
{''.join(rows)}
        </tbody>
      </table>
      </div>
    </section>
  </div>
</body>
</html>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


def write_json(report: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def default_html_path() -> Path:
    return DEMO_OUT / "bench.html"
