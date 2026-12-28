#!/usr/bin/env python3
"""Refresh docs/screenshots from demo output (report HTML + CLI text)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "screenshots"
DEMO_HTML = ROOT / ".demo-output" / "report.html"


def _chrome() -> str | None:
    for candidate in (
        shutil.which("chromium"),
        shutil.which("google-chrome"),
        shutil.which("chromium-browser"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def screenshot_html(html: Path, png: Path, width: int = 1280, height: int = 900) -> None:
    chrome = _chrome()
    if chrome is None:
        raise SystemExit("no Chrome/Chromium for HTML screenshot")
    png.parent.mkdir(parents=True, exist_ok=True)
    url = html.resolve().as_uri()
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        f"--window-size={width},{height}",
        f"--screenshot={png}",
        url,
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def screenshot_cli(png: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "ontology_pipeline_ops", "run"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    extras = []
    for cmd in ("schema", "validate", "explain", "export --format turtle"):
        extra = subprocess.run(
            [sys.executable, "-m", "ontology_pipeline_ops", *cmd.split()],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        extras.append(f"$ ontology_pipeline_ops {cmd}\n{extra.stdout.strip()}")
    text = proc.stdout.strip() + "\n\n" + "\n\n".join(extras)
    cli_html = ROOT / ".demo-output" / "cli-snapshot.html"
    cli_html.parent.mkdir(parents=True, exist_ok=True)
    escaped = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    css_path = ROOT / "src" / "ontology_pipeline_ops" / "dashboard_theme.css"
    css = css_path.read_text(encoding="utf-8") if css_path.is_file() else ""
    cli_html.write_text(
        f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"/>
<style>
{css}
body {{ padding: 1.4rem; }}
</style></head><body>
<div class="shell">
  <header class="topbar">
    <div>
      <div class="brand">Nordkai Logistics · CLI</div>
      <h1>Operator run</h1>
    </div>
  </header>
  <div class="cli-window">
    <div class="cli-chrome"><i style="background:#b91c1c"></i><i style="background:#c2410c"></i><i style="background:#0f766e"></i></div>
    <pre>{escaped}</pre>
  </div>
</div>
</body></html>
""",
        encoding="utf-8",
    )
    screenshot_html(cli_html, png, width=1280, height=1180)


def main() -> int:
    subprocess.run(
        [sys.executable, "-m", "ontology_pipeline_ops", "demo"],
        cwd=ROOT,
        check=False,
    )
    if not DEMO_HTML.is_file():
        raise SystemExit("run demo first — missing .demo-output/report.html")
    screenshot_html(DEMO_HTML, DOCS / "report.png", width=1400, height=920)
    screenshot_cli(DOCS / "cli.png")
    print(f"wrote {DOCS / 'report.png'}")
    print(f"wrote {DOCS / 'cli.png'}")
    bench_html = ROOT / ".demo-output" / "bench.html"
    if bench_html.is_file():
        screenshot_html(bench_html, DOCS / "bench.png", width=1400, height=920)
        print(f"wrote {DOCS / 'bench.png'}")
    capture = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "capture_workbench.py")],
        cwd=ROOT,
        check=False,
    )
    return capture.returncode


if __name__ == "__main__":
    raise SystemExit(main())