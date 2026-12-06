"""Deployment data processing, filtering, and formatting helpers."""

from typing import Any
import pandas as pd

DEPLOYMENT_COLUMNS = [
    "id",
    "environment",
    "ref",
    "sha",
    "creator",
    "description",
    "latest_status",
    "status_description",
    "created_at",
    "updated_at",
    "status_updated_at",
    "target_url",
    "synced_at",
]


def deployments_to_dataframe(
    deployments: list[dict[str, Any]] | pd.DataFrame,
) -> pd.DataFrame:
    """Convert deployment records into a normalized Pandas DataFrame."""
    if isinstance(deployments, pd.DataFrame):
        df = deployments.copy()
    elif not deployments:
        df = pd.DataFrame(columns=DEPLOYMENT_COLUMNS)
    else:
        df = pd.DataFrame(deployments)

    for col in DEPLOYMENT_COLUMNS:
        if col not in df.columns:
            df[col] = None

    if not df.empty:
        df["short_sha"] = df["sha"].fillna("").astype(str).str[:7]
    else:
        df["short_sha"] = pd.Series(dtype="object")

    return df


def filter_deployments(
    deployments: list[dict[str, Any]] | pd.DataFrame,
    environment: str | None = None,
    status_filter: str | None = None,
) -> pd.DataFrame:
    """Filter deployments by environment and latest status."""
    df = deployments_to_dataframe(deployments)
    if df.empty:
        return df

    if environment and environment != "All":
        df = df[df["environment"].fillna("unknown") == environment]

    if status_filter and status_filter != "All":
        target = status_filter.strip().lower()
        states = df["latest_status"].fillna("unknown").astype(str).str.strip().str.lower()
        df = df[states == target]

    return df.reset_index(drop=True)


def calculate_deployment_summary(
    deployments: list[dict[str, Any]] | pd.DataFrame,
) -> dict[str, Any]:
    """Compute deployment metrics strictly from actual deployment records."""
    df = deployments_to_dataframe(deployments)
    if df.empty:
        return {
            "total_deployments": 0,
            "environments": 0,
            "successful_deployments": 0,
            "failed_deployments": 0,
            "pending_deployments": 0,
        }

    states = df["latest_status"].fillna("unknown").astype(str).str.strip().str.lower()
    environments = (
        df["environment"]
        .dropna()
        .astype(str)
        .str.strip()
        .replace("", pd.NA)
        .dropna()
        .nunique()
    )

    return {
        "total_deployments": int(len(df)),
        "environments": int(environments),
        "successful_deployments": int(states.isin({"success"}).sum()),
        "failed_deployments": int(states.isin({"failure", "error"}).sum()),
        "pending_deployments": int(
            states.isin({"pending", "queued", "in_progress", "waiting"}).sum()
        ),
    }


def format_deployment_status(status: str | None) -> str:
    """Format a GitHub deployment state into a readable label."""
    normalized = (status or "unknown").strip().lower()
    mapping = {
        "success": "Success",
        "failure": "Failure",
        "error": "Error",
        "pending": "Pending",
        "queued": "Queued",
        "in_progress": "In Progress",
        "inactive": "Inactive",
        "unknown": "Unknown",
    }
    return mapping.get(normalized, normalized.replace("_", " ").title())
