"""Load the GitHub activity fetched for the GHAW-H commits (read-only).

The fetched data is in git under data/repo_github_activity/<kind>/, one CSV per repository
(owner__name.csv) plus a _repos.csv index of what was fetched. Three kinds:

    commits        one row per GHAW-H commit: message, files changed, and its first pull request
    conversations  one row per PR comment / review / review comment (kind "none": PR fetched, no discussion)
    runs           one row per check run or workflow run recorded on a commit (kind "none": fetched, no runs)
    workflow_runs  every run of each GHAW-H workflow file over the dataset window, not only runs on its
                   own edit commits (fetched by util/workflow_runs_fetch.py)

    commits = github_fetch.load("commits")

This module only reads the CSVs. The fetcher that produced the first three kinds (GitHub REST API, about 75 minutes
per kind) was not committed. The CSVs are complete for the GHAW-H commits, so the analysis does not
need it; see research/notes.md section 2.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from util import ghaw_data

ACTIVITY_DIR = ghaw_data.DATA_DIR / "repo_github_activity"
KINDS = ("commits", "conversations", "runs", "workflow_runs")
INDEX_FILE = "_repos.csv"

COMMIT_FIELDS = [
    "repo_full_name", "commit_sha", "status", "message", "author_login", "author_type", "authored_at",
    "committed_at", "parent_count", "files_changed_count", "additions", "deletions", "files_changed",
    "pr_number", "pr_title", "pr_body", "pr_state", "pr_author", "pr_author_type", "pr_labels",
    "pr_head_branch", "pr_base_branch", "pr_created_at", "pr_merged_at", "pr_url", "fetched_at",
]
CONVERSATION_FIELDS = [
    "repo_full_name", "pr_number", "kind", "comment_id", "author_login", "author_type", "created_at",
    "state", "path", "body", "fetched_at",
]
RUN_FIELDS = [
    "repo_full_name", "commit_sha", "kind", "run_id", "name", "workflow_path", "event", "status",
    "conclusion", "started_at", "completed_at", "run_attempt", "app", "url", "fetched_at",
]
WORKFLOW_RUN_FIELDS = [
    "repo_full_name", "workflow_path", "run_id", "run_number", "run_attempt", "event", "status", "conclusion",
    "head_branch", "head_sha", "default_branch", "created_at", "run_started_at", "updated_at", "url", "fetched_at",
]
FIELDS = {
    "commits": COMMIT_FIELDS, "conversations": CONVERSATION_FIELDS, "runs": RUN_FIELDS, "workflow_runs": WORKFLOW_RUN_FIELDS,
}

# read as text, then these become numbers (missing -> NaN, so pr_number is float64 like the joins expect)
NUMERIC = {
    "commits": ["parent_count", "files_changed_count", "additions", "deletions", "pr_number"],
    "conversations": ["pr_number", "comment_id"],
    "runs": ["run_id", "run_attempt"],
    "workflow_runs": ["run_id", "run_number", "run_attempt"],
}


def kind_dir(kind: str) -> Path:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}: expected one of {KINDS}")
    return ACTIVITY_DIR / kind


def load(kind: str) -> pd.DataFrame:
    """Every repository's CSV of one kind in one table, columns in FIELDS[kind] order.

    Text columns stay strings (missing -> NaN); NUMERIC columns are numbers. Returns an empty table
    with the right columns when nothing has been fetched, so callers can join before data exists.
    """
    folder = kind_dir(kind)
    files = sorted(path for path in [*folder.glob("*.csv"), *folder.glob("*.csv.gz")] if path.name != INDEX_FILE) if folder.is_dir() else []
    fields = FIELDS[kind]
    if not files:
        return pd.DataFrame(columns=fields)
    table = pd.concat(
        (pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""]) for path in files),
        ignore_index=True,
    )
    for column in NUMERIC[kind]:
        table[column] = pd.to_numeric(table[column], errors="coerce")
    return table[fields]


def fetch_index(kind: str) -> pd.DataFrame:
    """The _repos.csv index of one kind: per repository, its fetch status, commits and rows."""
    path = kind_dir(kind) / INDEX_FILE
    return pd.read_csv(path) if path.is_file() else pd.DataFrame()
