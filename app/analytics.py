"""Pandas-based analytics engine for CI/CD workflow runs."""

from datetime import date, datetime, timedelta, timezone
from typing import Any
import pandas as pd

QUEUED_STATUSES = {"queued", "waiting", "pending", "requested"}
EXCLUDED_CONCLUSIONS = {"cancelled", "skipped", "timed_out", "neutral"}

WORKFLOW_COLUMNS = [
    "id",
    "workflow_id",
    "workflow_name",
    "branch",
    "status",
    "conclusion",
    "triggered_by",
    "commit_sha",
    "commit_message",
    "event",
    "run_number",
    "created_at",
    "updated_at",
    "started_at",
    "duration_seconds",
    "html_url",
    "synced_at",
]


def workflow_runs_to_dataframe(runs: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Convert workflow run records into a normalized Pandas DataFrame."""
    if isinstance(runs, pd.DataFrame):
        df = runs.copy()
    elif not runs:
        df = pd.DataFrame(columns=WORKFLOW_COLUMNS)
    else:
        df = pd.DataFrame(runs)

    for col in WORKFLOW_COLUMNS:
        if col not in df.columns:
            df[col] = None

    return df


def _normalized_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Return a stripped lowercase string Series for safe categorical comparisons."""
    if df.empty or column not in df.columns:
        return pd.Series(dtype="object")
    return df[column].fillna("").astype(str).str.strip().str.lower()


def filter_by_date_range(
    runs: list[dict[str, Any]] | pd.DataFrame,
    date_preset: str = "All time",
    start_date: date | None = None,
    end_date: date | None = None,
    reference_time: datetime | None = None,
) -> pd.DataFrame:
    """Filter workflow runs by preset window or custom UTC date range."""
    df = workflow_runs_to_dataframe(runs)
    if df.empty or not date_preset or date_preset == "All time":
        return df.reset_index(drop=True)

    timestamps = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    now_utc = reference_time or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    preset_days = {
        "Last 7 days": 7,
        "Last 30 days": 30,
        "Last 90 days": 90,
    }

    if date_preset in preset_days:
        cutoff = now_utc - timedelta(days=preset_days[date_preset])
        mask = timestamps.notna() & (timestamps >= cutoff)
        return df.loc[mask].reset_index(drop=True)

    if date_preset == "Custom date range" and start_date and end_date:
        start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
        end_dt = datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc)
        mask = timestamps.notna() & (timestamps >= start_dt) & (timestamps <= end_dt)
        return df.loc[mask].reset_index(drop=True)

    return df.reset_index(drop=True)


def filter_workflow_runs(
    runs: list[dict[str, Any]] | pd.DataFrame,
    branch: str | None = None,
    status_filter: str | None = None,
    workflow_name: str | None = None,
    date_preset: str = "All time",
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Filter workflow runs by branch, status/conclusion, workflow name, and date range."""
    df = filter_by_date_range(
        runs,
        date_preset=date_preset,
        start_date=start_date,
        end_date=end_date,
    )
    if df.empty:
        return df

    if branch and branch != "All":
        df = df[df["branch"].fillna("unknown") == branch]

    if workflow_name and workflow_name != "All":
        df = df[df["workflow_name"].fillna("Unnamed Workflow") == workflow_name]

    if status_filter and status_filter != "All":
        target = status_filter.strip().lower()
        status_norm = _normalized_series(df, "status")
        conclusion_norm = _normalized_series(df, "conclusion")
        if target in {"success", "failure", "cancelled", "skipped", "timed_out", "neutral"}:
            df = df[conclusion_norm == target]
        elif target == "queued":
            df = df[status_norm.isin(QUEUED_STATUSES)]
        else:
            df = df[(status_norm == target) | (conclusion_norm == target)]

    return df.reset_index(drop=True)


def calculate_metrics(runs: list[dict[str, Any]] | pd.DataFrame) -> dict[str, Any]:
    """Calculate core CI/CD metrics from workflow runs.

    Success and failure percentages use completed builds as the denominator.
    Cancelled, skipped, timed-out, and neutral runs are excluded from both
    successful and failed build counts.
    """
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return {
            "total_builds": 0,
            "completed_builds": 0,
            "successful_builds": 0,
            "failed_builds": 0,
            "running_builds": 0,
            "queued_builds": 0,
            "cancelled_builds": 0,
            "skipped_builds": 0,
            "timed_out_builds": 0,
            "neutral_builds": 0,
            "success_rate": 0.0,
            "failure_rate": 0.0,
            "avg_duration_seconds": None,
        }

    status_norm = _normalized_series(df, "status")
    conclusion_norm = _normalized_series(df, "conclusion")

    completed_mask = (status_norm == "completed") | (
        (status_norm == "") & (conclusion_norm != "")
    )
    successful_mask = completed_mask & (conclusion_norm == "success")
    failed_mask = completed_mask & (conclusion_norm == "failure")
    running_mask = status_norm == "in_progress"
    queued_mask = status_norm.isin(QUEUED_STATUSES)

    cancelled_mask = completed_mask & (conclusion_norm == "cancelled")
    skipped_mask = completed_mask & (conclusion_norm == "skipped")
    timed_out_mask = completed_mask & (conclusion_norm == "timed_out")
    neutral_mask = completed_mask & (conclusion_norm == "neutral")

    total_builds = int(len(df))
    completed_builds = int(completed_mask.sum())
    successful_builds = int(successful_mask.sum())
    failed_builds = int(failed_mask.sum())
    running_builds = int(running_mask.sum())
    queued_builds = int(queued_mask.sum())

    if completed_builds > 0:
        success_rate = round((successful_builds / completed_builds) * 100.0, 2)
        failure_rate = round((failed_builds / completed_builds) * 100.0, 2)
    else:
        success_rate = 0.0
        failure_rate = 0.0

    durations = pd.to_numeric(df["duration_seconds"], errors="coerce").dropna()
    durations = durations[durations >= 0]
    avg_duration_seconds = (
        round(float(durations.mean()), 2) if not durations.empty else None
    )

    return {
        "total_builds": total_builds,
        "completed_builds": completed_builds,
        "successful_builds": successful_builds,
        "failed_builds": failed_builds,
        "running_builds": running_builds,
        "queued_builds": queued_builds,
        "cancelled_builds": int(cancelled_mask.sum()),
        "skipped_builds": int(skipped_mask.sum()),
        "timed_out_builds": int(timed_out_mask.sum()),
        "neutral_builds": int(neutral_mask.sum()),
        "success_rate": success_rate,
        "failure_rate": failure_rate,
        "avg_duration_seconds": avg_duration_seconds,
    }


def calculate_metric_trends(
    runs: list[dict[str, Any]] | pd.DataFrame,
) -> dict[str, dict[str, Any] | None]:
    """Compare the recent half of historical runs against the earlier half.

    Returns None for metrics when fewer than 4 timestamped runs exist so
    trend indicators are never fabricated.
    """
    empty_trends: dict[str, dict[str, Any] | None] = {
        "total_builds": None,
        "successful_builds": None,
        "failed_builds": None,
        "success_rate": None,
        "avg_duration_seconds": None,
    }
    df = workflow_runs_to_dataframe(runs)
    if len(df) < 4:
        return empty_trends

    timestamps = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    valid_df = df.loc[timestamps.notna()].copy()
    if len(valid_df) < 4:
        return empty_trends

    valid_df["_ts"] = timestamps.loc[timestamps.notna()]
    valid_df = valid_df.sort_values("_ts").reset_index(drop=True)

    midpoint = len(valid_df) // 2
    earlier = calculate_metrics(valid_df.iloc[:midpoint])
    recent = calculate_metrics(valid_df.iloc[midpoint:])

    def _build_delta(
        curr: float | int | None,
        prev: float | int | None,
        unit: str = "",
        positive_is_good: bool = True,
    ) -> dict[str, Any] | None:
        if curr is None or prev is None:
            return None
        diff = round(float(curr) - float(prev), 2)
        if diff == 0:
            direction = "flat"
            sentiment = "neutral"
        elif diff > 0:
            direction = "up"
            sentiment = "positive" if positive_is_good else "negative"
        else:
            direction = "down"
            sentiment = "negative" if positive_is_good else "positive"
        sign = "+" if diff > 0 else ""
        label = (
            f"{sign}{int(diff)}{unit} vs prior window"
            if unit == "" and float(diff).is_integer()
            else f"{sign}{diff:.1f}{unit} vs prior window"
        )
        return {
            "delta": diff,
            "direction": direction,
            "sentiment": sentiment,
            "label": label,
        }

    return {
        "total_builds": _build_delta(
            recent["total_builds"], earlier["total_builds"], positive_is_good=True
        ),
        "successful_builds": _build_delta(
            recent["successful_builds"], earlier["successful_builds"], positive_is_good=True
        ),
        "failed_builds": _build_delta(
            recent["failed_builds"], earlier["failed_builds"], positive_is_good=False
        ),
        "success_rate": _build_delta(
            recent["success_rate"], earlier["success_rate"], unit="%", positive_is_good=True
        ),
        "avg_duration_seconds": _build_delta(
            recent["avg_duration_seconds"],
            earlier["avg_duration_seconds"],
            unit="s",
            positive_is_good=False,
        ),
    }


def daily_build_trends(runs: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Aggregate daily build counts split by outcome."""
    columns = [
        "date",
        "total_builds",
        "successful_builds",
        "failed_builds",
        "other_builds",
    ]
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return pd.DataFrame(columns=columns)

    timestamps = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    valid_mask = timestamps.notna()
    if not valid_mask.any():
        return pd.DataFrame(columns=columns)

    working = df.loc[valid_mask].copy()
    working["date"] = timestamps.loc[valid_mask].dt.strftime("%Y-%m-%d")

    status_norm = _normalized_series(working, "status")
    conclusion_norm = _normalized_series(working, "conclusion")
    completed_mask = (status_norm == "completed") | (
        (status_norm == "") & (conclusion_norm != "")
    )

    working["is_success"] = (completed_mask & (conclusion_norm == "success")).astype(int)
    working["is_failure"] = (completed_mask & (conclusion_norm == "failure")).astype(int)
    working["is_other"] = (
        ~(completed_mask & conclusion_norm.isin({"success", "failure"}))
    ).astype(int)

    grouped = (
        working.groupby("date", as_index=False)
        .agg(
            total_builds=("id", "count"),
            successful_builds=("is_success", "sum"),
            failed_builds=("is_failure", "sum"),
            other_builds=("is_other", "sum"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    return grouped


def duration_trends(runs: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Aggregate daily average, min, and max build durations from valid completed runs."""
    columns = ["date", "avg_duration_seconds", "min_duration_seconds", "max_duration_seconds", "run_count"]
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return pd.DataFrame(columns=columns)

    timestamps = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    durations = pd.to_numeric(df["duration_seconds"], errors="coerce")
    valid_mask = timestamps.notna() & durations.notna() & (durations >= 0)
    if not valid_mask.any():
        return pd.DataFrame(columns=columns)

    working = df.loc[valid_mask].copy()
    working["date"] = timestamps.loc[valid_mask].dt.strftime("%Y-%m-%d")
    working["duration_val"] = durations.loc[valid_mask]

    grouped = (
        working.groupby("date", as_index=False)
        .agg(
            avg_duration_seconds=("duration_val", "mean"),
            min_duration_seconds=("duration_val", "min"),
            max_duration_seconds=("duration_val", "max"),
            run_count=("id", "count"),
        )
        .sort_values("date")
        .reset_index(drop=True)
    )
    grouped["avg_duration_seconds"] = grouped["avg_duration_seconds"].round(2)
    return grouped


def workflow_execution_trends(runs: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Aggregate daily execution counts grouped by workflow name."""
    columns = ["date", "workflow_name", "runs"]
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return pd.DataFrame(columns=columns)

    timestamps = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    valid_mask = timestamps.notna()
    if not valid_mask.any():
        return pd.DataFrame(columns=columns)

    working = df.loc[valid_mask].copy()
    working["date"] = timestamps.loc[valid_mask].dt.strftime("%Y-%m-%d")
    working["workflow_name"] = working["workflow_name"].fillna("Unnamed Workflow")

    grouped = (
        working.groupby(["date", "workflow_name"], as_index=False)
        .agg(runs=("id", "count"))
        .sort_values(["date", "workflow_name"])
        .reset_index(drop=True)
    )
    return grouped


def workflow_summary(runs: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Compute per-workflow performance metrics."""
    columns = [
        "workflow_name",
        "total_builds",
        "successful_builds",
        "failed_builds",
        "success_rate",
        "avg_duration_seconds",
    ]
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return pd.DataFrame(columns=columns)

    working = df.copy()
    working["workflow_name"] = working["workflow_name"].fillna("Unnamed Workflow")
    rows: list[dict[str, Any]] = []
    for wf_name, group in working.groupby("workflow_name"):
        m = calculate_metrics(group)
        rows.append(
            {
                "workflow_name": wf_name,
                "total_builds": m["total_builds"],
                "successful_builds": m["successful_builds"],
                "failed_builds": m["failed_builds"],
                "success_rate": m["success_rate"],
                "avg_duration_seconds": m["avg_duration_seconds"],
            }
        )
    return pd.DataFrame(rows).sort_values("total_builds", ascending=False).reset_index(drop=True)


def repository_activity_analytics(
    runs: list[dict[str, Any]] | pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Compute repository activity breakdowns by branch, trigger event, and actor."""
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return {
            "by_branch": pd.DataFrame(columns=["branch", "runs"]),
            "by_event": pd.DataFrame(columns=["event", "runs"]),
            "by_actor": pd.DataFrame(columns=["triggered_by", "runs"]),
        }

    by_branch = (
        df["branch"]
        .fillna("unknown")
        .value_counts()
        .rename_axis("branch")
        .reset_index(name="runs")
        .head(10)
    )
    by_event = (
        df["event"]
        .fillna("unknown")
        .value_counts()
        .rename_axis("event")
        .reset_index(name="runs")
    )
    by_actor = (
        df["triggered_by"]
        .fillna("unknown")
        .value_counts()
        .rename_axis("triggered_by")
        .reset_index(name="runs")
        .head(10)
    )
    return {
        "by_branch": by_branch,
        "by_event": by_event,
        "by_actor": by_actor,
    }


def detect_status_changes(runs: list[dict[str, Any]] | pd.DataFrame) -> list[dict[str, Any]]:
    """Detect real build status transitions across consecutive runs per workflow/branch."""
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return []

    working = df.copy()
    working["_ts"] = pd.to_datetime(working["created_at"], errors="coerce", utc=True)
    working = working.sort_values(["_ts", "id"], ascending=[True, True]).reset_index(drop=True)

    changes: list[dict[str, Any]] = []
    last_state: dict[tuple[str, str], str] = {}

    for _, row in working.iterrows():
        status_val = str(row.get("status") or "").strip().lower()
        conc_val = str(row.get("conclusion") or "").strip().lower()
        outcome = conc_val if (status_val == "completed" and conc_val) else status_val
        if not outcome:
            continue

        key = (
            str(row.get("workflow_name") or "Unnamed Workflow"),
            str(row.get("branch") or "unknown"),
        )
        prev = last_state.get(key)
        if prev is not None and prev != outcome:
            changes.append(
                {
                    "timestamp": row.get("updated_at") or row.get("created_at"),
                    "event_type": "Status Change",
                    "workflow_name": key[0],
                    "branch": key[1],
                    "run_id": row.get("id"),
                    "from_status": prev,
                    "to_status": outcome,
                    "actor": row.get("triggered_by") or "unknown",
                    "html_url": row.get("html_url"),
                }
            )
        last_state[key] = outcome

    changes.reverse()
    return changes


def outcome_breakdown(runs: list[dict[str, Any]] | pd.DataFrame) -> pd.DataFrame:
    """Return a clean breakdown of build statuses/conclusions for charting."""
    df = workflow_runs_to_dataframe(runs)
    if df.empty:
        return pd.DataFrame(columns=["outcome", "count"])

    status_norm = _normalized_series(df, "status")
    conclusion_norm = _normalized_series(df, "conclusion")

    labels: list[str] = []
    for status_val, conc_val in zip(status_norm, conclusion_norm):
        if status_val == "in_progress":
            labels.append("Running")
        elif status_val in QUEUED_STATUSES:
            labels.append("Queued")
        elif conc_val == "success":
            labels.append("Success")
        elif conc_val == "failure":
            labels.append("Failure")
        elif conc_val == "cancelled":
            labels.append("Cancelled")
        elif conc_val == "skipped":
            labels.append("Skipped")
        elif conc_val == "timed_out":
            labels.append("Timed Out")
        elif conc_val == "neutral":
            labels.append("Neutral")
        else:
            labels.append("Other")

    counts = (
        pd.Series(labels, name="outcome")
        .value_counts()
        .rename_axis("outcome")
        .reset_index(name="count")
    )
    return counts


def format_duration(seconds: float | None) -> str:
    """Format duration in seconds into a human-readable string."""
    if seconds is None or pd.isna(seconds):
        return "N/A"
    total_sec = int(round(float(seconds)))
    if total_sec < 60:
        return f"{total_sec}s"
    minutes, rem_sec = divmod(total_sec, 60)
    if minutes < 60:
        return f"{minutes}m {rem_sec}s"
    hours, rem_min = divmod(minutes, 60)
    return f"{hours}h {rem_min}m {rem_sec}s"
