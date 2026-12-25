"""Escape dashboard CSS for inclusion in HTML f-strings."""

from __future__ import annotations

from ontology_pipeline_ops.dashboard_theme import DASHBOARD_CSS

_LAYOUT = """
@media (min-width: 421px) {
  .kpis { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
.kpis { margin-bottom: 1.1rem; }
.tile {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 0.85rem 0.95rem;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06);
  border-top: 3px solid var(--accent);
}
.tile .label { display: block; color: var(--muted); font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; }
.tile .value { display: block; margin-top: 0.3rem; font-size: 1.55rem; font-weight: 700; }
.tile.good .value { color: var(--teal); }
.tile.warn .value { color: var(--amber); }
.tile.bad .value { color: var(--red); }
.tile.neutral .value { color: var(--text); }
tr.ontime td.status { color: var(--teal); }
tr.delayed td.status { color: var(--red); }
td.sla { color: var(--amber); font-weight: 600; }
td.hot { color: var(--red); font-weight: 600; }
tr.quarantine td { color: var(--red); }
p.note { color: var(--muted); margin: 0.8rem 0 0; }
@media (max-width: 420px) {
  .kpis { grid-template-columns: 1fr 1fr !important; }
}
"""


_BENCH = """
strong { color: var(--accent-alt); }
table {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 8px;
  overflow: hidden;
}
"""


def fstring_css() -> str:
    # Interpolated into an f-string; do not double braces here.
    return DASHBOARD_CSS + _LAYOUT


def fstring_css_bench() -> str:
    return DASHBOARD_CSS + _BENCH