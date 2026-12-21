"""Sidebar "Export PDF report" button and the dialog where the advisor picks the report's sections."""

from __future__ import annotations

import streamlit as st

from dashboard.context import Context
from dashboard.report import OPTIONAL_SECTIONS, build_pdf, file_name

ALWAYS_INCLUDED = ("Portfolio allocations (category mix and fund weights)",
                   "Growth chart with key statistics vs the benchmark")


@st.dialog("Export PDF report", width="medium")
def _export_dialog(ctx: Context) -> None:
    st.markdown("**Always included**")
    for item in ALWAYS_INCLUDED:
        st.markdown(f":material/check: {item}")

    st.markdown("**Optional sections**")
    chosen = []
    for s in OPTIONAL_SECTIONS:
        reason = s.unavailable(ctx)
        on = st.checkbox(s.label, value=not reason, key=f"report_{s.key}", disabled=bool(reason),
                         help=f"Not available: {reason}." if reason else None)
        if on and not reason:
            chosen.append(s.key)

    prepared_for = st.text_input("Prepared for (optional)", key="report_for", max_chars=80,
                                 placeholder="e.g. client or household name")
    notes = st.text_area("Advisor notes (optional)", key="report_notes", max_chars=1500, height=90,
                         placeholder="Shown under the report settings on the first page")
    st.caption(f"{len(ctx.port_names)} portfolio(s) and {ctx.bm_name}, using the current period and settings.")
    st.download_button("Download PDF", type="primary", icon=":material/download:", width="stretch",
                       data=lambda: build_pdf(ctx, chosen, prepared_for=prepared_for, notes=notes),
                       file_name=file_name(ctx, prepared_for), mime="application/pdf", on_click="ignore",
                       key="report_download")


def export_button(ctx: Context) -> None:
    """The button that opens the export dialog; disabled until at least one portfolio adds up to 100%."""
    if st.button("Export PDF report", icon=":material/picture_as_pdf:", width="stretch", key="report_open",
                 disabled=not ctx.port_names,
                 help="Choose the charts to include and download a PDF for the client."
                 if ctx.port_names else "Finish a portfolio (weights adding up to 100%) to export a report."):
        _export_dialog(ctx)
