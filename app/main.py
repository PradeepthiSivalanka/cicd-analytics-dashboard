"""PIPELINE IQ — CI/CD Pipeline Analytics & Observability Streamlit application."""

from datetime import date, timedelta
import html
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.analytics import (
    calculate_metric_trends,
    calculate_metrics,
    daily_build_trends,
    detect_status_changes,
    duration_trends,
    filter_by_date_range,
    filter_workflow_runs,
    format_duration,
    outcome_breakdown,
    repository_activity_analytics,
    workflow_execution_trends,
    workflow_runs_to_dataframe,
    workflow_summary,
)
from app.config import AppConfig, get_config
from app.database import (
    get_deployments,
    get_sync_history,
    get_sync_metadata,
    get_workflow_runs,
    init_db,
    update_sync_metadata,
    upsert_deployments,
    upsert_workflow_runs,
)
from app.deployment import (
    calculate_deployment_summary,
    deployments_to_dataframe,
    filter_deployments,
)
from app.github_service import GitHubAPIError, GitHubService
from app.ui_components import (
    SVG_ICONS,
    format_timestamp_utc,
    get_deployment_badge_html,
    get_status_badge_html,
    inject_theme_css,
    render_deployments_table,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_pipeline_runs_table,
)

NAV_PAGES = [
    "Overview",
    "Pipeline Runs",
    "Analytics",
    "Deployments",
    "Activity Logs",
]

DATE_PRESETS = [
    "All time",
    "Last 7 days",
    "Last 30 days",
    "Last 90 days",
    "Custom date range",
]

PLOTLY_LAYOUT_BASE: dict[str, Any] = {
    "template": "plotly_dark",
    "paper_bgcolor": "rgba(13, 19, 31, 0.9)",
    "plot_bgcolor": "rgba(13, 19, 31, 0.9)",
    "font": {"family": "Inter, sans-serif", "color": "#CBD5E1", "size": 12},
    "margin": {"l": 24, "r": 20, "t": 32, "b": 32},
    "xaxis": {"gridcolor": "rgba(148, 163, 184, 0.1)", "zeroline": False},
    "yaxis": {"gridcolor": "rgba(148, 163, 184, 0.1)", "zeroline": False},
}


def _sync_github_data(config: AppConfig) -> tuple[bool, str]:
    """Validate repo, fetch paginated GitHub data, and persist to SQLite."""
    db_path = config.resolved_database_path
    service = GitHubService(
        owner=config.github_owner,
        repo=config.github_repo,
        token=config.github_token,
        timeout=config.request_timeout,
    )

    try:
        repo_meta = service.validate_repository()
        runs = service.fetch_workflow_runs(per_page=100, max_pages=5)
        deployments = service.fetch_deployments(per_page=50, max_pages=3)

        runs_saved = upsert_workflow_runs(db_path, runs)
        deployments_saved = upsert_deployments(db_path, deployments)

        update_sync_metadata(
            db_path=db_path,
            repo_full_name=config.repo_full_name,
            status="success",
            workflow_runs_count=runs_saved,
            deployments_count=deployments_saved,
            error_message=None,
        )
        return (
            True,
            f"Synchronized {runs_saved} workflow run(s) and {deployments_saved} deployment(s) "
            f"from {repo_meta['full_name']}.",
        )
    except GitHubAPIError as exc:
        update_sync_metadata(
            db_path=db_path,
            repo_full_name=config.repo_full_name,
            status="error",
            workflow_runs_count=0,
            deployments_count=0,
            error_message=exc.message,
        )
        return False, exc.message
    except Exception as exc:
        error_msg = f"Unexpected synchronization error: {exc}"
        update_sync_metadata(
            db_path=db_path,
            repo_full_name=config.repo_full_name,
            status="error",
            workflow_runs_count=0,
            deployments_count=0,
            error_message=error_msg,
        )
        return False, error_msg


def _render_sidebar(config: AppConfig, sync_meta: dict[str, Any] | None) -> tuple[str, bool]:
    """Render PIPELINE IQ branding, navigation, repo info, and sync controls."""
    with st.sidebar:
        st.markdown(
            f'<div class="piq-brand">'
            f'{SVG_ICONS["logo"]}'
            f'<div><div class="piq-brand-name">PIPELINE IQ</div>'
            f'<div class="piq-brand-sub">CI/CD Pipeline Analytics &amp; Observability</div>'
            f'</div></div>',
            unsafe_allow_html=True,
        )

        st.markdown('<div class="piq-side-label">Navigation</div>', unsafe_allow_html=True)
        selected_page = st.radio(
            "Navigation",
            NAV_PAGES,
            label_visibility="collapsed",
        )

        st.markdown('<div class="piq-side-label" style="margin-top:0.8rem;">Repository</div>', unsafe_allow_html=True)
        last_sync_str = format_timestamp_utc(sync_meta.get("last_sync_at") if sync_meta else None)
        sync_status = (sync_meta.get("status") if sync_meta else None) or "pending"

        if not config.has_token:
            dot_cls = "piq-dot-warn"
            conn_label = "Public Mode (No Token)"
        elif sync_status == "error":
            dot_cls = "piq-dot-err"
            conn_label = "Sync Error"
        elif sync_status == "success":
            dot_cls = "piq-dot-ok"
            conn_label = "Connected"
        else:
            dot_cls = "piq-dot-ok"
            conn_label = "Token Ready"

        st.markdown(
            f'<div class="piq-side-card">'
            f'<div class="piq-side-repo">{SVG_ICONS["git"]} '
            f'<a href="{html.escape(config.repo_url)}" target="_blank" rel="noopener noreferrer">'
            f'{html.escape(config.repo_full_name)}</a></div>'
            f'<div class="piq-conn-row"><span>Status</span>'
            f'<span><span class="piq-dot {dot_cls}"></span>{html.escape(conn_label)}</span></div>'
            f'<div class="piq-conn-row"><span>Last Sync</span>'
            f'<span class="piq-mono">{html.escape(last_sync_str)}</span></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        sync_clicked = st.button(
            "Sync GitHub Data",
            type="primary",
            use_container_width=True,
            key="sidebar_sync_btn",
        )

        if not config.has_token:
            st.caption("Configure GITHUB_TOKEN in .env for private repos and 5,000 req/hr.")

        if sync_meta and sync_meta.get("error_message"):
            st.error(sync_meta["error_message"])

    return selected_page, sync_clicked


def _render_date_filter_controls(key_prefix: str) -> tuple[str, date | None, date | None]:
    """Render shared date preset and optional custom date range selectors."""
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        preset = st.selectbox(
            "Date Range",
            DATE_PRESETS,
            index=0,
            key=f"{key_prefix}_date_preset",
        )
    start_d: date | None = None
    end_d: date | None = None
    if preset == "Custom date range":
        today = date.today()
        with col2:
            start_d = st.date_input(
                "Start Date",
                value=today - timedelta(days=30),
                key=f"{key_prefix}_start_date",
            )
        with col3:
            end_d = st.date_input(
                "End Date",
                value=today,
                key=f"{key_prefix}_end_date",
            )
    return preset, start_d, end_d


def _render_overview_page(
    config: AppConfig,
    runs: list[dict[str, Any]],
    deployments: list[dict[str, Any]],
    sync_meta: dict[str, Any] | None,
) -> bool:
    """Render the Overview homepage with KPIs, preview charts, and recent runs."""
    h_col1, h_col2 = st.columns([5, 1])
    with h_col1:
        render_page_header(
            "Pipeline Overview",
            config.repo_full_name,
            sync_meta.get("last_sync_at") if sync_meta else None,
        )
    with h_col2:
        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
        refresh_clicked = st.button(
            "Refresh Data",
            type="secondary",
            use_container_width=True,
            key="overview_refresh_btn",
        )

    runs_df = workflow_runs_to_dataframe(runs)
    metrics = calculate_metrics(runs_df)
    trends = calculate_metric_trends(runs_df)
    dep_summary = calculate_deployment_summary(deployments)

    r1c1, r1c2, r1c3 = st.columns(3)
    with r1c1:
        render_kpi_card(
            "Total Builds",
            str(metrics["total_builds"]),
            f"Completed: {metrics['completed_builds']} | Active: {metrics['running_builds'] + metrics['queued_builds']}",
            icon_key="builds",
            trend=trends.get("total_builds"),
        )
    with r1c2:
        render_kpi_card(
            "Successful Builds",
            str(metrics["successful_builds"]),
            "Completed with conclusion: success",
            icon_key="success",
            variant="success",
            trend=trends.get("successful_builds"),
        )
    with r1c3:
        render_kpi_card(
            "Failed Builds",
            str(metrics["failed_builds"]),
            "Completed with conclusion: failure",
            icon_key="failure",
            variant="danger",
            trend=trends.get("failed_builds"),
        )

    r2c1, r2c2, r2c3 = st.columns(3)
    with r2c1:
        render_kpi_card(
            "Build Success Rate",
            f"{metrics['success_rate']:.2f}%",
            "Pass rate across completed builds",
            icon_key="rate",
            variant="success",
            trend=trends.get("success_rate"),
        )
    with r2c2:
        render_kpi_card(
            "Average Build Duration",
            format_duration(metrics["avg_duration_seconds"]),
            "Mean execution time (valid timestamps)",
            icon_key="clock",
            variant="info",
            trend=trends.get("avg_duration_seconds"),
        )
    with r2c3:
        render_kpi_card(
            "Total Deployments",
            str(dep_summary["total_deployments"]),
            f"Environments: {dep_summary['environments']} | GitHub Deployments API",
            icon_key="deploy",
            variant="warning",
        )

    if runs_df.empty:
        render_empty_state(
            "No pipeline telemetry cached yet",
            f"Click Sync GitHub Data in the sidebar or Refresh Data above to ingest live workflow runs and deployments from {config.repo_full_name}.",
        )
        return refresh_clicked

    c1, c2 = st.columns([3, 2])
    with c1:
        st.markdown(
            '<div class="piq-section-title">Execution Velocity'
            '<span class="piq-section-sub">Daily successful vs failed builds</span></div>',
            unsafe_allow_html=True,
        )
        daily_df = daily_build_trends(runs_df)
        if daily_df.empty:
            render_empty_state("No dated runs", "Timestamped workflow runs will appear here.")
        else:
            fig = go.Figure()
            fig.add_trace(
                go.Bar(
                    x=daily_df["date"],
                    y=daily_df["successful_builds"],
                    name="Successful",
                    marker_color="#22C55E",
                )
            )
            fig.add_trace(
                go.Bar(
                    x=daily_df["date"],
                    y=daily_df["failed_builds"],
                    name="Failed",
                    marker_color="#EF4444",
                )
            )
            fig.add_trace(
                go.Bar(
                    x=daily_df["date"],
                    y=daily_df["other_builds"],
                    name="Other / Active",
                    marker_color="#475569",
                )
            )
            fig.update_layout(
                **PLOTLY_LAYOUT_BASE,
                barmode="stack",
                height=310,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            )
            st.plotly_chart(fig, use_container_width=True)

    with c2:
        st.markdown(
            '<div class="piq-section-title">Status Distribution'
            '<span class="piq-section-sub">All recorded runs</span></div>',
            unsafe_allow_html=True,
        )
        breakdown = outcome_breakdown(runs_df)
        if breakdown.empty:
            render_empty_state("No status data", "No workflow run outcomes available.")
        else:
            color_map = {
                "Success": "#22C55E",
                "Failure": "#EF4444",
                "Running": "#3B82F6",
                "Queued": "#EAB308",
                "Cancelled": "#64748B",
                "Skipped": "#475569",
                "Timed Out": "#F97316",
                "Neutral": "#94A3B8",
                "Other": "#6B7280",
            }
            fig_pie = px.pie(
                breakdown,
                names="outcome",
                values="count",
                hole=0.58,
                color="outcome",
                color_discrete_map=color_map,
            )
            fig_pie.update_layout(
                **{k: v for k, v in PLOTLY_LAYOUT_BASE.items() if k not in ("xaxis", "yaxis")},
                height=310,
                legend=dict(orientation="h", yanchor="bottom", y=-0.16, x=0),
            )
            fig_pie.update_traces(textinfo="percent+label")
            st.plotly_chart(fig_pie, use_container_width=True)

    st.markdown(
        '<div class="piq-section-title">Latest Pipeline Executions'
        '<span class="piq-section-sub">Most recent 5 runs</span></div>',
        unsafe_allow_html=True,
    )
    render_pipeline_runs_table(runs_df.head(5))
    return refresh_clicked


def _render_pipeline_runs_page(
    config: AppConfig,
    runs: list[dict[str, Any]],
    sync_meta: dict[str, Any] | None,
) -> None:
    """Render the dedicated Pipeline Runs explorer with full filters and status badges."""
    render_page_header(
        "Pipeline Runs",
        config.repo_full_name,
        sync_meta.get("last_sync_at") if sync_meta else None,
    )

    runs_df = workflow_runs_to_dataframe(runs)
    if runs_df.empty:
        render_empty_state(
            "No pipeline runs stored",
            "Sync data from GitHub using the sidebar button to inspect workflow executions.",
        )
        return

    f1, f2, f3 = st.columns(3)
    workflows = ["All"] + sorted(
        {str(w) for w in runs_df["workflow_name"].fillna("Unnamed Workflow").tolist()}
    )
    branches = ["All"] + sorted(
        {str(b) for b in runs_df["branch"].fillna("unknown").tolist()}
    )
    statuses = [
        "All",
        "success",
        "failure",
        "in_progress",
        "queued",
        "cancelled",
        "skipped",
        "timed_out",
        "neutral",
    ]
    with f1:
        selected_wf = st.selectbox("Workflow", workflows, key="runs_wf_filter")
    with f2:
        selected_branch = st.selectbox("Branch", branches, key="runs_branch_filter")
    with f3:
        selected_status = st.selectbox("Status", statuses, key="runs_status_filter")

    date_preset, start_d, end_d = _render_date_filter_controls("runs")

    filtered = filter_workflow_runs(
        runs_df,
        branch=selected_branch,
        status_filter=selected_status,
        workflow_name=selected_wf,
        date_preset=date_preset,
        start_date=start_d,
        end_date=end_d,
    )

    m = calculate_metrics(filtered)
    st.markdown(
        f'<div class="piq-section-title">Execution History '
        f'<span class="piq-section-sub">Showing {len(filtered)} run(s) &middot; '
        f'Success Rate {m["success_rate"]:.1f}% &middot; '
        f'Avg Duration {format_duration(m["avg_duration_seconds"])}</span></div>',
        unsafe_allow_html=True,
    )
    render_pipeline_runs_table(filtered)


def _render_analytics_page(
    config: AppConfig,
    runs: list[dict[str, Any]],
    sync_meta: dict[str, Any] | None,
) -> None:
    """Render deep interactive Plotly analytics and date-filtered observability charts."""
    render_page_header(
        "Pipeline Analytics",
        config.repo_full_name,
        sync_meta.get("last_sync_at") if sync_meta else None,
    )

    runs_df = workflow_runs_to_dataframe(runs)
    if runs_df.empty:
        render_empty_state(
            "Analytics require workflow run history",
            "Synchronize with GitHub first to unlock execution, duration, and repository activity charts.",
        )
        return

    date_preset, start_d, end_d = _render_date_filter_controls("analytics")
    filtered_df = filter_by_date_range(
        runs_df,
        date_preset=date_preset,
        start_date=start_d,
        end_date=end_d,
    )

    if filtered_df.empty:
        render_empty_state(
            "No runs in selected date window",
            "Try expanding the date range preset (e.g., Last 90 days or All time).",
        )
        return

    # Row 1: Workflow execution trends & Successful vs Failed builds
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            '<div class="piq-section-title">Workflow Execution Trends'
            '<span class="piq-section-sub">Runs over time by workflow</span></div>',
            unsafe_allow_html=True,
        )
        wf_trends = workflow_execution_trends(filtered_df)
        if wf_trends.empty:
            render_empty_state("No trend data", "Insufficient timestamped runs.")
        else:
            fig_wf = px.line(
                wf_trends,
                x="date",
                y="runs",
                color="workflow_name",
                markers=True,
                color_discrete_sequence=["#3B82F6", "#38BDF8", "#A855F7", "#22C55E", "#F59E0B"],
            )
            fig_wf.update_layout(
                **PLOTLY_LAYOUT_BASE,
                height=320,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            )
            st.plotly_chart(fig_wf, use_container_width=True)

    with c2:
        st.markdown(
            '<div class="piq-section-title">Successful vs Failed Builds'
            '<span class="piq-section-sub">Daily outcome comparison</span></div>',
            unsafe_allow_html=True,
        )
        daily_df = daily_build_trends(filtered_df)
        fig_sf = go.Figure()
        fig_sf.add_trace(
            go.Bar(
                x=daily_df["date"],
                y=daily_df["successful_builds"],
                name="Successful",
                marker_color="#22C55E",
            )
        )
        fig_sf.add_trace(
            go.Bar(
                x=daily_df["date"],
                y=daily_df["failed_builds"],
                name="Failed",
                marker_color="#EF4444",
            )
        )
        fig_sf.update_layout(
            **PLOTLY_LAYOUT_BASE,
            barmode="group",
            height=320,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        )
        st.plotly_chart(fig_sf, use_container_width=True)

    # Row 2: Daily build activity & Build duration trends
    c3, c4 = st.columns(2)
    with c3:
        st.markdown(
            '<div class="piq-section-title">Daily Build Activity'
            '<span class="piq-section-sub">Total pipeline executions per day</span></div>',
            unsafe_allow_html=True,
        )
        fig_act = go.Figure()
        fig_act.add_trace(
            go.Scatter(
                x=daily_df["date"],
                y=daily_df["total_builds"],
                mode="lines+markers",
                fill="tozeroy",
                fillcolor="rgba(59, 130, 246, 0.16)",
                line=dict(color="#3B82F6", width=2.5),
                name="Total Builds",
            )
        )
        fig_act.update_layout(**PLOTLY_LAYOUT_BASE, height=320)
        st.plotly_chart(fig_act, use_container_width=True)

    with c4:
        st.markdown(
            '<div class="piq-section-title">Build Duration Trends'
            '<span class="piq-section-sub">Average duration (seconds) from completed runs</span></div>',
            unsafe_allow_html=True,
        )
        dur_df = duration_trends(filtered_df)
        if dur_df.empty:
            render_empty_state(
                "No duration telemetry available",
                "Completed runs with valid start and update timestamps are required to plot duration trends.",
            )
        else:
            fig_dur = go.Figure()
            fig_dur.add_trace(
                go.Scatter(
                    x=dur_df["date"],
                    y=dur_df["avg_duration_seconds"],
                    mode="lines+markers",
                    line=dict(color="#38BDF8", width=2.5),
                    name="Avg Duration (s)",
                )
            )
            fig_dur.add_trace(
                go.Scatter(
                    x=dur_df["date"],
                    y=dur_df["max_duration_seconds"],
                    mode="lines",
                    line=dict(color="rgba(148, 163, 184, 0.45)", dash="dot"),
                    name="Max Duration (s)",
                )
            )
            fig_dur.update_layout(
                **PLOTLY_LAYOUT_BASE,
                height=320,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            )
            st.plotly_chart(fig_dur, use_container_width=True)

    # Row 3: Workflow status distribution & Repository activity analytics
    c5, c6 = st.columns([2, 3])
    with c5:
        st.markdown(
            '<div class="piq-section-title">Workflow Status Distribution'
            '<span class="piq-section-sub">Outcome share</span></div>',
            unsafe_allow_html=True,
        )
        breakdown = outcome_breakdown(filtered_df)
        color_map = {
            "Success": "#22C55E",
            "Failure": "#EF4444",
            "Running": "#3B82F6",
            "Queued": "#EAB308",
            "Cancelled": "#64748B",
            "Skipped": "#475569",
            "Timed Out": "#F97316",
            "Neutral": "#94A3B8",
            "Other": "#6B7280",
        }
        fig_dist = px.pie(
            breakdown,
            names="outcome",
            values="count",
            hole=0.55,
            color="outcome",
            color_discrete_map=color_map,
        )
        fig_dist.update_layout(
            **{k: v for k, v in PLOTLY_LAYOUT_BASE.items() if k not in ("xaxis", "yaxis")},
            height=330,
        )
        st.plotly_chart(fig_dist, use_container_width=True)

    with c6:
        st.markdown(
            '<div class="piq-section-title">Repository Activity Analytics'
            '<span class="piq-section-sub">Branches, trigger events, and contributors</span></div>',
            unsafe_allow_html=True,
        )
        activity = repository_activity_analytics(filtered_df)
        tab_branch, tab_event, tab_actor = st.tabs(["By Branch", "By Trigger Event", "By Actor"])

        with tab_branch:
            b_df = activity["by_branch"]
            fig_b = px.bar(b_df, x="runs", y="branch", orientation="h", color_discrete_sequence=["#3B82F6"])
            fig_b.update_layout(**PLOTLY_LAYOUT_BASE, height=265)
            st.plotly_chart(fig_b, use_container_width=True)

        with tab_event:
            e_df = activity["by_event"]
            fig_e = px.bar(e_df, x="event", y="runs", color_discrete_sequence=["#38BDF8"])
            fig_e.update_layout(**PLOTLY_LAYOUT_BASE, height=265)
            st.plotly_chart(fig_e, use_container_width=True)

        with tab_actor:
            a_df = activity["by_actor"]
            fig_a = px.bar(a_df, x="runs", y="triggered_by", orientation="h", color_discrete_sequence=["#60A5FA"])
            fig_a.update_layout(**PLOTLY_LAYOUT_BASE, height=265)
            st.plotly_chart(fig_a, use_container_width=True)

    # Per-workflow reliability summary
    wf_sum = workflow_summary(filtered_df)
    if not wf_sum.empty:
        st.markdown(
            '<div class="piq-section-title">Workflow Reliability Breakdown</div>',
            unsafe_allow_html=True,
        )
        display_wf = wf_sum.copy()
        display_wf["success_rate"] = display_wf["success_rate"].map(lambda v: f"{v:.2f}%")
        display_wf["avg_duration_seconds"] = display_wf["avg_duration_seconds"].apply(format_duration)
        display_wf.columns = [
            "Workflow",
            "Total Builds",
            "Successful",
            "Failed",
            "Success Rate",
            "Avg Duration",
        ]
        st.dataframe(display_wf, use_container_width=True, hide_index=True)


def _render_deployments_page(
    config: AppConfig,
    deployments: list[dict[str, Any]],
    sync_meta: dict[str, Any] | None,
) -> None:
    """Render the dedicated Deployment Monitoring page."""
    render_page_header(
        "Deployment Monitoring",
        config.repo_full_name,
        sync_meta.get("last_sync_at") if sync_meta else None,
    )

    summary = calculate_deployment_summary(deployments)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card(
            "Total Deployments",
            str(summary["total_deployments"]),
            "GitHub Deployments API records",
            icon_key="deploy",
        )
    with c2:
        render_kpi_card(
            "Successful Deployments",
            str(summary["successful_deployments"]),
            "Latest state: success",
            icon_key="success",
            variant="success",
        )
    with c3:
        render_kpi_card(
            "Failed Deployments",
            str(summary["failed_deployments"]),
            "Latest state: failure / error",
            icon_key="failure",
            variant="danger",
        )
    with c4:
        render_kpi_card(
            "Environments",
            str(summary["environments"]),
            "Distinct target environments",
            icon_key="rate",
            variant="info",
        )

    if not deployments:
        render_empty_state(
            "No GitHub deployment records found",
            f"No deployment records have been returned by GitHub's Deployments API for {config.repo_full_name}. "
            "PIPELINE IQ strictly separates GitHub Actions workflow runs from GitHub Deployments—workflow runs are never counted as deployments.",
        )
        return

    dep_df = deployments_to_dataframe(deployments)
    f1, f2 = st.columns(2)
    envs = ["All"] + sorted({str(e) for e in dep_df["environment"].fillna("unknown").tolist()})
    states = ["All"] + sorted({str(s).lower() for s in dep_df["latest_status"].fillna("unknown").tolist()})
    with f1:
        selected_env = st.selectbox("Environment", envs, key="dep_env_filter")
    with f2:
        selected_state = st.selectbox("Deployment Status", states, key="dep_status_filter")

    filtered_deps = filter_deployments(dep_df, environment=selected_env, status_filter=selected_state)
    st.markdown(
        f'<div class="piq-section-title">Deployment History '
        f'<span class="piq-section-sub">Showing {len(filtered_deps)} deployment(s)</span></div>',
        unsafe_allow_html=True,
    )
    if filtered_deps.empty:
        render_empty_state("No deployments match selected filters", "Adjust environment or status filters.")
    else:
        render_deployments_table(filtered_deps)


def _render_activity_logs_page(
    config: AppConfig,
    runs: list[dict[str, Any]],
    deployments: list[dict[str, Any]],
    sync_history: list[dict[str, Any]],
    sync_meta: dict[str, Any] | None,
) -> None:
    """Render the Activity Logs timeline combining runs, status changes, syncs, and deployments."""
    render_page_header(
        "Activity Logs",
        config.repo_full_name,
        sync_meta.get("last_sync_at") if sync_meta else None,
    )

    events: list[dict[str, Any]] = []

    for run in runs[:40]:
        badge = get_status_badge_html(run.get("status"), run.get("conclusion"))
        wf = html.escape(str(run.get("workflow_name") or "Unnamed Workflow"))
        branch = html.escape(str(run.get("branch") or "unknown"))
        actor = html.escape(str(run.get("triggered_by") or "unknown"))
        sha = html.escape(str(run.get("commit_sha") or "")[:7] or "N/A")
        events.append(
            {
                "timestamp": run.get("created_at") or "",
                "type": "Workflow Execution",
                "accent": "#3B82F6",
                "title": f"Workflow #{run.get('id')} · {wf}",
                "details": f"Branch {branch} · Triggered by {actor} · Commit {sha} · Duration {format_duration(run.get('duration_seconds'))}",
                "badge_html": badge,
            }
        )

    for ch in detect_status_changes(runs)[:25]:
        from_s = html.escape(ch["from_status"].upper())
        to_s = html.escape(ch["to_status"].upper())
        badge_cls = (
            "piq-badge-success"
            if ch["to_status"] == "success"
            else ("piq-badge-danger" if ch["to_status"] == "failure" else "piq-badge-gray")
        )
        events.append(
            {
                "timestamp": ch.get("timestamp") or "",
                "type": "Build Status Change",
                "accent": "#22C55E" if ch["to_status"] == "success" else "#EF4444",
                "title": f"{html.escape(ch['workflow_name'])} ({html.escape(ch['branch'])}) transitioned",
                "details": f"Run #{ch['run_id']} changed from {from_s} to {to_s} · Actor {html.escape(ch['actor'])}",
                "badge_html": f'<span class="piq-badge {badge_cls}">{from_s} → {to_s}</span>',
            }
        )

    for s_evt in sync_history[:25]:
        is_ok = str(s_evt.get("status", "")).lower() == "success"
        badge_cls = "piq-badge-success" if is_ok else "piq-badge-danger"
        label = "Sync OK" if is_ok else "Sync Failed"
        events.append(
            {
                "timestamp": s_evt.get("synced_at") or "",
                "type": "Synchronization Event",
                "accent": "#38BDF8" if is_ok else "#EF4444",
                "title": f"GitHub Sync · {html.escape(str(s_evt.get('repo_full_name', '')))}",
                "details": html.escape(str(s_evt.get("message") or "")),
                "badge_html": f'<span class="piq-badge {badge_cls}">{label}</span>',
            }
        )

    for dep in deployments[:25]:
        events.append(
            {
                "timestamp": dep.get("created_at") or "",
                "type": "Deployment Event",
                "accent": "#A855F7",
                "title": f"Deployment #{dep.get('id')} → {html.escape(str(dep.get('environment') or 'unknown'))}",
                "details": f"Ref {html.escape(str(dep.get('ref') or '-'))} · Creator {html.escape(str(dep.get('creator') or 'unknown'))}",
                "badge_html": get_deployment_badge_html(dep.get("latest_status")),
            }
        )

    event_types = [
        "All",
        "Workflow Execution",
        "Build Status Change",
        "Synchronization Event",
        "Deployment Event",
    ]
    selected_type = st.selectbox("Event Category", event_types, key="activity_type_filter")

    filtered_events = [
        ev for ev in events if selected_type == "All" or ev["type"] == selected_type
    ]
    filtered_events.sort(key=lambda e: str(e.get("timestamp") or ""), reverse=True)

    if not filtered_events:
        render_empty_state(
            "No activity logs recorded yet",
            "Run a GitHub synchronization to populate workflow executions, status transitions, sync events, and deployment logs.",
        )
        return

    st.markdown(
        f'<div class="piq-section-title">Event Timeline '
        f'<span class="piq-section-sub">{len(filtered_events)} event(s)</span></div>',
        unsafe_allow_html=True,
    )

    for ev in filtered_events[:50]:
        ts_str = html.escape(format_timestamp_utc(ev.get("timestamp")))
        st.markdown(
            f'<div class="piq-timeline-item" style="border-left-color:{ev["accent"]};">'
            f'<div>'
            f'<div class="piq-timeline-title">{ev["title"]}</div>'
            f'<div class="piq-timeline-desc">'
            f'<span class="piq-mono">{html.escape(ev["type"])}</span> &middot; '
            f'{ev["details"]} &middot; <span class="piq-mono">{ts_str}</span>'
            f'</div>'
            f'</div>'
            f'<div>{ev["badge_html"]}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )


def main() -> None:
    """Main Streamlit entrypoint for PIPELINE IQ."""
    st.set_page_config(
        page_title="PIPELINE IQ — CI/CD Pipeline Analytics",
        page_icon="⚡",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme_css()

    config = get_config()
    db_path = config.resolved_database_path
    init_db(db_path)

    sync_meta = get_sync_metadata(db_path, config.repo_full_name)
    selected_page, sidebar_sync_clicked = _render_sidebar(config, sync_meta)

    if sidebar_sync_clicked:
        with st.spinner("Synchronizing repository metadata, workflow runs, and deployments..."):
            ok, msg = _sync_github_data(config)
        if ok:
            st.toast(msg)
            st.success(msg)
        else:
            st.error(msg)
        sync_meta = get_sync_metadata(db_path, config.repo_full_name)

    flash = st.session_state.pop("_sync_flash", None)
    if flash:
        ok, msg = flash
        if ok:
            st.toast(msg)
            st.success(msg)
        else:
            st.error(msg)

    runs = get_workflow_runs(db_path)
    deployments = get_deployments(db_path)
    sync_history = get_sync_history(db_path, config.repo_full_name)

    if selected_page == "Overview":
        refresh_clicked = _render_overview_page(config, runs, deployments, sync_meta)
        if refresh_clicked:
            with st.spinner("Refreshing pipeline telemetry from GitHub..."):
                st.session_state["_sync_flash"] = _sync_github_data(config)
            st.rerun()
    elif selected_page == "Pipeline Runs":
        _render_pipeline_runs_page(config, runs, sync_meta)
    elif selected_page == "Analytics":
        _render_analytics_page(config, runs, sync_meta)
    elif selected_page == "Deployments":
        _render_deployments_page(config, deployments, sync_meta)
    elif selected_page == "Activity Logs":
        _render_activity_logs_page(config, runs, deployments, sync_history, sync_meta)


if __name__ == "__main__":
    main()
