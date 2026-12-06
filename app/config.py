"""Configuration management for the CI/CD Pipeline Analytics Dashboard."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class AppConfig:
    """Application configuration loaded from environment variables."""

    github_token: str
    github_owner: str
    github_repo: str
    database_path: str
    request_timeout: int = 15

    @property
    def repo_full_name(self) -> str:
        """Return owner/repo string."""
        return f"{self.github_owner}/{self.github_repo}"

    @property
    def repo_url(self) -> str:
        """Return the GitHub repository HTML URL."""
        return f"https://github.com/{self.github_owner}/{self.github_repo}"

    @property
    def has_token(self) -> bool:
        """Return True if a non-placeholder GitHub token is configured."""
        placeholder_values = {
            "",
            "your_github_personal_access_token",
            "your_token_here",
        }
        return self.github_token not in placeholder_values

    @property
    def resolved_database_path(self) -> Path:
        """Return an absolute Path for the SQLite database file."""
        db_path = Path(self.database_path)
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path
        return db_path


def get_config(env_path: Path | str | None = None) -> AppConfig:
    """Load configuration from .env and environment variables."""
    target_env = Path(env_path) if env_path else PROJECT_ROOT / ".env"
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=True)
    else:
        load_dotenv(override=False)

    github_token = os.getenv("GITHUB_TOKEN", "").strip()
    github_owner = os.getenv("GITHUB_OWNER", "Bhavya412").strip() or "Bhavya412"
    github_repo = (
        os.getenv("GITHUB_REPO", "cicd-analytics-dashboard").strip()
        or "cicd-analytics-dashboard"
    )
    database_path = (
        os.getenv("DATABASE_PATH", "database/cicd_dashboard.db").strip()
        or "database/cicd_dashboard.db"
    )

    timeout_raw = os.getenv("GITHUB_REQUEST_TIMEOUT", "15").strip()
    try:
        request_timeout = max(1, int(timeout_raw))
    except ValueError:
        request_timeout = 15

    return AppConfig(
        github_token=github_token,
        github_owner=github_owner,
        github_repo=github_repo,
        database_path=database_path,
        request_timeout=request_timeout,
    )
