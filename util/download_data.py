#!/usr/bin/env python3
"""Download the GHAW-H Parquet tables into this project's data/ directory.

Idempotent: a table that is already present and readable is left untouched and
costs no network request. Only missing or unreadable tables are fetched.
The script writes nowhere except <project root>/data.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen

try:
    import pyarrow.parquet as pq
except ImportError:
    sys.exit("pyarrow is required: pip install -r requirements.txt")

DATASET_ID = "pavtch/GHAW-H"
REVISION = "main"

PROJECT_ROOT = Path(__file__).resolve().parents[1]  # this file is <project root>/util/download_data.py
DATA_DIR = PROJECT_ROOT / "data"
# Files that sit at the GHAW-H project root (one level above this script), both in the local
# repo and in the copy sync-helena.sh pushes to helena (which has no schema/ or README).
PROJECT_MARKERS = ("notebooks/_ghaw_old/dataset_overview.ipynb", "requirements.txt")

# table name -> row count published in README.md (reported, not enforced)
TABLES = {
    "repository": 262,
    "source_markdown_file_history": 604,
    "source_markdown_file_snapshot": 2820,
    "source_markdown_file_version": 2820,
    "lock_file_snapshot": 2820,
}


def check_project_dir() -> None:
    """Refuse to run unless this script sits in util/ under the GHAW-H project root."""
    missing = [marker for marker in PROJECT_MARKERS if not (PROJECT_ROOT / marker).is_file()]
    if missing:
        sys.exit(
            f"refusing to run: {PROJECT_ROOT} is not the GHAW-H project root "
            f"(missing {', '.join(missing)})"
        )
    # data/ could be a symlink pointing somewhere else; resolve it and check.
    if not DATA_DIR.resolve().is_relative_to(PROJECT_ROOT):
        sys.exit(f"refusing to run: {DATA_DIR} resolves outside {PROJECT_ROOT}")


def table_url(table: str) -> str:
    return f"https://huggingface.co/datasets/{DATASET_ID}/resolve/{REVISION}/data/{table}.parquet"


def row_count(path: Path) -> int | None:
    """Rows according to the Parquet footer, or None if the file is not valid Parquet."""
    try:
        return pq.read_metadata(path).num_rows
    except Exception:
        return None


def ensure_table(table: str, force: bool) -> bool:
    """Make sure data/<table>.parquet exists and is readable. Returns True on success."""
    dest = DATA_DIR / f"{table}.parquet"
    expected = TABLES[table]

    if not force:
        rows = row_count(dest) if dest.is_file() else None
        if rows is not None:
            report("present", dest, rows, expected)
            return True
        if dest.exists():
            print(f"unreadable {dest.name}, fetching again")

    tmp = dest.with_name(dest.name + ".part")
    try:
        with urlopen(table_url(table), timeout=60) as response, open(tmp, "wb") as out:
            shutil.copyfileobj(response, out)
        rows = row_count(tmp)
        if rows is None:
            print(f"FAILED  {dest.name}: download is not valid Parquet")
            return False
        tmp.replace(dest)  # atomic: data/ never holds a half-written table
    except OSError as error:
        print(f"FAILED  {dest.name}: {error}")
        return False
    finally:
        tmp.unlink(missing_ok=True)

    report("fetched", dest, rows, expected)
    return True


def report(status: str, path: Path, rows: int, expected: int) -> None:
    note = "" if rows == expected else f"  (README says {expected})"
    print(f"{status:8}{path.name}: {rows} rows, {path.stat().st_size / 1e6:.2f} MB{note}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="re-download tables that are already present")
    args = parser.parse_args()

    check_project_dir()
    DATA_DIR.mkdir(exist_ok=True)
    results = [ensure_table(table, args.force) for table in TABLES]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
