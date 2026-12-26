#!/usr/bin/env python3
"""Drive the local Shiny workbench with Playwright and capture README shots.

Starts the app on a free port, waits for the hero, takes desktop and phone
screenshots, runs one search + drill-down interaction, then stops the server.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for(port: int, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.3)
    raise SystemExit(f"workbench did not answer on port {port}")


def main() -> int:
    from playwright.sync_api import sync_playwright

    port = free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "shiny",
            "run",
            "app/app.py",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        wait_for(port)
        url = f"http://127.0.0.1:{port}/"
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_selector(".wb-hero", timeout=20_000)
            page.wait_for_selector('[data-card="drilldown"]', timeout=20_000)
            page.wait_for_timeout(1200)
            SHOTS.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(SHOTS / "workbench.png"), full_page=True)
            page.fill("#search", "Rotterdam")
            page.wait_for_timeout(1400)
            view = page.locator(".wb-view-count").inner_text()
            print(f"search Rotterdam -> {view}")
            page.select_option("#shipment", "SHP-1004")
            page.wait_for_timeout(1400)
            drill = page.locator('[data-card="drilldown"]').inner_text()
            print("drill SHP-1004 -> " + drill.splitlines()[0])
            page.set_viewport_size({"width": 390, "height": 844})
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_selector(".wb-hero", timeout=20_000)
            page.wait_for_timeout(900)
            page.wait_for_selector(".wb-hero", timeout=20_000)
            page.wait_for_timeout(1000)
            if page.locator(".sidebar").count() > 0 and page.locator(".sidebar").first.is_visible():
                toggle = page.locator(".bslib-sidebar-layout .collapse-toggle")
                if toggle.count() > 0:
                    toggle.first.click()
                    page.wait_for_timeout(700)
            metrics = page.evaluate(
                "() => ({scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth,"
                "cards: document.querySelectorAll('[data-card]').length,"
                "sidebarVisible: !!document.querySelector('.sidebar')?.getBoundingClientRect().width})"
            )
            print(f"mobile metrics -> {metrics}")
            page.screenshot(path=str(SHOTS / "workbench-mobile.png"), full_page=True)
            browser.close()
    finally:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass
    print(f"wrote {SHOTS / 'workbench.png'}")
    print(f"wrote {SHOTS / 'workbench-mobile.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
