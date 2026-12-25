from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "fixtures" / "sources"
GOLDEN = ROOT / "fixtures" / "evals" / "golden.json"
DEMO_OUT = ROOT / ".demo-output"
