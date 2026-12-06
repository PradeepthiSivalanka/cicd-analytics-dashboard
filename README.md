# CI/CD Pipeline Analytics Dashboard

## 1. Project Overview

The **CI/CD Pipeline Analytics Dashboard** is a DevOps monitoring and analytics web application built with **Python**, **Streamlit**, **SQLite**, **Pandas**, and **Plotly**. It connects directly to the **GitHub REST API** to collect real GitHub Actions workflow runs and GitHub Deployment statuses for a target repository (`Bhavya412/cicd-analytics-dashboard`), stores them locally in SQLite using idempotent UPSERT operations, and visualizes pipeline health, build trends, and deployment history in an interactive dark-themed dashboard.

---

## 2. Features

- **Real GitHub REST API Integration**: Fetches authentic workflow run records and deployment statuses from GitHub.
- **Persistent SQLite Storage**: Automatically initializes `workflow_runs`, `deployments`, and `sync_metadata` tables with UPSERT deduplication so data persists across restarts.
- **Accurate CI/CD Analytics**: Computes total, successful, failed, running, and queued builds, success/failure rates (using completed builds as denominator while excluding cancelled, skipped, timed-out, and neutral runs from pass/fail counts), average build duration (only when valid timestamps exist), and daily build trends.
- **Dark DevOps Streamlit UI**: Interactive metric cards, branch/status/workflow filters, Plotly trend & outcome charts, build monitoring table, recent activity feed, deployment monitoring table, loading spinners, error alerts, and clear empty states.
- **Automated Testing & CI/CD**: Full Pytest suite with mocked GitHub API responses, automated on push/PR/dispatch via GitHub Actions.
- **Containerized Deployment**: Production-ready `Dockerfile` with persistent SQLite volume support.

---

## 3. Technology Stack

| Layer | Technology |
| :--- | :--- |
| Backend | Python 3.11+ |
| Dashboard UI | Streamlit |
| Database | SQLite (`sqlite3`) |
| External API | GitHub REST API (`requests`) |
| Data Processing | Pandas |
| Charts | Plotly |
| CI/CD Automation | GitHub Actions |
| Containerization | Docker |
| Testing | Pytest |
| Configuration | `python-dotenv` |
| Version Control | Git & GitHub |

---

## 4. Complete Folder Structure

```text
cicd-analytics-dashboard/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── main.py
│   ├── github_service.py
│   ├── database.py
│   ├── analytics.py
│   └── deployment.py
│
├── database/
│   └── .gitkeep
│
├── tests/
│   ├── test_analytics.py
│   └── test_github_service.py
│
├── .env.example
├── .gitignore
├── requirements.txt
├── Dockerfile
├── README.md
└── run.py
```

---

## 5. Explanation of Every Python Module

- **`app/__init__.py`**: Marks `app` as a Python package and exposes the package version.
- **`app/config.py`**: Loads environment variables from `.env` using `python-dotenv`, resolves the SQLite database path, validates whether a real GitHub token is configured, and returns an immutable `AppConfig` object.
- **`app/github_service.py`**: Implements `GitHubService` to call GitHub REST API endpoints (`/actions/runs`, `/deployments`, `/deployments/{id}/statuses`), computes execution duration safely when reliable timestamps exist, and handles HTTP 401, HTTP 403 (rate-limit and permissions), HTTP 404, timeouts, network errors, invalid JSON, and malformed payloads.
- **`app/database.py`**: Manages SQLite connection handling, schema initialization (`workflow_runs`, `deployments`, `sync_metadata`), idempotent `ON CONFLICT DO UPDATE` UPSERT queries, and read helpers.
- **`app/analytics.py`**: Uses Pandas to filter workflow runs, calculate build counts, completed-build success/failure percentages, average durations, daily build trends, and outcome distributions.
- **`app/deployment.py`**: Converts GitHub deployment records into Pandas DataFrames, summarizes deployment counts strictly from actual deployment records (never counting workflow runs as deployments), and formats deployment status labels.
- **`app/main.py`**: Implements the dark DevOps Streamlit dashboard UI, sidebar controls, GitHub sync workflow, KPI metric cards, Plotly visualizations, build and deployment tables, recent activities, and empty/error states.
- **`run.py`**: Convenience launcher script that starts the Streamlit server from the project root.
- **`tests/test_analytics.py`**: Pytest unit tests for empty database state, analytics edge cases, cancelled/skipped/timed-out/neutral exclusion, SQLite UPSERT deduplication, filtering, and deployment isolation.
- **`tests/test_github_service.py`**: Pytest unit tests with mocked `requests.Session` responses covering successful API parsing, 401/403/404 responses, network failures, missing fields, and invalid response formats.

---

## 6. Prerequisites

- **Windows 10 / 11** (instructions below are tailored for Windows)
- **Python 3.11+** installed and available in `PATH`
- **Git** installed (for pushing to GitHub)
- **GitHub Account** and a **GitHub Personal Access Token (PAT)**
- **Docker Desktop** (optional, required only if running in Docker)

---

## 7. Windows Installation Instructions

1. Extract `cicd-analytics-dashboard.zip` (or clone your repository) into a folder on your PC.
2. Open **Command Prompt (CMD)** or **PowerShell** and navigate into the project folder:

```powershell
cd path\to\cicd-analytics-dashboard
```

---

## 8. Virtual Environment Creation

Create a Python virtual environment named `.venv` inside `cicd-analytics-dashboard`:

```powershell
python -m venv .venv
```

---

## 9. CMD and PowerShell Activation Commands

### PowerShell
```powershell
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once, then re-run activation.)*

### Command Prompt (CMD)
```cmd
.venv\Scripts\activate.bat
```

---

## 10. Dependency Installation

With your virtual environment activated, install all required packages:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 11. GitHub Token Configuration

Never commit your real token to Git. Create a `.env` file from `.env.example`:

### PowerShell
```powershell
Copy-Item .env.example .env
```

### Command Prompt (CMD)
```cmd
copy .env.example .env
```

Open `.env` in a text editor and replace `your_github_personal_access_token` with your existing GitHub Personal Access Token:

```env
GITHUB_TOKEN=ghp_your_actual_token_here
GITHUB_OWNER=Bhavya412
GITHUB_REPO=cicd-analytics-dashboard
DATABASE_PATH=database/cicd_dashboard.db
```

Required GitHub token scopes:
- For **public repositories**: `public_repo` (or fine-grained token with **Actions: Read** and **Deployments: Read**).
- For **private repositories**: `repo` (or fine-grained token with **Actions: Read**, **Deployments: Read**, and **Metadata: Read**).

---

## 12. GitHub Repository Connection

To push this project to your GitHub repository (`https://github.com/Bhavya412/cicd-analytics-dashboard`):

```powershell
git init
git branch -M main
git add .
git commit -m "Initial commit: CI/CD Pipeline Analytics Dashboard"
git remote add origin https://github.com/Bhavya412/cicd-analytics-dashboard.git
git push -u origin main
```

Once pushed, GitHub Actions will automatically run the workflow in `.github/workflows/ci.yml` on the `main` branch, generating real workflow run data that your dashboard can fetch!

---

## 13. Application Startup

Run the dashboard using either command:

```powershell
streamlit run app/main.py
```

Or via the Python entry script:

```powershell
python run.py
```

Streamlit will open in your browser at `http://localhost:8501`.

---

## 14. Test Execution

Run the full Pytest suite (no GitHub token or internet connection required, as API calls are mocked):

```powershell
pytest -v
```

You can also verify Python syntax compilation:

```powershell
python -m compileall app tests run.py
```

---

## 15. Docker Instructions

Build the Docker image (no `.env` or secrets are baked into the image):

```powershell
docker build -t cicd-analytics-dashboard .
```

Run the container with `.env` passed at runtime and a Docker volume for persistent SQLite storage:

```powershell
docker run -d `
  --name cicd-dashboard `
  -p 8501:8501 `
  --env-file .env `
  -v cicd_sqlite_data:/app/database `
  cicd-analytics-dashboard
```

Open `http://localhost:8501` in your browser. To view logs or stop the container:

```powershell
docker logs -f cicd-dashboard
docker stop cicd-dashboard
```

---

## 16. Common Errors and Solutions

| Error | Cause | Solution |
| :--- | :--- | :--- |
| `Authentication failed (HTTP 401)` | Missing, expired, or mistyped `GITHUB_TOKEN` in `.env` | Check `.env` exists in the project root and contains a valid GitHub PAT without quotes or extra spaces. |
| `GitHub API rate limit exceeded (HTTP 403)` | Unauthenticated requests hit GitHub's 60 req/hr limit | Add a valid `GITHUB_TOKEN` to `.env` to raise the limit to 5,000 req/hr. |
| `Repository or endpoint not found (HTTP 404)` | Wrong `GITHUB_OWNER`/`GITHUB_REPO` or missing private repo permission | Confirm `GITHUB_OWNER=Bhavya412`, `GITHUB_REPO=cicd-analytics-dashboard`, and your token can access the repo. |
| `No workflow run data is currently stored in SQLite` | Database is newly initialized | Click **Sync GitHub Data** in the sidebar after pushing at least one GitHub Actions run. |
| `ModuleNotFoundError: No module named 'app'` | Running from outside the project root | `cd` into `cicd-analytics-dashboard` and run `streamlit run app/main.py` or `python run.py`. |

---

## 17. Project Demonstration Steps

1. Start the application (`streamlit run app/main.py`).
2. Point out the **Sidebar** showing repository details (`Bhavya412/cicd-analytics-dashboard`), token configuration status, and SQLite path.
3. Click **Sync GitHub Data** to pull live workflow runs and deployments from GitHub into SQLite.
4. Show the **Overview Metric Cards** (Total, Successful, Failed, Running/Queued, Success %, Failure %, Average Duration).
5. Use the **Branch**, **Status**, and **Workflow** filters to dynamically slice metrics, Plotly charts, and the build table.
6. Inspect the **Daily Build Trends** stacked bar chart and **Build Outcome Distribution** donut chart.
7. Scroll through the **Build Monitoring Table**, **Recent Workflow Activities**, and **Deployment Monitoring** section.
8. Restart the app and show that stored metrics remain immediately visible from SQLite without re-fetching.

---

## 18. How GitHub Actions Works in this Project

The workflow file `.github/workflows/ci.yml` defines an automated Continuous Integration pipeline:

1. **Triggers**: Runs automatically on every `push` to `main`, every `pull_request` targeting `main`, or manually via **workflow_dispatch** in GitHub's **Actions** tab.
2. **Environment**: Provisions an `ubuntu-latest` runner with Python 3.11 and pip caching.
3. **Dependency Installation**: Installs all dependencies from `requirements.txt`.
4. **Validation & Testing**: Compiles all Python modules and runs `pytest -v` to verify analytics, database persistence, and mocked GitHub API error handling.
5. **Status Reporting**: Reports pass or fail status back to GitHub, which then becomes visible inside this dashboard on your next GitHub sync!
