"""Reusable UI components, theme styles, SVG icons, and tables for PIPELINE IQ."""

from datetime import datetime
import html
from typing import Any

import pandas as pd
import streamlit as st

from app.analytics import format_duration
from app.deployment import format_deployment_status

SVG_ICONS: dict[str, str] = {
    "logo": (
        '<svg width="28" height="28" viewBox="0 0 28 28" fill="none" '
        'xmlns="http://www.w3.org/2000/svg">'
        '<rect width="28" height="28" rx="8" fill="url(#piqGrad)"/>'
        '<path d="M7 14.5H10.5L12.5 9.5L15.5 18.5L17.5 14.5H21" stroke="white" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<defs><linearGradient id="piqGrad" x1="0" y1="0" x2="28" y2="28" '
        'gradientUnits="userSpaceOnUse">'
        '<stop stop-color="#3B82F6"/><stop offset="1" stop-color="#1D4ED8"/>'
        '</linearGradient></defs></svg>'
    ),
    "builds": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/>'
        '<rect x="14" y="14" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>'
        '</svg>'
    ),
    "success": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/>'
        '<polyline points="22 4 12 14.01 9 11.01"/></svg>'
    ),
    "failure": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/>'
        '<line x1="9" y1="9" x2="15" y2="15"/></svg>'
    ),
    "rate": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>'
    ),
    "clock": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>'
    ),
    "deploy": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 2L2 7l10 5 10-5-10-5z"/>'
        '<path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>'
    ),
    "empty": (
        '<svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#3B82F6" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>'
        '<polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>'
    ),
    "git": (
        '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<line x1="6" y1="3" x2="6" y2="15"/><circle cx="18" cy="6" r="3"/>'
        '<circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>'
    ),
}


def inject_theme_css() -> None:
    """Inject premium Linear/Vercel/Datadog inspired dark CSS styling."""
    st.markdown(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

.stApp {
    background: radial-gradient(circle at 18% 0%, rgba(37, 99, 235, 0.08), transparent 42%),
                linear-gradient(180deg, #070B12 0%, #090E17 100%);
    color: #E2E8F0;
}

header[data-testid="stHeader"] {
    background: transparent !important;
}

#MainMenu, footer, [data-testid="stToolbar"] {
    visibility: hidden;
}

.block-container {
    padding-top: 1.5rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1400px;
}

section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0B101B 0%, #080C15 100%);
    border-right: 1px solid #1E293B;
}

section[data-testid="stSidebar"] .block-container {
    padding-top: 1.25rem !important;
}

/* Sidebar Brand Card */
.piq-brand {
    display: flex;
    align-items: center;
    gap: 0.72rem;
    padding: 0.35rem 0.2rem 0.85rem 0.2rem;
    border-bottom: 1px solid rgba(148, 163, 184, 0.12);
    margin-bottom: 0.9rem;
}
.piq-brand-name {
    font-size: 1.05rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: #F8FAFC;
    line-height: 1.1;
}
.piq-brand-sub {
    font-size: 0.71rem;
    color: #64748B;
    margin-top: 0.16rem;
}

/* Sidebar Repo & Status Panels */
.piq-side-card {
    background: rgba(15, 23, 42, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 10px;
    padding: 0.78rem 0.88rem;
    margin-bottom: 0.85rem;
}
.piq-side-label {
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #64748B;
    margin-bottom: 0.35rem;
    font-weight: 600;
}
.piq-side-repo {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    color: #E2E8F0;
    word-break: break-all;
}
.piq-side-repo a {
    color: #60A5FA;
    text-decoration: none;
}
.piq-side-repo a:hover {
    text-decoration: underline;
}
.piq-conn-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 0.78rem;
    color: #CBD5E1;
    margin-top: 0.45rem;
}
.piq-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 0.4rem;
}
.piq-dot-ok { background-color: #22C55E; box-shadow: 0 0 8px rgba(34, 197, 94, 0.7); }
.piq-dot-warn { background-color: #EAB308; box-shadow: 0 0 8px rgba(234, 179, 8, 0.6); }
.piq-dot-err { background-color: #EF4444; box-shadow: 0 0 8px rgba(239, 68, 68, 0.6); }

/* Sidebar Nav Radio Styling */
div[data-testid="stSidebar"] div[role="radiogroup"] {
    gap: 0.25rem;
}
div[data-testid="stSidebar"] div[role="radiogroup"] label {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0.46rem 0.68rem;
    transition: all 0.15s ease;
    margin-bottom: 0.1rem;
}
div[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
    background: rgba(59, 130, 246, 0.08);
    border-color: rgba(59, 130, 246, 0.2);
}
div[data-testid="stSidebar"] div[role="radiogroup"] label[data-checked="true"],
div[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(90deg, rgba(59, 130, 246, 0.18) 0%, rgba(37, 99, 235, 0.06) 100%);
    border-color: rgba(59, 130, 246, 0.45);
    color: #F8FAFC;
}

/* Primary Buttons */
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #2563EB 0%, #3B82F6 100%);
    border: 1px solid rgba(96, 165, 250, 0.4);
    color: #FFFFFF;
    font-weight: 600;
    border-radius: 8px;
    transition: all 0.16s ease;
}
.stButton > button[kind="primary"]:hover {
    box-shadow: 0 0 18px rgba(59, 130, 246, 0.35);
    transform: translateY(-1px);
}
.stButton > button[kind="secondary"] {
    background: #111827;
    border: 1px solid #263244;
    color: #E2E8F0;
    border-radius: 8px;
}
.stButton > button[kind="secondary"]:hover {
    border-color: #3B82F6;
    color: #FFFFFF;
}

/* Top Page Header */
.piq-page-header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 1.05rem 1.3rem;
    background: linear-gradient(135deg, rgba(17, 24, 39, 0.92) 0%, rgba(13, 19, 31, 0.96) 100%);
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 12px;
    margin-bottom: 1.15rem;
}
.piq-page-title {
    font-size: 1.32rem;
    font-weight: 700;
    color: #F8FAFC;
    letter-spacing: -0.02em;
    margin: 0;
}
.piq-page-meta {
    font-size: 0.8rem;
    color: #94A3B8;
    margin-top: 0.25rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    align-items: center;
}
.piq-chip {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.16rem 0.55rem;
    border-radius: 6px;
    background: rgba(30, 41, 59, 0.85);
    border: 1px solid rgba(148, 163, 184, 0.18);
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.74rem;
    color: #CBD5E1;
}

/* KPI Cards */
.piq-kpi {
    background: linear-gradient(180deg, rgba(17, 24, 39, 0.95) 0%, rgba(11, 16, 27, 0.98) 100%);
    border: 1px solid rgba(148, 163, 184, 0.13);
    border-radius: 12px;
    padding: 1rem 1.1rem;
    margin-bottom: 0.75rem;
    transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    position: relative;
    overflow: hidden;
}
.piq-kpi:hover {
    transform: translateY(-2px);
    border-color: rgba(59, 130, 246, 0.45);
    box-shadow: 0 8px 24px rgba(2, 6, 23, 0.45);
}
.piq-kpi-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.65rem;
}
.piq-kpi-label {
    font-size: 0.76rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #94A3B8;
}
.piq-kpi-icon {
    width: 30px;
    height: 30px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    background: rgba(59, 130, 246, 0.12);
    color: #60A5FA;
    border: 1px solid rgba(59, 130, 246, 0.25);
}
.piq-kpi-icon.success { background: rgba(34, 197, 94, 0.12); color: #4ADE80; border-color: rgba(34, 197, 94, 0.25); }
.piq-kpi-icon.danger { background: rgba(239, 68, 68, 0.12); color: #F87171; border-color: rgba(239, 68, 68, 0.25); }
.piq-kpi-icon.warning { background: rgba(234, 179, 8, 0.12); color: #FACC15; border-color: rgba(234, 179, 8, 0.25); }
.piq-kpi-icon.info { background: rgba(56, 189, 248, 0.12); color: #38BDF8; border-color: rgba(56, 189, 248, 0.25); }

.piq-kpi-value {
    font-size: 1.72rem;
    font-weight: 700;
    color: #F8FAFC;
    letter-spacing: -0.02em;
    line-height: 1.15;
}
.piq-kpi-footer {
    margin-top: 0.45rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.75rem;
    color: #64748B;
}
.piq-trend-pos { color: #4ADE80; font-weight: 600; }
.piq-trend-neg { color: #F87171; font-weight: 600; }
.piq-trend-flat { color: #94A3B8; font-weight: 500; }

/* Section Headers */
.piq-section-title {
    font-size: 0.95rem;
    font-weight: 600;
    color: #F1F5F9;
    letter-spacing: -0.01em;
    margin: 0.65rem 0 0.55rem 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
}
.piq-section-sub {
    font-size: 0.76rem;
    font-weight: 400;
    color: #64748B;
}

/* Status Badges */
.piq-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.32rem;
    padding: 0.18rem 0.58rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.02em;
    white-space: nowrap;
}
.piq-badge-success { background: rgba(34, 197, 94, 0.14); color: #4ADE80; border: 1px solid rgba(34, 197, 94, 0.32); }
.piq-badge-danger { background: rgba(239, 68, 68, 0.14); color: #F87171; border: 1px solid rgba(239, 68, 68, 0.32); }
.piq-badge-running { background: rgba(59, 130, 246, 0.16); color: #60A5FA; border: 1px solid rgba(59, 130, 246, 0.38); }
.piq-badge-queued { background: rgba(234, 179, 8, 0.14); color: #FACC15; border: 1px solid rgba(234, 179, 8, 0.34); }
.piq-badge-gray { background: rgba(148, 163, 184, 0.12); color: #94A3B8; border: 1px solid rgba(148, 163, 184, 0.25); }

/* Custom SaaS Data Table */
.piq-table-wrap {
    background: #0D131F;
    border: 1px solid rgba(148, 163, 184, 0.14);
    border-radius: 12px;
    overflow-x: auto;
    margin-bottom: 1rem;
}
.piq-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.81rem;
    text-align: left;
}
.piq-table thead th {
    background: rgba(15, 23, 42, 0.95);
    color: #94A3B8;
    font-size: 0.71rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 0.72rem 0.85rem;
    border-bottom: 1px solid rgba(148, 163, 184, 0.14);
    white-space: nowrap;
}
.piq-table tbody td {
    padding: 0.68rem 0.85rem;
    border-bottom: 1px solid rgba(148, 163, 184, 0.08);
    color: #E2E8F0;
    vertical-align: middle;
}
.piq-table tbody tr {
    transition: background-color 0.12s ease;
}
.piq-table tbody tr:hover {
    background: rgba(59, 130, 246, 0.06);
}
.piq-table tbody tr:last-child td {
    border-bottom: none;
}
.piq-mono {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.76rem;
    color: #CBD5E1;
}
.piq-commit-msg {
    max-width: 240px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: #CBD5E1;
}
.piq-link {
    color: #60A5FA;
    text-decoration: none;
    font-weight: 500;
}
.piq-link:hover {
    text-decoration: underline;
    color: #93C5FD;
}

/* Timeline Activity Feed */
.piq-timeline-item {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 1rem;
    background: linear-gradient(180deg, rgba(17, 24, 39, 0.86) 0%, rgba(13, 19, 31, 0.92) 100%);
    border: 1px solid rgba(148, 163, 184, 0.12);
    border-left: 3px solid #3B82F6;
    border-radius: 10px;
    padding: 0.78rem 1rem;
    margin-bottom: 0.55rem;
    transition: border-color 0.15s ease;
}
.piq-timeline-item:hover {
    border-color: rgba(59, 130, 246, 0.45);
}
.piq-timeline-title {
    font-size: 0.86rem;
    font-weight: 600;
    color: #F1F5F9;
}
.piq-timeline-desc {
    font-size: 0.77rem;
    color: #94A3B8;
    margin-top: 0.22rem;
}

/* Empty State Card */
.piq-empty {
    background: linear-gradient(180deg, rgba(17, 24, 39, 0.72) 0%, rgba(11, 16, 27, 0.88) 100%);
    border: 1px dashed rgba(59, 130, 246, 0.3);
    border-radius: 12px;
    padding: 2rem 1.5rem;
    text-align: center;
    margin: 0.75rem 0 1.25rem 0;
}
.piq-empty-title {
    font-size: 1rem;
    font-weight: 600;
    color: #F1F5F9;
    margin-top: 0.65rem;
}
.piq-empty-body {
    font-size: 0.83rem;
    color: #94A3B8;
    max-width: 560px;
    margin: 0.4rem auto 0 auto;
    line-height: 1.5;
}
</style>
        """,
        unsafe_allow_html=True,
    )


def format_timestamp_utc(ts: str | None) -> str:
    """Format an ISO timestamp string into a clean UTC string."""
    if not ts:
        return "Never"
    try:
        parsed = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return parsed.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return str(ts)


def get_status_badge_html(status: str | None, conclusion: str | None) -> str:
    """Return colored status pill HTML matching Linear/Datadog status tokens."""
    status_norm = (status or "").strip().lower()
    conc_norm = (conclusion or "").strip().lower()

    if status_norm == "in_progress":
        return '<span class="piq-badge piq-badge-running">In Progress</span>'
    if status_norm in {"queued", "waiting", "pending", "requested"}:
        return f'<span class="piq-badge piq-badge-queued">{html.escape(status_norm.title())}</span>'
    if conc_norm == "success":
        return '<span class="piq-badge piq-badge-success">Success</span>'
    if conc_norm == "failure":
        return '<span class="piq-badge piq-badge-danger">Failed</span>'
    if conc_norm == "cancelled":
        return '<span class="piq-badge piq-badge-gray">Cancelled</span>'
    if conc_norm in {"skipped", "timed_out", "neutral"}:
        label = conc_norm.replace("_", " ").title()
        return f'<span class="piq-badge piq-badge-gray">{html.escape(label)}</span>'
    fallback = (conc_norm or status_norm or "unknown").replace("_", " ").title()
    return f'<span class="piq-badge piq-badge-gray">{html.escape(fallback)}</span>'


def get_deployment_badge_html(state: str | None) -> str:
    """Return colored deployment badge HTML."""
    norm = (state or "unknown").strip().lower()
    label = html.escape(format_deployment_status(norm))
    if norm == "success":
        return f'<span class="piq-badge piq-badge-success">{label}</span>'
    if norm in {"failure", "error"}:
        return f'<span class="piq-badge piq-badge-danger">{label}</span>'
    if norm == "in_progress":
        return f'<span class="piq-badge piq-badge-running">{label}</span>'
    if norm in {"pending", "queued", "waiting"}:
        return f'<span class="piq-badge piq-badge-queued">{label}</span>'
    return f'<span class="piq-badge piq-badge-gray">{label}</span>'


def render_page_header(
    title: str,
    repo_full_name: str,
    last_sync_at: str | None,
) -> None:
    """Render a consistent top header bar."""
    sync_str = format_timestamp_utc(last_sync_at)
    st.markdown(
        f'<div class="piq-page-header">'
        f'<div><div class="piq-page-title">{html.escape(title)}</div>'
        f'<div class="piq-page-meta">'
        f'<span class="piq-chip">{SVG_ICONS["git"]} {html.escape(repo_full_name)}</span>'
        f'<span>Last Sync: <strong>{html.escape(sync_str)}</strong></span>'
        f'</div></div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    description: str,
    icon_key: str = "builds",
    variant: str = "",
    trend: dict[str, Any] | None = None,
) -> None:
    """Render a single SaaS KPI card with icon, value, label, and optional trend."""
    icon_svg = SVG_ICONS.get(icon_key, SVG_ICONS["builds"])
    trend_html = ""
    if trend and trend.get("label"):
        sentiment = trend.get("sentiment", "neutral")
        cls = (
            "piq-trend-pos"
            if sentiment == "positive"
            else ("piq-trend-neg" if sentiment == "negative" else "piq-trend-flat")
        )
        trend_html = f'<span class="{cls}">{html.escape(str(trend["label"]))}</span>'

    st.markdown(
        f'<div class="piq-kpi">'
        f'<div class="piq-kpi-top">'
        f'<span class="piq-kpi-label">{html.escape(label)}</span>'
        f'<span class="piq-kpi-icon {variant}">{icon_svg}</span>'
        f'</div>'
        f'<div class="piq-kpi-value">{html.escape(value)}</div>'
        f'<div class="piq-kpi-footer"><span>{html.escape(description)}</span>{trend_html}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, description: str) -> None:
    """Render a clean SaaS empty-state panel."""
    st.markdown(
        f'<div class="piq-empty">'
        f'<div>{SVG_ICONS["empty"]}</div>'
        f'<div class="piq-empty-title">{html.escape(title)}</div>'
        f'<div class="piq-empty-body">{html.escape(description)}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_pipeline_runs_table(df: pd.DataFrame) -> None:
    """Render the styled HTML workflow execution table with colored status badges."""
    if df.empty:
        render_empty_state(
            "No pipeline runs match your filters",
            "Adjust the workflow, branch, status, or date range filters to inspect other runs.",
        )
        return

    rows_html: list[str] = []
    for _, row in df.iterrows():
        wf_name = html.escape(str(row.get("workflow_name") or "Unnamed Workflow"))
        run_id = html.escape(str(row.get("id") or "-"))
        branch = html.escape(str(row.get("branch") or "unknown"))
        commit_msg = str(row.get("commit_message") or "").strip()
        if not commit_msg:
            sha = str(row.get("commit_sha") or "")[:7]
            commit_msg = f"Commit {sha}" if sha else "-"
        commit_msg_esc = html.escape(commit_msg)
        badge_html = get_status_badge_html(row.get("status"), row.get("conclusion"))
        event_val = html.escape(str(row.get("event") or "-"))
        started_str = html.escape(format_timestamp_utc(row.get("started_at") or row.get("created_at")))
        completed_str = (
            html.escape(format_timestamp_utc(row.get("updated_at")))
            if str(row.get("status") or "").lower() == "completed"
            else "In progress"
        )
        duration_str = html.escape(format_duration(row.get("duration_seconds")))
        url = str(row.get("html_url") or "").strip()
        link_html = (
            f'<a class="piq-link" href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">Open Run</a>'
            if url
            else "-"
        )

        rows_html.append(
            f"<tr>"
            f"<td><strong>{wf_name}</strong></td>"
            f'<td class="piq-mono">#{run_id}</td>'
            f'<td><span class="piq-chip">{branch}</span></td>'
            f'<td><div class="piq-commit-msg" title="{commit_msg_esc}">{commit_msg_esc}</div></td>'
            f"<td>{badge_html}</td>"
            f'<td class="piq-mono">{event_val}</td>'
            f'<td class="piq-mono">{started_str}</td>'
            f'<td class="piq-mono">{completed_str}</td>'
            f'<td class="piq-mono">{duration_str}</td>'
            f"<td>{link_html}</td>"
            f"</tr>"
        )

    table_html = (
        '<div class="piq-table-wrap"><table class="piq-table">'
        "<thead><tr>"
        "<th>Workflow Name</th><th>Run ID</th><th>Branch</th><th>Commit Message</th>"
        "<th>Status</th><th>Trigger Event</th><th>Started Time</th>"
        "<th>Completion Time</th><th>Duration</th><th>GitHub Link</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_deployments_table(df: pd.DataFrame) -> None:
    """Render the styled HTML deployment history table."""
    rows_html: list[str] = []
    for _, row in df.iterrows():
        dep_id = html.escape(str(row.get("id") or "-"))
        env = html.escape(str(row.get("environment") or "unknown"))
        ref = html.escape(str(row.get("ref") or "-"))
        short_sha = html.escape(str(row.get("short_sha") or "-"))
        badge = get_deployment_badge_html(row.get("latest_status"))
        creator = html.escape(str(row.get("creator") or "-"))
        desc = html.escape(str(row.get("status_description") or row.get("description") or "-"))
        created = html.escape(format_timestamp_utc(row.get("created_at")))
        updated = html.escape(format_timestamp_utc(row.get("status_updated_at") or row.get("updated_at")))
        url = str(row.get("target_url") or "").strip()
        link_html = (
            f'<a class="piq-link" href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">Inspect</a>'
            if url
            else "-"
        )

        rows_html.append(
            f"<tr>"
            f'<td class="piq-mono">#{dep_id}</td>'
            f'<td><span class="piq-chip">{env}</span></td>'
            f'<td class="piq-mono">{ref}</td>'
            f'<td class="piq-mono">{short_sha}</td>'
            f"<td>{badge}</td>"
            f"<td>{creator}</td>"
            f'<td><div class="piq-commit-msg" title="{desc}">{desc}</div></td>'
            f'<td class="piq-mono">{created}</td>'
            f'<td class="piq-mono">{updated}</td>'
            f"<td>{link_html}</td>"
            f"</tr>"
        )

    table_html = (
        '<div class="piq-table-wrap"><table class="piq-table">'
        "<thead><tr>"
        "<th>Deployment ID</th><th>Environment</th><th>Ref</th><th>Commit</th>"
        "<th>Status</th><th>Creator</th><th>Description</th>"
        "<th>Created At</th><th>Status Updated</th><th>Target</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)
