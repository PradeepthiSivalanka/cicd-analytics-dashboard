"""GitHub REST API client for fetching workflow runs, deployments, and repo metadata."""

from datetime import datetime
from typing import Any
import requests

GITHUB_API_BASE = "https://api.github.com"


class GitHubAPIError(Exception):
    """Raised when a GitHub REST API call fails or returns an invalid payload."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _parse_iso_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string safely into a timezone-aware datetime."""
    if not value or not isinstance(value, str):
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def compute_duration_seconds(
    started_at: str | None,
    updated_at: str | None,
    status: str | None,
) -> float | None:
    """Compute execution duration in seconds only when reliable timestamps exist.

    Returns None when timestamps are missing, invalid, or the run has not completed.
    """
    if (status or "").lower() != "completed":
        return None

    start_dt = _parse_iso_timestamp(started_at)
    end_dt = _parse_iso_timestamp(updated_at)
    if start_dt is None or end_dt is None:
        return None

    delta = (end_dt - start_dt).total_seconds()
    if delta < 0:
        return None
    return round(delta, 2)


class GitHubService:
    """Client for interacting with GitHub Actions, Deployments, and Repository REST APIs."""

    def __init__(
        self,
        owner: str,
        repo: str,
        token: str = "",
        timeout: int = 15,
        session: requests.Session | None = None,
    ) -> None:
        self.owner = owner
        self.repo = repo
        self.token = token.strip() if token else ""
        self.timeout = timeout
        self.session = session or requests.Session()
        self.last_rate_limit: dict[str, str] = {}

    def _build_headers(self) -> dict[str, str]:
        """Build standard GitHub API v3 request headers."""
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pipeline-iq-dashboard",
        }
        placeholder_tokens = {
            "",
            "your_github_personal_access_token",
            "your_token_here",
        }
        if self.token not in placeholder_tokens:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _extract_error_detail(self, response: requests.Response) -> str:
        """Extract a readable message from an error response body when available."""
        try:
            payload = response.json()
            if isinstance(payload, dict) and payload.get("message"):
                return str(payload["message"])
        except (ValueError, TypeError):
            pass
        return response.text.strip() if getattr(response, "text", None) else ""

    def _capture_rate_limit(self, response: requests.Response) -> None:
        """Record rate limit headers from response when present."""
        headers = getattr(response, "headers", None) or {}
        if "X-RateLimit-Remaining" in headers or "X-RateLimit-Limit" in headers:
            self.last_rate_limit = {
                "limit": str(headers.get("X-RateLimit-Limit", "")),
                "remaining": str(headers.get("X-RateLimit-Remaining", "")),
                "reset": str(headers.get("X-RateLimit-Reset", "")),
            }

    def _request_json(
        self, url: str, params: dict[str, Any] | None = None
    ) -> Any:
        """Execute a GET request and return parsed JSON with thorough error handling."""
        try:
            response = self.session.get(
                url,
                headers=self._build_headers(),
                params=params,
                timeout=self.timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise GitHubAPIError(
                f"GitHub API request timed out after {self.timeout}s while accessing {url}."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise GitHubAPIError(
                "Network connection error while contacting GitHub API. "
                "Please check your internet connection."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise GitHubAPIError(
                f"Unexpected network failure while calling GitHub API: {exc}"
            ) from exc

        self._capture_rate_limit(response)
        status_code = response.status_code

        if status_code == 401:
            detail = self._extract_error_detail(response)
            suffix = f" ({detail})" if detail else ""
            raise GitHubAPIError(
                "Authentication failed (HTTP 401): Invalid or missing GitHub Personal "
                f"Access Token{suffix}. Please verify GITHUB_TOKEN in your .env file.",
                status_code=401,
            )

        if status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            reset_ts = response.headers.get("X-RateLimit-Reset")
            detail = self._extract_error_detail(response)
            is_rate_limit = remaining == "0" or "rate limit" in detail.lower()
            if is_rate_limit:
                reset_note = ""
                if reset_ts and str(reset_ts).isdigit():
                    reset_dt = datetime.fromtimestamp(int(reset_ts)).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                    reset_note = f" Rate limit resets at {reset_dt}."
                raise GitHubAPIError(
                    "GitHub API rate limit exceeded (HTTP 403)."
                    f"{reset_note} Add or verify your GITHUB_TOKEN to increase limits.",
                    status_code=403,
                )
            suffix = f" ({detail})" if detail else ""
            raise GitHubAPIError(
                "Permission denied (HTTP 403): Your GitHub token lacks required "
                f"repository permissions{suffix}.",
                status_code=403,
            )

        if status_code == 404:
            raise GitHubAPIError(
                f"Repository or endpoint not found (HTTP 404) for "
                f"'{self.owner}/{self.repo}'. Verify GITHUB_OWNER, GITHUB_REPO, "
                "and token access for private repositories.",
                status_code=404,
            )

        if status_code >= 400:
            detail = self._extract_error_detail(response)
            suffix = f": {detail}" if detail else ""
            raise GitHubAPIError(
                f"GitHub API returned HTTP {status_code}{suffix}.",
                status_code=status_code,
            )

        try:
            return response.json()
        except (ValueError, TypeError) as exc:
            raise GitHubAPIError(
                "Invalid JSON received from GitHub API."
            ) from exc

    def validate_repository(self) -> dict[str, Any]:
        """Validate repository existence and token access via GitHub API."""
        url = f"{GITHUB_API_BASE}/repos/{self.owner}/{self.repo}"
        payload = self._request_json(url)
        if not isinstance(payload, dict) or not payload.get("full_name"):
            raise GitHubAPIError(
                "Invalid response format from GitHub repository metadata endpoint."
            )
        return {
            "full_name": payload.get("full_name"),
            "private": bool(payload.get("private", False)),
            "default_branch": payload.get("default_branch") or "main",
            "visibility": payload.get("visibility") or "unknown",
            "html_url": payload.get("html_url"),
        }

    @staticmethod
    def _parse_workflow_run(raw_run: dict[str, Any]) -> dict[str, Any] | None:
        """Normalize a single GitHub workflow run payload into internal schema."""
        if not isinstance(raw_run, dict) or raw_run.get("id") is None:
            return None

        actor = raw_run.get("actor")
        triggering_actor = raw_run.get("triggering_actor")
        triggered_by = None
        if isinstance(actor, dict) and actor.get("login"):
            triggered_by = actor.get("login")
        elif isinstance(triggering_actor, dict) and triggering_actor.get("login"):
            triggered_by = triggering_actor.get("login")

        head_commit = raw_run.get("head_commit")
        commit_message = None
        if isinstance(head_commit, dict) and head_commit.get("message"):
            commit_message = str(head_commit["message"]).splitlines()[0].strip()
        elif raw_run.get("display_title"):
            commit_message = str(raw_run["display_title"]).splitlines()[0].strip()

        status = raw_run.get("status")
        started_at = raw_run.get("run_started_at")
        updated_at = raw_run.get("updated_at")

        return {
            "id": int(raw_run["id"]),
            "workflow_id": raw_run.get("workflow_id"),
            "workflow_name": raw_run.get("name") or raw_run.get("display_title") or "Unnamed Workflow",
            "branch": raw_run.get("head_branch"),
            "status": status,
            "conclusion": raw_run.get("conclusion"),
            "triggered_by": triggered_by,
            "commit_sha": raw_run.get("head_sha"),
            "commit_message": commit_message,
            "event": raw_run.get("event"),
            "run_number": raw_run.get("run_number"),
            "created_at": raw_run.get("created_at"),
            "updated_at": updated_at,
            "started_at": started_at,
            "duration_seconds": compute_duration_seconds(
                started_at=started_at,
                updated_at=updated_at,
                status=status,
            ),
            "html_url": raw_run.get("html_url"),
        }

    def fetch_workflow_runs(
        self, per_page: int = 100, max_pages: int = 5
    ) -> list[dict[str, Any]]:
        """Fetch workflow runs from GitHub Actions REST API with pagination."""
        url = f"{GITHUB_API_BASE}/repos/{self.owner}/{self.repo}/actions/runs"
        parsed_runs: list[dict[str, Any]] = []
        seen_ids: set[int] = set()

        for page in range(1, max(1, max_pages) + 1):
            payload = self._request_json(
                url, params={"per_page": per_page, "page": page}
            )

            if payload is None or payload == {}:
                break

            if not isinstance(payload, dict):
                raise GitHubAPIError(
                    "Invalid response format from GitHub workflow runs endpoint: expected JSON object."
                )

            raw_runs = payload.get("workflow_runs")
            if raw_runs is None:
                break

            if not isinstance(raw_runs, list):
                raise GitHubAPIError(
                    "Invalid response format: 'workflow_runs' must be a list."
                )

            for item in raw_runs:
                parsed = self._parse_workflow_run(item)
                if parsed is not None and parsed["id"] not in seen_ids:
                    seen_ids.add(parsed["id"])
                    parsed_runs.append(parsed)

            if len(raw_runs) < per_page:
                break
            total_count = payload.get("total_count")
            if isinstance(total_count, int) and len(parsed_runs) >= total_count:
                break

        return parsed_runs

    def fetch_deployment_latest_status(
        self, deployment_id: int
    ) -> dict[str, Any] | None:
        """Fetch the latest deployment status object for a deployment ID."""
        url = (
            f"{GITHUB_API_BASE}/repos/{self.owner}/{self.repo}"
            f"/deployments/{deployment_id}/statuses"
        )
        payload = self._request_json(url, params={"per_page": 1})

        if not payload:
            return None

        if not isinstance(payload, list):
            raise GitHubAPIError(
                "Invalid response format from deployment statuses endpoint: expected list."
            )

        first = payload[0]
        return first if isinstance(first, dict) else None

    def fetch_deployments(
        self, per_page: int = 50, max_pages: int = 3
    ) -> list[dict[str, Any]]:
        """Fetch deployments with pagination and enrich each with its latest status."""
        url = f"{GITHUB_API_BASE}/repos/{self.owner}/{self.repo}/deployments"
        deployments: list[dict[str, Any]] = []
        seen_ids: set[int] = set()

        for page in range(1, max(1, max_pages) + 1):
            payload = self._request_json(
                url, params={"per_page": per_page, "page": page}
            )

            if not payload:
                break

            if not isinstance(payload, list):
                raise GitHubAPIError(
                    "Invalid response format from GitHub deployments endpoint: expected JSON list."
                )

            for raw_dep in payload:
                if not isinstance(raw_dep, dict) or raw_dep.get("id") is None:
                    continue

                dep_id = int(raw_dep["id"])
                if dep_id in seen_ids:
                    continue
                seen_ids.add(dep_id)

                creator_obj = raw_dep.get("creator")
                creator = (
                    creator_obj.get("login") if isinstance(creator_obj, dict) else None
                )

                latest_status_obj = self.fetch_deployment_latest_status(dep_id)
                latest_state = (
                    latest_status_obj.get("state")
                    if latest_status_obj
                    else "unknown"
                )
                status_description = (
                    latest_status_obj.get("description")
                    if latest_status_obj
                    else None
                )
                status_updated_at = (
                    latest_status_obj.get("updated_at")
                    if latest_status_obj
                    else None
                )
                target_url = (
                    (latest_status_obj.get("target_url") if latest_status_obj else None)
                    or raw_dep.get("url")
                )

                deployments.append(
                    {
                        "id": dep_id,
                        "environment": raw_dep.get("environment") or "unknown",
                        "ref": raw_dep.get("ref"),
                        "sha": raw_dep.get("sha"),
                        "creator": creator,
                        "description": raw_dep.get("description"),
                        "latest_status": latest_state,
                        "status_description": status_description,
                        "created_at": raw_dep.get("created_at"),
                        "updated_at": raw_dep.get("updated_at"),
                        "status_updated_at": status_updated_at,
                        "target_url": target_url,
                    }
                )

            if len(payload) < per_page:
                break

        return deployments
