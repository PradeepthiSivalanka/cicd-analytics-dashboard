"""Unit tests for the GitHub REST API integration service using mocked responses."""

from pathlib import Path
import sys
from unittest.mock import MagicMock

import pytest
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.github_service import (
    GitHubAPIError,
    GitHubService,
    compute_duration_seconds,
)


def _make_mock_response(
    status_code: int = 200,
    json_data=None,
    headers: dict | None = None,
    text: str = "",
    json_error: Exception | None = None,
) -> MagicMock:
    """Create a mocked requests.Response object."""
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.headers = headers or {}
    response.text = text
    if json_error is not None:
        response.json.side_effect = json_error
    else:
        response.json.return_value = json_data
    return response


def test_fetch_workflow_runs_success() -> None:
    """Successful API response parses all workflow run fields and computes duration."""
    mock_session = MagicMock(spec=requests.Session)
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_data={
            "total_count": 1,
            "workflow_runs": [
                {
                    "id": 123456,
                    "workflow_id": 99,
                    "name": "CI Pipeline",
                    "head_branch": "main",
                    "status": "completed",
                    "conclusion": "success",
                    "actor": {"login": "Bhavya412"},
                    "head_sha": "abcdef1234567890",
                    "created_at": "2026-05-01T10:00:00Z",
                    "run_started_at": "2026-05-01T10:00:10Z",
                    "updated_at": "2026-05-01T10:01:40Z",
                    "html_url": "https://github.com/Bhavya412/cicd-analytics-dashboard/actions/runs/123456",
                }
            ],
        },
    )

    service = GitHubService(
        owner="Bhavya412",
        repo="cicd-analytics-dashboard",
        token="fake-test-token",
        session=mock_session,
    )
    runs = service.fetch_workflow_runs()

    assert len(runs) == 1
    run = runs[0]
    assert run["id"] == 123456
    assert run["workflow_id"] == 99
    assert run["workflow_name"] == "CI Pipeline"
    assert run["branch"] == "main"
    assert run["status"] == "completed"
    assert run["conclusion"] == "success"
    assert run["triggered_by"] == "Bhavya412"
    assert run["commit_sha"] == "abcdef1234567890"
    assert run["duration_seconds"] == 90.0
    assert run["html_url"].endswith("/123456")


def test_fetch_deployments_with_latest_status() -> None:
    """Deployments endpoint fetches each deployment and its latest status."""
    mock_session = MagicMock(spec=requests.Session)
    deployments_resp = _make_mock_response(
        status_code=200,
        json_data=[
            {
                "id": 777,
                "environment": "production",
                "ref": "main",
                "sha": "111222333",
                "creator": {"login": "Bhavya412"},
                "description": "Release v1.0",
                "created_at": "2026-05-01T12:00:00Z",
                "updated_at": "2026-05-01T12:02:00Z",
                "url": "https://api.github.com/repos/Bhavya412/cicd-analytics-dashboard/deployments/777",
            }
        ],
    )
    statuses_resp = _make_mock_response(
        status_code=200,
        json_data=[
            {
                "state": "success",
                "description": "Deployment finished",
                "updated_at": "2026-05-01T12:02:00Z",
                "target_url": "https://dashboard.example.com",
            }
        ],
    )
    mock_session.get.side_effect = [deployments_resp, statuses_resp]

    service = GitHubService(
        owner="Bhavya412",
        repo="cicd-analytics-dashboard",
        token="fake-test-token",
        session=mock_session,
    )
    deployments = service.fetch_deployments()

    assert len(deployments) == 1
    assert deployments[0]["id"] == 777
    assert deployments[0]["environment"] == "production"
    assert deployments[0]["latest_status"] == "success"
    assert deployments[0]["creator"] == "Bhavya412"
    assert deployments[0]["target_url"] == "https://dashboard.example.com"


def test_authentication_error_401() -> None:
    """HTTP 401 raises a clear GitHubAPIError authentication message."""
    mock_session = MagicMock(spec=requests.Session)
    mock_session.get.return_value = _make_mock_response(
        status_code=401,
        json_data={"message": "Bad credentials"},
    )

    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)
    with pytest.raises(GitHubAPIError) as exc_info:
        service.fetch_workflow_runs()

    assert exc_info.value.status_code == 401
    assert "Authentication failed" in exc_info.value.message


def test_rate_limit_error_403() -> None:
    """HTTP 403 with zero remaining rate limit raises a readable rate-limit error."""
    mock_session = MagicMock(spec=requests.Session)
    mock_session.get.return_value = _make_mock_response(
        status_code=403,
        headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1777777777"},
        json_data={"message": "API rate limit exceeded"},
    )

    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)
    with pytest.raises(GitHubAPIError) as exc_info:
        service.fetch_workflow_runs()

    assert exc_info.value.status_code == 403
    assert "rate limit exceeded" in exc_info.value.message.lower()


def test_permission_and_not_found_errors() -> None:
    """HTTP 403 permission error and HTTP 404 raise descriptive GitHubAPIError."""
    mock_session = MagicMock(spec=requests.Session)
    mock_session.get.return_value = _make_mock_response(
        status_code=403,
        headers={"X-RateLimit-Remaining": "4999"},
        json_data={"message": "Resource not accessible by personal access token"},
    )
    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)

    with pytest.raises(GitHubAPIError) as perm_err:
        service.fetch_workflow_runs()
    assert perm_err.value.status_code == 403
    assert "Permission denied" in perm_err.value.message

    mock_session.get.return_value = _make_mock_response(
        status_code=404,
        json_data={"message": "Not Found"},
    )
    with pytest.raises(GitHubAPIError) as not_found_err:
        service.fetch_deployments()
    assert not_found_err.value.status_code == 404
    assert "not found" in not_found_err.value.message.lower()


def test_network_errors() -> None:
    """Timeouts and connection failures are wrapped into readable GitHubAPIError."""
    mock_session = MagicMock(spec=requests.Session)
    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)

    mock_session.get.side_effect = requests.exceptions.Timeout("Read timed out")
    with pytest.raises(GitHubAPIError) as timeout_err:
        service.fetch_workflow_runs()
    assert "timed out" in timeout_err.value.message.lower()

    mock_session.get.side_effect = requests.exceptions.ConnectionError("DNS failure")
    with pytest.raises(GitHubAPIError) as conn_err:
        service.fetch_workflow_runs()
    assert "connection error" in conn_err.value.message.lower()


def test_missing_api_fields_handled_safely() -> None:
    """Missing optional fields or empty lists do not crash parsing or invent durations."""
    mock_session = MagicMock(spec=requests.Session)
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_data={
            "workflow_runs": [
                {
                    "id": 888,
                    "status": "completed",
                    # missing actor, run_started_at, updated_at, head_branch, conclusion
                }
            ]
        },
    )

    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)
    runs = service.fetch_workflow_runs()

    assert len(runs) == 1
    assert runs[0]["id"] == 888
    assert runs[0]["triggered_by"] is None
    assert runs[0]["duration_seconds"] is None
    assert runs[0]["workflow_name"] == "Unnamed Workflow"

    # Empty response dict returns []
    mock_session.get.return_value = _make_mock_response(status_code=200, json_data={})
    assert service.fetch_workflow_runs() == []

    # Duration helper never invents values when timestamps are missing
    assert compute_duration_seconds(None, "2026-05-01T10:00:00Z", "completed") is None
    assert compute_duration_seconds("2026-05-01T10:00:00Z", None, "completed") is None


def test_invalid_response_formats() -> None:
    """Invalid JSON or unexpected payload types raise GitHubAPIError."""
    mock_session = MagicMock(spec=requests.Session)
    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)

    # Invalid JSON body
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_error=ValueError("Expecting value"),
    )
    with pytest.raises(GitHubAPIError) as json_err:
        service.fetch_workflow_runs()
    assert "Invalid JSON" in json_err.value.message

    # Top-level list instead of dict for workflow runs
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_data=["unexpected", "list"],
    )
    with pytest.raises(GitHubAPIError) as format_err:
        service.fetch_workflow_runs()
    assert "Invalid response format" in format_err.value.message

    # Non-list workflow_runs field
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_data={"workflow_runs": "not-a-list"},
    )
    with pytest.raises(GitHubAPIError) as field_err:
        service.fetch_workflow_runs()
    assert "Invalid response format" in field_err.value.message

    # Dict instead of list for deployments
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_data={"unexpected": "dict"},
    )
    with pytest.raises(GitHubAPIError) as dep_err:
        service.fetch_deployments()
    assert "Invalid response format" in dep_err.value.message


def test_workflow_runs_pagination_and_commit_fields() -> None:
    """Pagination fetches multiple pages and extracts commit message and trigger event."""
    mock_session = MagicMock(spec=requests.Session)
    page1 = _make_mock_response(
        status_code=200,
        json_data={
            "total_count": 3,
            "workflow_runs": [
                {
                    "id": 1,
                    "name": "CI",
                    "event": "push",
                    "head_commit": {"message": "feat: add redesign\n\nDetails"},
                    "status": "completed",
                    "conclusion": "success",
                },
                {
                    "id": 2,
                    "name": "CI",
                    "event": "pull_request",
                    "display_title": "PR #12",
                    "status": "completed",
                    "conclusion": "failure",
                },
            ],
        },
    )
    page2 = _make_mock_response(
        status_code=200,
        json_data={
            "total_count": 3,
            "workflow_runs": [
                {
                    "id": 3,
                    "name": "CI",
                    "event": "workflow_dispatch",
                    "status": "completed",
                    "conclusion": "success",
                }
            ],
        },
    )
    mock_session.get.side_effect = [page1, page2]

    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)
    runs = service.fetch_workflow_runs(per_page=2, max_pages=3)

    assert len(runs) == 3
    assert runs[0]["commit_message"] == "feat: add redesign"
    assert runs[0]["event"] == "push"
    assert runs[1]["commit_message"] == "PR #12"
    assert runs[2]["event"] == "workflow_dispatch"


def test_validate_repository_success_and_error() -> None:
    """Repository validation returns metadata on 200 and raises GitHubAPIError on 404."""
    mock_session = MagicMock(spec=requests.Session)
    mock_session.get.return_value = _make_mock_response(
        status_code=200,
        json_data={
            "full_name": "Bhavya412/cicd-analytics-dashboard",
            "private": False,
            "default_branch": "main",
            "visibility": "public",
            "html_url": "https://github.com/Bhavya412/cicd-analytics-dashboard",
        },
    )
    service = GitHubService("Bhavya412", "cicd-analytics-dashboard", session=mock_session)
    meta = service.validate_repository()
    assert meta["full_name"] == "Bhavya412/cicd-analytics-dashboard"
    assert meta["default_branch"] == "main"

    mock_session.get.return_value = _make_mock_response(status_code=404)
    with pytest.raises(GitHubAPIError) as exc_info:
        service.validate_repository()
    assert exc_info.value.status_code == 404
