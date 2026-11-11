"""Shared GHAW-H table loading for our own notebooks.

This is the loader that the upstream notebooks (load_GAWD, dataset_overview, ...,
kept in notebooks/_ghaw_old) each repeat in their first cell, lifted into one
module. Same function names and same behaviour: read from the local data/ mirror
when it exists, otherwise fall back to the public Parquet files on Hugging Face.

One deliberate difference: the upstream cells look for data/ relative to the
kernel's working directory ("." and ".."). Here the mirror is anchored to the
project root (the folder above util/, worked out from this file's location),
so it is found no matter where the kernel was started.

load_tables() additionally converts string columns to Arrow-backed strings,
which the upstream notebooks do not do. read_parquet_table() is unchanged.

Fill the mirror with util/download_data.py.
"""
from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

DATASET_ID = "pavtch/GHAW-H"
DATASET_REVISION = "main"

PROJECT_ROOT = Path(__file__).resolve().parents[1]  # this file is <project root>/util/ghaw_data.py
DATA_DIR = PROJECT_ROOT / "data"

TABLE_NAMES = (
    "repository",
    "source_markdown_file_history",
    "source_markdown_file_snapshot",
    "source_markdown_file_version",
    "lock_file_snapshot",
)


def local_release_mirror() -> Path | None:
    """The project root if data/ holds Parquet files, else None.

    Checked on every call (not once at import), so running util/download_data.py
    after importing this module is picked up without restarting the kernel.
    """
    if DATA_DIR.is_dir() and any(DATA_DIR.glob("*.parquet")):
        return PROJECT_ROOT
    return None


def use_local_mirror() -> bool:
    return "google.colab" not in sys.modules and local_release_mirror() is not None


def remote_parquet_url(table_name: str) -> str:
    return (
        f"https://huggingface.co/datasets/{DATASET_ID}/resolve/"
        f"{DATASET_REVISION}/data/{table_name}.parquet"
    )


def local_parquet_path(table_name: str) -> Path:
    mirror = local_release_mirror()
    if mirror is None:
        raise FileNotFoundError(f"No Parquet files in {DATA_DIR}. Run util/download_data.py first.")
    return mirror / "data" / f"{table_name}.parquet"


def parquet_path(table_name: str) -> str:
    """Where read_parquet_table() will read this table from: a file path or a URL."""
    if use_local_mirror():
        return str(local_parquet_path(table_name))
    return remote_parquet_url(table_name)


def read_parquet_table(table_name: str) -> pd.DataFrame:
    if use_local_mirror():
        return pd.read_parquet(local_parquet_path(table_name))

    try:
        with urlopen(remote_parquet_url(table_name)) as response:
            return pd.read_parquet(BytesIO(response.read()))
    except Exception:
        if local_release_mirror() is not None:
            return pd.read_parquet(local_parquet_path(table_name))
        raise


def arrow_strings(df: pd.DataFrame) -> pd.DataFrame:
    """Copy of df with plain Python string columns stored as Arrow strings.

    Arrow-backed columns run .str methods (contains, count, len, ...) in C++
    instead of looping over Python objects, and use less memory.
    Missing values become <NA>.
    """
    text_columns = [column for column in df.columns if df[column].dtype == object]
    return df.astype({column: "string[pyarrow]" for column in text_columns})


def load_tables(arrow: bool = True) -> dict[str, pd.DataFrame]:
    """All five tables, keyed by table name.

    With arrow=True (the default) string columns come back Arrow-backed;
    pass arrow=False for the same dtypes the upstream notebooks get.
    """
    tables = {table_name: read_parquet_table(table_name) for table_name in TABLE_NAMES}
    if arrow:
        tables = {table_name: arrow_strings(df) for table_name, df in tables.items()}
    return tables
