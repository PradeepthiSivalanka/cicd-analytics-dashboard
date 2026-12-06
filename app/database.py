"""SQLite persistence layer with safe migrations for workflow runs, deployments, and sync logs."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any, Iterator


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_connection(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with row factory and ensure clean closure."""
    resolved = Path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(
    cursor: sqlite3.Cursor, table_name: str, column_name: str, column_def: str
) -> None:
    """Safely add a column to an existing SQLite table if missing."""
    existing = {
        row[1] for row in cursor.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in existing:
        cursor.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}"
        )


def init_db(db_path: Path | str) -> None:
    """Create required SQLite tables and run idempotent schema migrations."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_runs (
                id INTEGER PRIMARY KEY,
                workflow_id INTEGER,
                workflow_name TEXT,
                branch TEXT,
                status TEXT,
                conclusion TEXT,
                triggered_by TEXT,
                commit_sha TEXT,
                commit_message TEXT,
                event TEXT,
                run_number INTEGER,
                created_at TEXT,
                updated_at TEXT,
                started_at TEXT,
                duration_seconds REAL,
                html_url TEXT,
                synced_at TEXT NOT NULL
            )
            """
        )
        # Safe migrations for pre-existing databases
        _ensure_column(cursor, "workflow_runs", "commit_message", "TEXT")
        _ensure_column(cursor, "workflow_runs", "event", "TEXT")
        _ensure_column(cursor, "workflow_runs", "run_number", "INTEGER")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS deployments (
                id INTEGER PRIMARY KEY,
                environment TEXT,
                ref TEXT,
                sha TEXT,
                creator TEXT,
                description TEXT,
                latest_status TEXT,
                status_description TEXT,
                created_at TEXT,
                updated_at TEXT,
                status_updated_at TEXT,
                target_url TEXT,
                synced_at TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_metadata (
                repo_full_name TEXT PRIMARY KEY,
                last_sync_at TEXT,
                status TEXT NOT NULL,
                workflow_runs_count INTEGER NOT NULL DEFAULT 0,
                deployments_count INTEGER NOT NULL DEFAULT 0,
                error_message TEXT
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_full_name TEXT NOT NULL,
                status TEXT NOT NULL,
                workflow_runs_count INTEGER NOT NULL DEFAULT 0,
                deployments_count INTEGER NOT NULL DEFAULT 0,
                message TEXT,
                synced_at TEXT NOT NULL
            )
            """
        )


def upsert_workflow_runs(
    db_path: Path | str, runs: list[dict[str, Any]]
) -> int:
    """Insert or update workflow run records using SQLite UPSERT."""
    init_db(db_path)
    if not runs:
        return 0

    synced_at = _utc_now_iso()
    sql = """
        INSERT INTO workflow_runs (
            id, workflow_id, workflow_name, branch, status, conclusion,
            triggered_by, commit_sha, commit_message, event, run_number,
            created_at, updated_at, started_at, duration_seconds, html_url, synced_at
        )
        VALUES (
            :id, :workflow_id, :workflow_name, :branch, :status, :conclusion,
            :triggered_by, :commit_sha, :commit_message, :event, :run_number,
            :created_at, :updated_at, :started_at, :duration_seconds, :html_url, :synced_at
        )
        ON CONFLICT(id) DO UPDATE SET
            workflow_id = excluded.workflow_id,
            workflow_name = excluded.workflow_name,
            branch = excluded.branch,
            status = excluded.status,
            conclusion = excluded.conclusion,
            triggered_by = excluded.triggered_by,
            commit_sha = excluded.commit_sha,
            commit_message = excluded.commit_message,
            event = excluded.event,
            run_number = excluded.run_number,
            created_at = excluded.created_at,
            updated_at = excluded.updated_at,
            started_at = excluded.started_at,
            duration_seconds = excluded.duration_seconds,
            html_url = excluded.html_url,
            synced_at = excluded.synced_at
    """

    rows = []
    for run in runs:
        if run.get("id") is None:
            continue
        rows.append(
            {
                "id": int(run["id"]),
                "workflow_id": run.get("workflow_id"),
                "workflow_name": run.get("workflow_name"),
                "branch": run.get("branch"),
                "status": run.get("status"),
                "conclusion": run.get("conclusion"),
                "triggered_by": run.get("triggered_by"),
                "commit_sha": run.get("commit_sha"),
                "commit_message": run.get("commit_message"),
                "event": run.get("event"),
                "run_number": run.get("run_number"),
                "created_at": run.get("created_at"),
                "updated_at": run.get("updated_at"),
                "started_at": run.get("started_at"),
                "duration_seconds": run.get("duration_seconds"),
                "html_url": run.get("html_url"),
                "synced_at": synced_at,
            }
        )

    if not rows:
        return 0

    with get_connection(db_path) as conn:
        conn.executemany(sql, rows)

    return len(rows)


def upsert_deployments(
    db_path: Path | str, deployments: list[dict[str, Any]]
) -> int:
    """Insert or update deployment records using SQLite UPSERT."""
    init_db(db_path)
    if not deployments:
        return 0

    synced_at = _utc_now_iso()
    sql = """
        INSERT INTO deployments (
            id, environment, ref, sha, creator, description,
            latest_status, status_description, created_at, updated_at,
            status_updated_at, target_url, synced_at
        )
        VALUES (
            :id, :environment, :ref, :sha, :creator, :description,
            :latest_status, :status_description, :created_at, :updated_at,
            :status_updated_at, :target_url, :synced_at
        )
        ON CONFLICT(id) DO UPDATE SET
            environment = excluded.environment,
            ref = excluded.ref,
            sha = excluded.sha,
            creator = excluded.creator,
            description = excluded.description,
            latest_status = excluded.latest_status,
            status_description = excluded.status_description,
            created_at = excluded.created_at,
            updated_at = excluded.updated_at,
            status_updated_at = excluded.status_updated_at,
            target_url = excluded.target_url,
            synced_at = excluded.synced_at
    """

    rows = []
    for dep in deployments:
        if dep.get("id") is None:
            continue
        rows.append(
            {
                "id": int(dep["id"]),
                "environment": dep.get("environment"),
                "ref": dep.get("ref"),
                "sha": dep.get("sha"),
                "creator": dep.get("creator"),
                "description": dep.get("description"),
                "latest_status": dep.get("latest_status"),
                "status_description": dep.get("status_description"),
                "created_at": dep.get("created_at"),
                "updated_at": dep.get("updated_at"),
                "status_updated_at": dep.get("status_updated_at"),
                "target_url": dep.get("target_url"),
                "synced_at": synced_at,
            }
        )

    if not rows:
        return 0

    with get_connection(db_path) as conn:
        conn.executemany(sql, rows)

    return len(rows)


def update_sync_metadata(
    db_path: Path | str,
    repo_full_name: str,
    status: str,
    workflow_runs_count: int = 0,
    deployments_count: int = 0,
    error_message: str | None = None,
    last_sync_at: str | None = None,
    record_history: bool = True,
) -> None:
    """Record or update synchronization metadata and append to sync history."""
    init_db(db_path)
    sync_time = last_sync_at or _utc_now_iso()

    sql = """
        INSERT INTO sync_metadata (
            repo_full_name, last_sync_at, status,
            workflow_runs_count, deployments_count, error_message
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(repo_full_name) DO UPDATE SET
            last_sync_at = excluded.last_sync_at,
            status = excluded.status,
            workflow_runs_count = excluded.workflow_runs_count,
            deployments_count = excluded.deployments_count,
            error_message = excluded.error_message
    """

    history_msg = (
        error_message
        if error_message
        else f"Synced {int(workflow_runs_count)} workflow run(s) and {int(deployments_count)} deployment(s)."
    )

    with get_connection(db_path) as conn:
        conn.execute(
            sql,
            (
                repo_full_name,
                sync_time,
                status,
                int(workflow_runs_count),
                int(deployments_count),
                error_message,
            ),
        )
        if record_history:
            conn.execute(
                """
                INSERT INTO sync_history (
                    repo_full_name, status, workflow_runs_count,
                    deployments_count, message, synced_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    repo_full_name,
                    status,
                    int(workflow_runs_count),
                    int(deployments_count),
                    history_msg,
                    sync_time,
                ),
            )


def get_workflow_runs(db_path: Path | str) -> list[dict[str, Any]]:
    """Fetch all persisted workflow runs ordered by creation time descending."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            SELECT *
            FROM workflow_runs
            ORDER BY COALESCE(created_at, '') DESC, id DESC
            """
        )
        return [dict(row) for row in cursor.fetchall()]


def get_deployments(db_path: Path | str) -> list[dict[str, Any]]:
    """Fetch all persisted deployments ordered by creation time descending."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            SELECT *
            FROM deployments
            ORDER BY COALESCE(created_at, '') DESC, id DESC
            """
        )
        return [dict(row) for row in cursor.fetchall()]


def get_sync_metadata(
    db_path: Path | str, repo_full_name: str | None = None
) -> dict[str, Any] | None:
    """Fetch the latest sync metadata record for the repository."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        if repo_full_name:
            cursor = conn.execute(
                "SELECT * FROM sync_metadata WHERE repo_full_name = ?",
                (repo_full_name,),
            )
        else:
            cursor = conn.execute(
                "SELECT * FROM sync_metadata ORDER BY COALESCE(last_sync_at, '') DESC LIMIT 1"
            )
        row = cursor.fetchone()
        return dict(row) if row else None


def get_sync_history(
    db_path: Path | str, repo_full_name: str | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    """Fetch synchronization history events ordered newest first."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        if repo_full_name:
            cursor = conn.execute(
                """
                SELECT * FROM sync_history
                WHERE repo_full_name = ?
                ORDER BY synced_at DESC, id DESC
                LIMIT ?
                """,
                (repo_full_name, limit),
            )
        else:
            cursor = conn.execute(
                """
                SELECT * FROM sync_history
                ORDER BY synced_at DESC, id DESC
                LIMIT ?
                """,
                (limit,),
            )
        return [dict(row) for row in cursor.fetchall()]
