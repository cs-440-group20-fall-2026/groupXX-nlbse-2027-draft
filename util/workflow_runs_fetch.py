"""Fetch the full run history of every GHAW-H workflow file from GitHub Actions.

The runs in data/repo_github_activity/runs/ were fetched per commit, so they only hold runs recorded on
the commits that edited a workflow file. A workflow keeps running after that, on later commits and on
its schedule. This script lists every run of each compiled workflow (<name>.lock.yml) from the file's first
GHAW-H version to the end of the dataset, so each run can be tied to the version that was live when it ran
(util/preprocess.py: attach_live_runs).

    python -m util.workflow_runs_fetch            # all repositories; skips the ones already on disk
    python -m util.workflow_runs_fetch --repos 5  # the first 5 not yet fetched (a quick check)

Output, one CSV per repository plus an index, like the other fetches:
    data/repo_github_activity/workflow_runs/<owner>__<name>.csv.gz  (gzipped: elastic/kibana alone has over 200,000 runs)
    data/repo_github_activity/workflow_runs/_repos.csv
Token: GITHUB_TOKEN, else `gh auth token`. About one request per 100 runs plus one per workflow file and per repository.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from http.client import IncompleteRead, RemoteDisconnected
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import pandas as pd

from util import ghaw_data, github_fetch
from util import preprocess as pp

OUT_DIR = github_fetch.ACTIVITY_DIR / "workflow_runs"
INDEX = OUT_DIR / github_fetch.INDEX_FILE
API = "https://api.github.com"
# the dataset's last commit is 2026-06-27; runs up to the end of that day still belong to its versions
END = datetime(2026, 6, 28, tzinfo=timezone.utc)
SEARCH_CAP = 1000  # the runs endpoint returns at most this many results for one filtered query
FIELDS = github_fetch.WORKFLOW_RUN_FIELDS
INDEX_FIELDS = ["repo_full_name", "status", "default_branch", "workflows", "workflows_not_found", "rows", "file", "checked_at", "note"]


def token() -> str:
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        sys.exit("no token: set GITHUB_TOKEN or log in with `gh auth login`")
    return out.stdout.strip()


class GitHub:
    def __init__(self, auth: str):
        self.headers = {
            "Authorization": f"Bearer {auth}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ghaw-h-research-fetch",
        }
        self.requests = 0
        self.lock = threading.Lock()

    def get(self, path: str) -> dict | None:
        """GET one API path as JSON; None on 404. Waits out rate limits, retries transient errors."""
        for attempt in range(6):
            try:
                with urlopen(Request(API + path, headers=self.headers), timeout=60) as response:
                    with self.lock:
                        self.requests += 1
                    return json.load(response)
            except HTTPError as error:
                with self.lock:
                    self.requests += 1
                if error.code == 404:
                    return None
                if error.code in (403, 429):
                    reset = error.headers.get("x-ratelimit-reset")
                    remaining = error.headers.get("x-ratelimit-remaining")
                    retry_after = error.headers.get("retry-after")
                    if retry_after:
                        wait = int(retry_after) + 1
                    elif remaining == "0" and reset:
                        wait = max(int(reset) - int(time.time()), 0) + 5
                    else:
                        wait = 60 * (attempt + 1)  # secondary rate limit
                    print(f"  rate limited, waiting {wait}s", flush=True)
                    time.sleep(wait)
                    continue
                if error.code >= 500:
                    time.sleep(5 * (attempt + 1))
                    continue
                raise
            except (URLError, TimeoutError, IncompleteRead, RemoteDisconnected, ConnectionError):
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"giving up on {path}")


def stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def list_runs(gh: GitHub, repo: str, workflow: str, a: datetime, b: datetime) -> list[dict] | None:
    """Every run of one workflow created in [a, b); windows over SEARCH_CAP are split in half. None if the workflow is unknown."""
    created = quote(f"{stamp(a)}..{stamp(b - timedelta(seconds=1))}")
    base = f"/repos/{repo}/actions/workflows/{quote(workflow)}/runs?per_page=100&created={created}"
    first = gh.get(base + "&page=1")
    if first is None:
        return None
    total = first.get("total_count", 0)
    if total >= SEARCH_CAP and b - a > timedelta(hours=2):
        mid = a + (b - a) / 2
        return (list_runs(gh, repo, workflow, a, mid) or []) + (list_runs(gh, repo, workflow, mid, b) or [])
    runs, page = list(first.get("workflow_runs", [])), 1
    while len(runs) < min(total, SEARCH_CAP):
        page += 1
        more = gh.get(base + f"&page={page}")
        batch = (more or {}).get("workflow_runs", [])
        if not batch:
            break
        runs.extend(batch)
    return runs


def row(repo: str, workflow_path: str, default_branch: str, run: dict, fetched_at: str) -> dict:
    return {
        "repo_full_name": repo,
        "workflow_path": workflow_path,
        "run_id": run.get("id"),
        "run_number": run.get("run_number"),
        "run_attempt": run.get("run_attempt"),
        "event": run.get("event"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "head_branch": run.get("head_branch"),
        "head_sha": run.get("head_sha"),
        "default_branch": default_branch,
        "created_at": run.get("created_at"),
        "run_started_at": run.get("run_started_at"),
        "updated_at": run.get("updated_at"),
        "url": run.get("html_url"),
        "fetched_at": fetched_at,
    }


def workflow_files() -> pd.DataFrame:
    """One row per GHAW-H workflow file: repository, compiled lock path, first commit."""
    versions = pp.versions_view(ghaw_data.load_tables(arrow=False))
    files = versions.groupby("source_markdown_file_history_id").agg(
        repo_full_name=("repo_full_name", "first"), path=("path", "last"), first_commit=("committed_at", "min")
    )
    files["lock_path"] = files["path"].map(pp.lock_path)
    return files.reset_index()


def read_index() -> dict[str, dict]:
    if not INDEX.is_file():
        return {}
    with open(INDEX, newline="", encoding="utf-8") as handle:
        return {entry["repo_full_name"]: entry for entry in csv.DictReader(handle)}


def write_index(index: dict[str, dict]) -> None:
    tmp = INDEX.with_name(INDEX.name + ".part")
    with open(tmp, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=INDEX_FIELDS)
        writer.writeheader()
        writer.writerows(index[repo] for repo in sorted(index))
    tmp.replace(INDEX)


def fetch_repo(gh: GitHub, repo: str, files: pd.DataFrame) -> dict:
    now = stamp(datetime.now(timezone.utc))
    out_file = OUT_DIR / f"{repo.replace('/', '__')}.csv.gz"
    entry = {"repo_full_name": repo, "file": out_file.name, "checked_at": now, "note": "", "rows": 0,
             "workflows": len(files), "workflows_not_found": 0, "default_branch": ""}
    meta = gh.get(f"/repos/{repo}")
    if meta is None:
        return {**entry, "status": "repo_not_found", "note": f"404 {API}/repos/{repo}"}
    entry["default_branch"] = meta.get("default_branch", "")

    rows, missing = [], []
    for _, file in files.iterrows():
        workflow = file["lock_path"].rsplit("/", 1)[-1]
        start = file["first_commit"].to_pydatetime().replace(hour=0, minute=0, second=0, microsecond=0)
        runs = list_runs(gh, repo, workflow, start, END)  # windows over SEARCH_CAP are split inside
        if runs is None:
            missing.append(workflow)
            continue
        rows.extend(row(repo, file["lock_path"], entry["default_branch"], run, now) for run in runs)

    table = pd.DataFrame(rows, columns=FIELDS).drop_duplicates("run_id")
    tmp = out_file.with_name(out_file.name + ".part")
    table.to_csv(tmp, index=False, compression="gzip")
    tmp.replace(out_file)
    note = f"workflow not found: {', '.join(missing)}" if missing else ""
    return {**entry, "status": "fetched", "rows": len(table), "workflows_not_found": len(missing), "note": note}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repos", type=int, default=0, help="fetch at most this many repositories (0 = all)")
    parser.add_argument("--workers", type=int, default=4, help="repositories fetched at the same time")
    parser.add_argument("--refetch", action="store_true", help="fetch repositories that are already on disk again")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gh = GitHub(token())
    files = workflow_files()
    index = read_index()
    todo = [repo for repo in sorted(files["repo_full_name"].unique()) if args.refetch or repo not in index]
    if args.repos:
        todo = todo[: args.repos]
    print(f"{len(todo)} repositories to fetch ({len(index)} already on disk)", flush=True)

    started, done, guard = time.time(), 0, threading.Lock()
    with ThreadPoolExecutor(max_workers=max(args.workers, 1)) as pool:
        jobs = {pool.submit(fetch_repo, gh, repo, files[files["repo_full_name"] == repo]): repo for repo in todo}
        for job in as_completed(jobs):
            repo = jobs[job]
            try:
                entry = job.result()
            except Exception as error:  # keep going; the repository is retried on the next run
                print(f"FAILED {repo}: {error}", flush=True)
                continue
            with guard:
                index[repo] = entry
                write_index(index)
                done += 1
            print(f"[{done}/{len(todo)}] {repo}: {entry['status']}, {entry['rows']} runs, "
                  f"{entry['workflows_not_found']}/{entry['workflows']} workflows not found "
                  f"({gh.requests} requests, {time.time() - started:.0f}s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
