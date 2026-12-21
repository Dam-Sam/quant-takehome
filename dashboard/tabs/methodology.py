"""Methodology tab: the docs in docs/methodology, one sub-tab per file."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from dashboard.context import Context

DOCS = Path(__file__).resolve().parents[2] / "docs" / "methodology"
SECTIONS = {"Assumptions": "ASSUMPTIONS.md", "Calculations": "CALCULATIONS.md", "Tests": "TESTS.md",
            "Asset types": "ASSET_TYPES.md"}


def render(ctx: Context | None = None) -> None:
    for tab, (title, file) in zip(st.tabs(list(SECTIONS)), SECTIONS.items()):
        with tab:
            doc = DOCS / file
            text = doc.read_text() if doc.exists() else f"{file} not found."
            # The tab label already names the section; drop the document's own top heading.
            st.markdown(text.removeprefix(f"## {title}\n").lstrip())
