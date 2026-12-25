from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "fixtures" / "sources"


@pytest.fixture
def hubs_csv() -> Path:
    return SOURCES / "hubs.csv"


@pytest.fixture
def shipments_csv() -> Path:
    return SOURCES / "shipments.csv"
