"""Unit tests for SQLite persistence, analytics calculations, and deployment isolation."""

from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
import sys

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
)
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
from app.deployment import calculate_deployment_summary


def test_empty_database(tmp_path: Path) -> None:
    """Initializing an empty SQLite DB creates tables with zero records."""
    db_path = tmp_path / "empty_test.db"
    init_db(db_path)

    assert db_path.exists()
    assert get_workflow_runs(db_path) == []
    assert get_deployments(db_path) == []
    assert get_sync_metadata(db_path, "Bhavya412/cicd-analytics-dashboard") is None


def test_empty_analytics() -> None:
    """Empty input produces zeroed analytics without errors or invented durations."""
    metrics = calculate_metrics([])

    assert metrics["total_builds"] == 0
    assert metrics["completed_builds"] == 0
    assert metrics["successful_builds"] == 0
    assert metrics["failed_builds"] == 0
    assert metrics["running_builds"] == 0
    assert metrics["queued_builds"] == 0
    assert metrics["success_rate"] == 0.0
    assert metrics["failure_rate"] == 0.0
    assert metrics["avg_duration_seconds"] is None
    assert format_duration(metrics["avg_duration_seconds"]) == "N/A"

    trends = daily_build_trends([])
    assert trends.empty
    breakdown = outcome_breakdown([])
    assert breakdown.empty


def test_build_status_counts_and_percentages() -> None:
    """Test successful, failed, running, queued counts and completed-build rates."""
    runs = [
        {
            "id": 1,
            "workflow_name": "CI",
            "branch": "main",
            "status": "completed",
            "conclusion": "success",
            "created_at": "2026-05-01T10:00:00Z",
            "duration_seconds": 60.0,
        },
        {
            "id": 2,
            "workflow_name": "CI",
            "branch": "main",
            "status": "completed",
            "conclusion": "success",
            "created_at": "2026-05-01T11:00:00Z",
            "duration_seconds": 120.0,
        },
        {
            "id": 3,
            "workflow_name": "CI",
            "branch": "feature/ui",
            "status": "completed",
            "conclusion": "failure",
            "created_at": "2026-05-02T09:00:00Z",
            "duration_seconds": 30.0,
        },
        {
            "id": 4,
            "workflow_name": "CI",
            "branch": "main",
            "status": "in_progress",
            "conclusion": None,
            "created_at": "2026-05-02T10:00:00Z",
            "duration_seconds": None,
        },
        {
            "id": 5,
            "workflow_name": "CI",
            "branch": "main",
            "status": "queued",
            "conclusion": None,
            "created_at": "2026-05-02T10:05:00Z",
            "duration_seconds": None,
        },
    ]

    metrics = calculate_metrics(runs)

    assert metrics["total_builds"] == 5
    assert metrics["completed_builds"] == 3
    assert metrics["successful_builds"] == 2
    assert metrics["failed_builds"] == 1
    assert metrics["running_builds"] == 1
    assert metrics["queued_builds"] == 1
    # Denominator is completed builds (3), not total builds (5)
    assert metrics["success_rate"] == 66.67
    assert metrics["failure_rate"] == 33.33
    assert metrics["avg_duration_seconds"] == 70.0


def test_exclusion_of_cancelled_skipped_timed_out_and_neutral_runs() -> None:
    """Cancelled, skipped, timed_out, and neutral runs are excluded from pass/fail counts."""
    runs = [
        {"id": 10, "status": "completed", "conclusion": "success"},
        {"id": 11, "status": "completed", "conclusion": "failure"},
        {"id": 12, "status": "completed", "conclusion": "cancelled"},
        {"id": 13, "status": "completed", "conclusion": "skipped"},
        {"id": 14, "status": "completed", "conclusion": "timed_out"},
        {"id": 15, "status": "completed", "conclusion": "neutral"},
    ]

    metrics = calculate_metrics(runs)

    assert metrics["total_builds"] == 6
    assert metrics["completed_builds"] == 6
    assert metrics["successful_builds"] == 1
    assert metrics["failed_builds"] == 1
    assert metrics["cancelled_builds"] == 1
    assert metrics["skipped_builds"] == 1
    assert metrics["timed_out_builds"] == 1
    assert metrics["neutral_builds"] == 1
    assert metrics["success_rate"] == 16.67
    assert metrics["failure_rate"] == 16.67
    assert metrics["avg_duration_seconds"] is None


def test_only_running_and_queued_builds_give_zero_percentages() -> None:
    """When completed builds is 0, success and failure rates must safely be 0.0."""
    runs = [
        {"id": 21, "status": "in_progress", "conclusion": None},
        {"id": 22, "status": "queued", "conclusion": None},
        {"id": 23, "status": "waiting", "conclusion": None},
    ]

    metrics = calculate_metrics(runs)

    assert metrics["total_builds"] == 3
    assert metrics["completed_builds"] == 0
    assert metrics["running_builds"] == 1
    assert metrics["queued_builds"] == 2
    assert metrics["success_rate"] == 0.0
    assert metrics["failure_rate"] == 0.0
    assert metrics["avg_duration_seconds"] is None


def test_sqlite_upsert_prevents_duplicates_and_persists(tmp_path: Path) -> None:
    """SQLite UPSERT updates existing IDs without duplicating rows across restarts."""
    db_path = tmp_path / "persist_test.db"

    initial_run = [
        {
            "id": 1001,
            "workflow_id": 55,
            "workflow_name": "CI Pipeline",
            "branch": "main",
            "status": "in_progress",
            "conclusion": None,
            "triggered_by": "Bhavya412",
            "commit_sha": "abc1234",
            "created_at": "2026-05-03T12:00:00Z",
            "updated_at": "2026-05-03T12:01:00Z",
            "started_at": "2026-05-03T12:00:10Z",
            "duration_seconds": None,
            "html_url": "https://github.com/Bhavya412/cicd-analytics-dashboard/actions/runs/1001",
        }
    ]
    upsert_workflow_runs(db_path, initial_run)

    updated_run = [
        {
            **initial_run[0],
            "status": "completed",
            "conclusion": "success",
            "updated_at": "2026-05-03T12:02:10Z",
            "duration_seconds": 120.0,
        }
    ]
    upsert_workflow_runs(db_path, updated_run)

    stored_runs = get_workflow_runs(db_path)
    assert len(stored_runs) == 1
    assert stored_runs[0]["status"] == "completed"
    assert stored_runs[0]["conclusion"] == "success"
    assert stored_runs[0]["duration_seconds"] == 120.0

    update_sync_metadata(
        db_path,
        repo_full_name="Bhavya412/cicd-analytics-dashboard",
        status="success",
        workflow_runs_count=1,
        deployments_count=0,
    )
    meta = get_sync_metadata(db_path, "Bhavya412/cicd-analytics-dashboard")
    assert meta is not None
    assert meta["workflow_runs_count"] == 1
    assert meta["deployments_count"] == 0


def test_workflow_runs_are_never_counted_as_deployments(tmp_path: Path) -> None:
    """Deployments table and summary remain empty even when workflow runs exist."""
    db_path = tmp_path / "isolation_test.db"
    upsert_workflow_runs(
        db_path,
        [
            {
                "id": 999,
                "workflow_name": "Deploy",
                "branch": "main",
                "status": "completed",
                "conclusion": "success",
            }
        ],
    )

    deployments = get_deployments(db_path)
    assert deployments == []
    summary = calculate_deployment_summary(deployments)
    assert summary["total_deployments"] == 0

    upsert_deployments(
        db_path,
        [
            {
                "id": 5001,
                "environment": "production",
                "ref": "main",
                "sha": "def5678",
                "creator": "Bhavya412",
                "description": "Prod release",
                "latest_status": "success",
                "status_description": "Deployed cleanly",
                "created_at": "2026-05-04T08:00:00Z",
                "updated_at": "2026-05-04T08:01:00Z",
                "status_updated_at": "2026-05-04T08:01:00Z",
                "target_url": "https://example.com",
            }
        ],
    )
    stored_deps = get_deployments(db_path)
    assert len(stored_deps) == 1
    summary_after = calculate_deployment_summary(stored_deps)
    assert summary_after["total_deployments"] == 1
    assert summary_after["successful_deployments"] == 1


def test_filters_and_daily_trends() -> None:
    """Filtering and daily trend aggregation return accurate subsets."""
    runs = [
        {
            "id": 1,
            "workflow_name": "CI",
            "branch": "main",
            "status": "completed",
            "conclusion": "success",
            "created_at": "2026-05-01T10:00:00Z",
        },
        {
            "id": 2,
            "workflow_name": "Lint",
            "branch": "dev",
            "status": "completed",
            "conclusion": "failure",
            "created_at": "2026-05-01T12:00:00Z",
        },
    ]

    filtered = filter_workflow_runs(runs, branch="main", status_filter="success", workflow_name="CI")
    assert len(filtered) == 1
    assert int(filtered.iloc[0]["id"]) == 1

    trends = daily_build_trends(runs)
    assert len(trends) == 1
    assert int(trends.iloc[0]["total_builds"]) == 2
    assert int(trends.iloc[0]["successful_builds"]) == 1
    assert int(trends.iloc[0]["failed_builds"]) == 1


def test_date_range_filtering_and_duration_trends() -> None:
    """Date presets, custom date range, duration trends, and repo analytics work accurately."""
    runs = [
        {
            "id": 1,
            "workflow_name": "CI",
            "branch": "main",
            "event": "push",
            "triggered_by": "Bhavya412",
            "status": "completed",
            "conclusion": "success",
            "created_at": "2026-05-01T10:00:00Z",
            "duration_seconds": 40.0,
        },
        {
            "id": 2,
            "workflow_name": "CI",
            "branch": "feature/ui",
            "event": "pull_request",
            "triggered_by": "Bhavya412",
            "status": "completed",
            "conclusion": "failure",
            "created_at": "2026-05-20T10:00:00Z",
            "duration_seconds": 80.0,
        },
        {
            "id": 3,
            "workflow_name": "Deploy",
            "branch": "main",
            "event": "workflow_dispatch",
            "triggered_by": "Bhavya412",
            "status": "completed",
            "conclusion": "success",
            "created_at": "2026-05-25T10:00:00Z",
            "duration_seconds": 100.0,
        },
    ]

    ref = datetime(2026, 5, 26, 0, 0, tzinfo=timezone.utc)
    last_7 = filter_by_date_range(runs, "Last 7 days", reference_time=ref)
    assert [int(x) for x in last_7["id"].tolist()] == [2, 3]

    custom = filter_by_date_range(
        runs,
        "Custom date range",
        start_date=date(2026, 5, 19),
        end_date=date(2026, 5, 21),
    )
    assert [int(x) for x in custom["id"].tolist()] == [2]

    dur = duration_trends(runs)
    assert len(dur) == 3
    wf_trends = workflow_execution_trends(runs)
    assert not wf_trends.empty
    activity = repository_activity_analytics(runs)
    assert len(activity["by_branch"]) == 2
    assert len(activity["by_event"]) == 3


def test_metric_trends_and_status_change_detection() -> None:
    """Historical trends require >= 4 runs and detect real build transitions."""
    assert calculate_metric_trends([{"id": 1, "created_at": "2026-05-01T00:00:00Z"}])["total_builds"] is None

    runs = [
        {"id": 1, "workflow_name": "CI", "branch": "main", "status": "completed", "conclusion": "failure", "created_at": "2026-05-01T10:00:00Z", "duration_seconds": 50.0},
        {"id": 2, "workflow_name": "CI", "branch": "main", "status": "completed", "conclusion": "failure", "created_at": "2026-05-02T10:00:00Z", "duration_seconds": 60.0},
        {"id": 3, "workflow_name": "CI", "branch": "main", "status": "completed", "conclusion": "success", "created_at": "2026-05-03T10:00:00Z", "duration_seconds": 40.0},
        {"id": 4, "workflow_name": "CI", "branch": "main", "status": "completed", "conclusion": "success", "created_at": "2026-05-04T10:00:00Z", "duration_seconds": 30.0},
    ]
    trends = calculate_metric_trends(runs)
    assert trends["success_rate"] is not None
    assert trends["success_rate"]["delta"] == 100.0

    changes = detect_status_changes(runs)
    assert len(changes) == 1
    assert changes[0]["from_status"] == "failure"
    assert changes[0]["to_status"] == "success"


def test_safe_schema_migration_and_sync_history(tmp_path: Path) -> None:
    """Legacy workflow_runs tables migrate cleanly without losing existing records."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE workflow_runs (
            id INTEGER PRIMARY KEY,
            workflow_id INTEGER,
            workflow_name TEXT,
            branch TEXT,
            status TEXT,
            conclusion TEXT,
            triggered_by TEXT,
            commit_sha TEXT,
            created_at TEXT,
            updated_at TEXT,
            started_at TEXT,
            duration_seconds REAL,
            html_url TEXT,
            synced_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO workflow_runs (id, workflow_name, synced_at) VALUES (77, 'Legacy CI', '2026-05-01T00:00:00Z')"
    )
    conn.commit()
    conn.close()

    init_db(db_path)
    runs = get_workflow_runs(db_path)
    assert len(runs) == 1
    assert runs[0]["id"] == 77
    assert "commit_message" in runs[0]
    assert "event" in runs[0]

    update_sync_metadata(db_path, "Bhavya412/cicd-analytics-dashboard", "success", 1, 0)
    history = get_sync_history(db_path, "Bhavya412/cicd-analytics-dashboard")
    assert len(history) == 1
    assert history[0]["status"] == "success"
