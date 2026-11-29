#!/usr/bin/env python3
"""Fetch extra data from the GitHub API for the commits in GHAW-H, one CSV per repository.

Three independent fetches (G1 commits, G2 conversations, G3 runs; see research/notes.md section 2):

    fetch_commits()        commit message + the pull requests containing the commit  -> data/repo_github_activity/commits/
    fetch_conversations()  comments and reviews on those pull requests                -> data/repo_github_activity/conversations/
    fetch_runs()           check runs and workflow runs on each commit                -> data/repo_github_activity/runs/

Each writes data/repo_github_activity/<kind>/<owner>__<repo>.csv and a status table
data/repo_github_activity/<kind>/_repos.csv with one row per repository.

The CSV holds the columns we expect to use. Everything the API returned is also kept,
unmodified apart from e-mail addresses being dropped, in
data/repo_github_activity/<kind>/raw/<owner>__<repo>.jsonl.gz (one JSON object per request), so a
field we did not think of can be pulled out later without asking GitHub again.

Idempotent: a repository whose CSV is already on disk is skipped (and recorded as
"skipped") without a single request. A repository is written only when all of it
was fetched, so an interrupted or failed repository leaves no file and is simply
fetched again on the next run. force=True fetches again and replaces the file.

Needs a GitHub token in the GITHUB_TOKEN (or GH_TOKEN) environment variable, or
passed as token=. The token is only ever sent to api.github.com.

From a notebook:   from util.github_fetch import fetch_commits; fetch_commits(limit=5)
From a terminal:   python -m util.github_fetch commits --limit 5      (run from the project root)
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd

from util import ghaw_data

API = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "ghaw-augment-script"  # generic on purpose: no name or e-mail leaves this machine
MAX_TRIES = 6
# Pace: requests start at least this far apart, so a long run stays just under GitHub's
# primary limit of 5,000 requests per hour per account instead of running into it and stalling.
REQUESTS_PER_HOUR = 4800
MIN_INTERVAL = 3600 / REQUESTS_PER_HOUR  # 0.75 s

AUGMENT_DIR = ghaw_data.DATA_DIR / "repo_github_activity"  # under data/, so not committed (.gitignore)
KINDS = ("commits", "conversations", "runs")

# status values in _repos.csv
FETCHED = "fetched"  # fetched in this run, CSV written
SKIPPED = "skipped"  # CSV already on disk, nothing requested
PENDING = "pending"  # not fetched yet (over limit=, or not in repos=)
REPO_NOT_FOUND = "repo_not_found"  # deleted, private or blocked; no CSV, asked again next run
NEEDS_COMMITS = "needs_commits"  # conversations only: run fetch_commits for this repository first
FAILED = "failed"  # error part-way; no CSV, fetched again next run

REPO_FIELDS = ["repo_full_name", "status", "commits", "rows", "file", "checked_at", "note"]

COMMIT_FIELDS = [
    "repo_full_name",
    "commit_sha",
    "status",  # ok (one row per PR) / no_pr / commit_not_found
    "message",
    "author_login",
    "author_type",  # User / Bot
    "authored_at",
    "committed_at",
    "parent_count",  # 2 or more = merge commit
    "files_changed_count",
    "additions",
    "deletions",
    "files_changed",  # JSON list of paths (the API returns at most 300 per commit)
    "pr_number",
    "pr_title",
    "pr_body",
    "pr_state",
    "pr_author",
    "pr_author_type",
    "pr_labels",  # JSON list of label names
    "pr_head_branch",
    "pr_base_branch",
    "pr_created_at",
    "pr_merged_at",
    "pr_url",
    "fetched_at",
]

CONVERSATION_FIELDS = [
    "repo_full_name",
    "pr_number",
    "kind",  # issue_comment / review / review_comment / none (PR has no discussion)
    "comment_id",
    "author_login",
    "author_type",
    "created_at",
    "state",  # reviews only: APPROVED / CHANGES_REQUESTED / COMMENTED / ...
    "path",  # review comments only: the file the comment is on
    "body",
    "fetched_at",
]

RUN_FIELDS = [
    "repo_full_name",
    "commit_sha",
    "kind",  # check_run / workflow_run / none (nothing recorded for this commit)
    "run_id",
    "name",
    "workflow_path",  # workflow runs only, e.g. .github/workflows/x.lock.yml
    "event",  # workflow runs only: push, pull_request, schedule, ...
    "status",
    "conclusion",  # success / failure / cancelled / skipped / ...
    "started_at",
    "completed_at",  # workflow runs: last update time (the API has no completed_at for them)
    "run_attempt",
    "app",  # check runs only: the app that reported it
    "url",
    "fetched_at",
]


class NotFound(Exception):
    """The API says this repository, commit or pull request is not there (or not visible)."""


class NeedsCommits(Exception):
    """fetch_conversations was asked for a repository that fetch_commits has not written yet."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _next_link(link_header: str | None) -> str | None:
    """The rel="next" URL of a Link header, or None on the last page."""
    for part in (link_header or "").split(","):
        if 'rel="next"' in part:
            return part[part.index("<") + 1 : part.index(">")]
    return None


class GitHub:
    """Minimal GitHub REST client: token auth, pagination, paced requests, waits out rate limits."""

    def __init__(self, token: str | None = None) -> None:
        self.token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not self.token:
            raise RuntimeError("No GitHub token: set GITHUB_TOKEN or pass token=")
        self.calls = 0
        self._last_start = 0.0  # time.monotonic() of the previous request

    def _request(self, url: str) -> tuple[object, str | None]:
        """(parsed JSON, Link header) for url. Raises NotFound, or RuntimeError after MAX_TRIES."""
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": API_VERSION,
            "User-Agent": USER_AGENT,
        }
        for attempt in range(MAX_TRIES):
            # time spent waiting for the previous response counts towards the interval
            time.sleep(max(0.0, self._last_start + MIN_INTERVAL - time.monotonic()))
            self._last_start = time.monotonic()
            self.calls += 1
            try:
                with urlopen(Request(url, headers=headers), timeout=60) as response:
                    return json.load(response), response.headers.get("Link")
            except HTTPError as error:
                text = error.read().decode("utf-8", "replace").lower()
                retry_after = error.headers.get("Retry-After")
                out_of_quota = error.headers.get("X-RateLimit-Remaining") == "0"
                if error.code in (403, 429) and (retry_after or out_of_quota or "rate limit" in text):
                    if retry_after:
                        wait = int(retry_after)
                    elif out_of_quota:
                        wait = int(error.headers.get("X-RateLimit-Reset", "0")) - time.time()
                    else:
                        wait = 60  # secondary limit without a hint
                    wait = max(1, int(wait) + 5)
                    print(f"  rate limited, waiting {wait} s", flush=True)
                    time.sleep(wait)
                    continue
                if error.code == 401:
                    raise RuntimeError("GitHub rejected the token (401)") from None
                if error.code in (403, 404, 409, 410, 422, 451):
                    # gone, private, blocked, empty repository, or a sha the repository does not have
                    raise NotFound(f"{error.code} {url}") from None
                if error.code >= 500:
                    time.sleep(2**attempt)
                    continue
                raise
            except (URLError, TimeoutError):
                time.sleep(2**attempt)
        raise RuntimeError(f"gave up after {MAX_TRIES} tries: {url}")

    def get(self, path: str, **params: object) -> object:
        """One object, e.g. get("/repos/o/r/commits/<sha>")."""
        url = f"{API}{path}" + (f"?{urlencode(params)}" if params else "")
        return self._request(url)[0]

    def pages(self, path: str, key: str | None = None, **params: object) -> Iterator[dict]:
        """Every item of a paginated list. key names the list when the response wraps it in an object."""
        url: str | None = f"{API}{path}?{urlencode({'per_page': 100, **params})}"
        while url:
            data, link = self._request(url)
            yield from (data[key] if key else data)
            url = _next_link(link)


# --------------------------------------------------------------------------------------
# what to fetch, where it goes
# --------------------------------------------------------------------------------------


def commit_plan() -> pd.DataFrame:
    """One row per (repo_full_name, commit_sha) in GHAW-H: every commit behind a workflow version.

    A commit that changed several workflow files backs several rows of the version
    table; it appears once here, so it is fetched once.
    """
    version = ghaw_data.read_parquet_table("source_markdown_file_version")
    snapshot = ghaw_data.read_parquet_table("source_markdown_file_snapshot")
    repository = ghaw_data.read_parquet_table("repository")
    plan = (
        version[["source_markdown_file_snapshot_id", "commit_sha"]]
        .merge(snapshot[["source_markdown_file_snapshot_id", "repository_id"]], on="source_markdown_file_snapshot_id")
        .merge(repository[["repository_id", "repo_full_name"]], on="repository_id")
    )
    return (
        plan[["repo_full_name", "commit_sha"]]
        .drop_duplicates()
        .sort_values(["repo_full_name", "commit_sha"])
        .reset_index(drop=True)
    )


def repo_csv(kind: str, repo: str) -> Path:
    """data/repo_github_activity/<kind>/<owner>__<repo>.csv"""
    return AUGMENT_DIR / kind / (repo.replace("/", "__") + ".csv")


def raw_file(kind: str, repo: str) -> Path:
    """data/repo_github_activity/<kind>/raw/<owner>__<repo>.jsonl.gz"""
    return AUGMENT_DIR / kind / "raw" / (repo.replace("/", "__") + ".jsonl.gz")


def _scrub(value: object) -> object:
    """value without any "email" field, at any depth (commit objects carry author e-mail addresses)."""
    if isinstance(value, dict):
        return {key: _scrub(item) for key, item in value.items() if key != "email"}
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value


def _write_raw(path: Path, records: list[dict]) -> None:
    """One JSON object per line, gzip-compressed; all records or nothing, like _write_csv."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with gzip.open(tmp, "wt", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(_scrub(record), ensure_ascii=False) + "\n")
    tmp.replace(path)


def load_raw(kind: str, repo: str) -> list[dict]:
    """The raw API responses saved for one repository: dicts with "endpoint", a key and "data"."""
    with gzip.open(raw_file(kind, repo), "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def _write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    """All rows or nothing: written next to path, then moved over it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, restval="", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def _row_count(path: Path) -> int:
    with path.open(newline="", encoding="utf-8") as handle:
        return max(0, sum(1 for _ in csv.reader(handle)) - 1)


def load(kind: str) -> pd.DataFrame:
    """Every per-repository CSV of one kind, stacked into one table (empty if none yet)."""
    files = sorted(p for p in (AUGMENT_DIR / kind).glob("*.csv") if not p.name.startswith("_"))
    frames = [pd.read_csv(p) for p in files]
    frames = [frame for frame in frames if len(frame)]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def repo_status(kind: str) -> pd.DataFrame:
    """The status table written by the last run of this kind (empty if never run)."""
    path = AUGMENT_DIR / kind / "_repos.csv"
    return pd.read_csv(path) if path.is_file() else pd.DataFrame(columns=REPO_FIELDS)


# --------------------------------------------------------------------------------------
# one repository at a time
# --------------------------------------------------------------------------------------


def _user(user: dict | None) -> tuple[str, str]:
    """(login, type) of an API user object; ("", "") when GitHub could not link an account."""
    return ((user or {}).get("login") or "", (user or {}).get("type") or "")


def _commit_rows(gh: GitHub, repo: str, shas: list[str], raw: list[dict]) -> list[dict]:
    """G1: one row per (commit, pull request); a commit without a pull request gets one row."""
    raw.append({"endpoint": "repo", "data": gh.get(f"/repos/{repo}")})  # NotFound here = the repository is gone
    rows = []
    for sha in shas:
        base = {"repo_full_name": repo, "commit_sha": sha, "fetched_at": _now()}
        try:
            data = gh.get(f"/repos/{repo}/commits/{sha}")
        except NotFound:
            raw.append({"endpoint": "commit", "commit_sha": sha, "data": None})
            rows.append({**base, "status": "commit_not_found"})
            continue
        raw.append({"endpoint": "commit", "commit_sha": sha, "data": data})
        git = data.get("commit") or {}
        files = data.get("files") or []
        stats = data.get("stats") or {}
        login, kind = _user(data.get("author"))
        commit = {
            **base,
            "message": git.get("message", ""),
            "author_login": login,
            "author_type": kind,
            "authored_at": (git.get("author") or {}).get("date", ""),
            "committed_at": (git.get("committer") or {}).get("date", ""),
            "parent_count": len(data.get("parents") or []),
            "files_changed_count": len(files),
            "additions": stats.get("additions", ""),
            "deletions": stats.get("deletions", ""),
            "files_changed": json.dumps([f.get("filename") for f in files]),
        }
        try:
            pulls = list(gh.pages(f"/repos/{repo}/commits/{sha}/pulls"))
        except NotFound:
            pulls = []
        raw.append({"endpoint": "commit_pulls", "commit_sha": sha, "data": pulls})
        if not pulls:
            rows.append({**commit, "status": "no_pr"})
        for pull in pulls:
            pr_login, pr_kind = _user(pull.get("user"))
            rows.append(
                {
                    **commit,
                    "status": "ok",
                    "pr_number": pull.get("number"),
                    "pr_title": pull.get("title") or "",
                    "pr_body": pull.get("body") or "",
                    "pr_state": pull.get("state") or "",
                    "pr_author": pr_login,
                    "pr_author_type": pr_kind,
                    "pr_labels": json.dumps([label.get("name") for label in pull.get("labels") or []]),
                    "pr_head_branch": (pull.get("head") or {}).get("ref") or "",
                    "pr_base_branch": (pull.get("base") or {}).get("ref") or "",
                    "pr_created_at": pull.get("created_at") or "",
                    "pr_merged_at": pull.get("merged_at") or "",
                    "pr_url": pull.get("html_url") or "",
                }
            )
    return rows


def _conversation_rows(gh: GitHub, repo: str, shas: list[str], raw: list[dict]) -> list[dict]:
    """G2: one row per comment or review on the pull requests fetch_commits found for this repository."""
    commits_path = repo_csv("commits", repo)
    if not commits_path.is_file():
        raise NeedsCommits("run fetch_commits for this repository first")
    numbers = pd.read_csv(commits_path, usecols=["pr_number"])["pr_number"].dropna().astype(int)
    numbers = sorted(set(numbers))
    if not numbers:
        return []  # no pull requests: header-only CSV, so the repository still counts as done
    gh.get(f"/repos/{repo}")
    rows = []
    for number in numbers:
        base = {"repo_full_name": repo, "pr_number": number, "fetched_at": _now()}
        found = 0
        for kind, path in (
            ("issue_comment", f"/repos/{repo}/issues/{number}/comments"),
            ("review", f"/repos/{repo}/pulls/{number}/reviews"),
            ("review_comment", f"/repos/{repo}/pulls/{number}/comments"),
        ):
            try:
                items = list(gh.pages(path))
            except NotFound:
                items = []
            raw.append({"endpoint": kind, "pr_number": number, "data": items})
            for item in items:
                login, user_kind = _user(item.get("user"))
                rows.append(
                    {
                        **base,
                        "kind": kind,
                        "comment_id": item.get("id"),
                        "author_login": login,
                        "author_type": user_kind,
                        "created_at": item.get("created_at") or item.get("submitted_at") or "",
                        "state": item.get("state") or "",
                        "path": item.get("path") or "",
                        "body": item.get("body") or "",
                    }
                )
            found += len(items)
        if not found:
            rows.append({**base, "kind": "none"})
    return rows


def _run_rows(gh: GitHub, repo: str, shas: list[str], raw: list[dict]) -> list[dict]:
    """G3: one row per check run or workflow run on each commit; a commit with neither gets one row."""
    gh.get(f"/repos/{repo}")
    rows = []
    for sha in shas:
        base = {"repo_full_name": repo, "commit_sha": sha, "fetched_at": _now()}
        try:
            checks = list(gh.pages(f"/repos/{repo}/commits/{sha}/check-runs", key="check_runs"))
        except NotFound:
            checks = []
        try:
            runs = list(gh.pages(f"/repos/{repo}/actions/runs", key="workflow_runs", head_sha=sha))
        except NotFound:
            runs = []
        raw.append({"endpoint": "check_runs", "commit_sha": sha, "data": checks})
        raw.append({"endpoint": "workflow_runs", "commit_sha": sha, "data": runs})
        for check in checks:
            rows.append(
                {
                    **base,
                    "kind": "check_run",
                    "run_id": check.get("id"),
                    "name": check.get("name") or "",
                    "status": check.get("status") or "",
                    "conclusion": check.get("conclusion") or "",
                    "started_at": check.get("started_at") or "",
                    "completed_at": check.get("completed_at") or "",
                    "app": (check.get("app") or {}).get("slug") or "",
                    "url": check.get("html_url") or "",
                }
            )
        for run in runs:
            rows.append(
                {
                    **base,
                    "kind": "workflow_run",
                    "run_id": run.get("id"),
                    "name": run.get("name") or "",
                    "workflow_path": run.get("path") or "",
                    "event": run.get("event") or "",
                    "status": run.get("status") or "",
                    "conclusion": run.get("conclusion") or "",
                    "started_at": run.get("run_started_at") or run.get("created_at") or "",
                    "completed_at": run.get("updated_at") or "",
                    "run_attempt": run.get("run_attempt") or "",
                    "url": run.get("html_url") or "",
                }
            )
        if not checks and not runs:
            rows.append({**base, "kind": "none"})
    return rows


# --------------------------------------------------------------------------------------
# the loop shared by the three fetches
# --------------------------------------------------------------------------------------


def _fetch(
    kind: str,
    fields: list[str],
    fetch_repo: Callable[[GitHub, str, list[str], list[dict]], list[dict]],
    repos: list[str] | None,
    limit: int | None,
    force: bool,
    token: str | None,
) -> pd.DataFrame:
    plan = commit_plan()
    shas_of = plan.groupby("repo_full_name")["commit_sha"].apply(list).to_dict()
    unknown = sorted(set(repos or []) - set(shas_of))
    if unknown:
        raise ValueError(f"not in GHAW-H: {unknown}")
    wanted = set(repos) if repos else set(shas_of)

    gh: GitHub | None = None  # made on first use: a run that only skips needs no token
    records: dict[str, dict] = {}
    fetched = 0

    def record(repo: str, status: str, rows: int | str = "", note: str = "") -> None:
        path = repo_csv(kind, repo)
        records[repo] = {
            "repo_full_name": repo,
            "status": status,
            "commits": len(shas_of[repo]),
            "rows": rows,
            "file": path.name if path.is_file() else "",
            "checked_at": _now(),
            "note": note,
        }

    try:
        for position, repo in enumerate(sorted(shas_of), start=1):
            path = repo_csv(kind, repo)
            selected = repo in wanted
            if path.is_file() and not (force and selected):
                record(repo, SKIPPED, _row_count(path))
                continue
            if not selected or (limit is not None and fetched >= limit):
                record(repo, PENDING)
                continue

            gh = gh or GitHub(token)
            print(f"[{position}/{len(shas_of)}] {repo}: {len(shas_of[repo])} commits", flush=True)
            raw: list[dict] = []  # every API response for this repository, as received
            try:
                rows = fetch_repo(gh, repo, shas_of[repo], raw)
            except NotFound as error:
                record(repo, REPO_NOT_FOUND, note=str(error))
            except NeedsCommits as error:
                record(repo, NEEDS_COMMITS, note=str(error))
            except Exception as error:  # noqa: BLE001  one bad repository must not stop the others
                record(repo, FAILED, note=f"{type(error).__name__}: {error}")
            else:
                _write_raw(raw_file(kind, repo), raw)  # raw first: the CSV is what marks the repository done
                _write_csv(path, fields, rows)
                record(repo, FETCHED, len(rows))
            fetched += 1
    finally:
        # also on Ctrl-C: every repository gets a row, the ones not reached as skipped / pending
        for repo in shas_of:
            if repo not in records:
                path = repo_csv(kind, repo)
                record(repo, SKIPPED if path.is_file() else PENDING, _row_count(path) if path.is_file() else "")
        _write_csv(AUGMENT_DIR / kind / "_repos.csv", REPO_FIELDS, [records[repo] for repo in sorted(records)])

    status = pd.DataFrame([records[repo] for repo in sorted(records)], columns=REPO_FIELDS)
    print(status["status"].value_counts().to_string(), f"\nAPI calls: {gh.calls if gh else 0}")
    return status


def fetch_commits(
    repos: list[str] | None = None, limit: int | None = None, force: bool = False, token: str | None = None
) -> pd.DataFrame:
    """G1. Commit message, files changed and the pull requests containing each commit.

    repos: only these repositories ("owner/name"); default all 262.
    limit: fetch at most this many repositories in this run (a pilot); run again for the next ones.
    force: fetch again even when the CSV is already on disk.
    Returns the status table (one row per repository), also saved as data/repo_github_activity/commits/_repos.csv.
    """
    return _fetch("commits", COMMIT_FIELDS, _commit_rows, repos, limit, force, token)


def fetch_conversations(
    repos: list[str] | None = None, limit: int | None = None, force: bool = False, token: str | None = None
) -> pd.DataFrame:
    """G2. Comments, reviews and review comments on the pull requests fetch_commits found.

    A repository without a commits CSV is recorded as "needs_commits" and left for a later run.
    Same arguments and return value as fetch_commits; files go to data/repo_github_activity/conversations/.
    """
    return _fetch("conversations", CONVERSATION_FIELDS, _conversation_rows, repos, limit, force, token)


def fetch_runs(
    repos: list[str] | None = None, limit: int | None = None, force: bool = False, token: str | None = None
) -> pd.DataFrame:
    """G3. Check runs and workflow runs (with their conclusions) on each commit.

    Same arguments and return value as fetch_commits; files go to data/repo_github_activity/runs/.
    """
    return _fetch("runs", RUN_FIELDS, _run_rows, repos, limit, force, token)


FETCHERS = {"commits": fetch_commits, "conversations": fetch_conversations, "runs": fetch_runs}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=KINDS, help="which fetch to run")
    parser.add_argument("--repo", action="append", metavar="OWNER/NAME", help="only this repository (repeatable)")
    parser.add_argument("--limit", type=int, help="fetch at most this many repositories in this run")
    parser.add_argument("--force", action="store_true", help="fetch again even when the CSV is on disk")
    args = parser.parse_args()

    status = FETCHERS[args.kind](repos=args.repo, limit=args.limit, force=args.force)
    return 1 if (status["status"] == FAILED).any() else 0


if __name__ == "__main__":
    sys.exit(main())

#   GITHUB_TOKEN="$(tr -d '[:space:]' < ~/CSU/lgcsu-token.txt)" .venv/bin/python -m util.github_fetch commits
#   GITHUB_TOKEN="$(tr -d '[:space:]' < ~/CSU/lgcsu-token.txt)" .venv/bin/python -m util.github_fetch conversations
#   GITHUB_TOKEN="$(tr -d '[:space:]' < ~/CSU/lgcsu-token.txt)" .venv/bin/python -m util.github_fetch runs