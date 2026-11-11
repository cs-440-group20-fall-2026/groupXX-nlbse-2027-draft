"""Tokens and phrases that suggest a piece of text is about an error or its fix.

Each entry is a regex fragment covering a word and its inflections, grouped by
what it signals. ERROR_PATTERN matches any of them as whole words, ignoring case.

Deliberately left out because they are everyday vocabulary in GH-AW prompts:
"issue" (a GitHub issue), "check", "patch", "resolve", "missing", and bare
"correct" (as in "the correct format").
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc

ERROR_TOKENS: dict[str, list[str]] = {
    # something went wrong at run time
    "failure": [
        r"errors?",
        r"fail(?:s|ed|ing|ures?)?",
        r"crash(?:es|ed|ing)?",
        r"exceptions?",
        r"time(?:d|s)?[\s-]?outs?",
        r"denied",
        r"forbidden",
        r"unauthori[sz]ed",
    ],
    # something is wrong with the thing itself
    "defect": [
        r"bug(?:s|gy)?",
        r"broken",
        r"break(?:s|ing)",
        r"wrong(?:ly)?",
        r"incorrect(?:ly)?",
        r"invalid",
        r"mistakes?",
        r"typos?",
        r"regress(?:ion|ions|ed)",
        r"flaky",
        r"problems?",
    ],
    # somebody dealt with it
    "repair": [
        r"fix(?:es|ed|ing)?",
        r"hotfix(?:es)?",
        r"bugfix(?:es)?",
        r"repair(?:s|ed|ing)?",
        r"correct(?:ed|ion|ions)",
        r"revert(?:s|ed|ing)?",
        r"workarounds?",
    ],
    # code-comment markers
    "marker": [
        r"TODO",
        r"FIXME",
        r"XXX",
        r"HACK",
    ],
}

ERROR_PHRASES: dict[str, list[str]] = {
    "failure": [
        r"(?:does|did|do)(?:\s+not|n['’]?t)\s+work",
        r"not\s+working",
        r"no\s+longer\s+work(?:s|ing)?",
        r"unable\s+to",
    ],
    "defect": [
        r"known\s+issues?",
    ],
    "repair": [
        r"work(?:s|ed|ing)?\s+around",
    ],
}


def _compile(groups: dict[str, list[str]]) -> re.Pattern[str]:
    fragments = [fragment for group in groups.values() for fragment in group]
    return re.compile(r"\b(?:" + "|".join(fragments) + r")\b", re.IGNORECASE)


# Phrases first, so "does not work" is one hit instead of nothing.
ERROR_PATTERN = _compile({"phrases": sum(ERROR_PHRASES.values(), []), "tokens": sum(ERROR_TOKENS.values(), [])})

# One pattern per category, for tagging a hit as failure / defect / repair / marker.
CATEGORY_PATTERNS = {
    category: _compile({category: ERROR_PHRASES.get(category, []) + fragments})
    for category, fragments in ERROR_TOKENS.items()
}


def error_hits(text: str | None) -> list[str]:
    """Every error token or phrase found in text, lower-cased, in order of appearance."""
    if not text:
        return []
    return [match.group(0).lower() for match in ERROR_PATTERN.finditer(text)]


# this file is <project root>/util/error_tokens.py; results/ stays at the project root
RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"


def _fragments() -> list[tuple[str, str]]:
    """(category, regex fragment) for every token and phrase, in definition order."""
    return [
        (category, fragment)
        for group in (ERROR_TOKENS, ERROR_PHRASES)
        for category, group_fragments in group.items()
        for fragment in group_fragments
    ]


def token_presence(texts: dict[str, pd.Series]) -> pd.DataFrame:
    """Share of rows in each text column that contain each token or phrase at least once.

    texts maps a column label to a Series of strings, e.g. {"body": snapshot["body"]}.
    The result has one row per (category, token) and one column per label.
    Missing text counts as no hit.
    """
    fragments = _fragments()
    presence = pd.DataFrame(
        {
            label: {
                (category, fragment): series.str.contains(
                    rf"\b(?:{fragment})\b", case=False, na=False
                ).mean()
                for category, fragment in fragments
            }
            for label, series in texts.items()
        }
    )
    presence.index.names = ["category", "token"]
    return presence


def saved_token_presence(
    texts: dict[str, pd.Series],
    path: str | Path | None = None,
    refresh: bool = False,
) -> pd.DataFrame:
    """token_presence(texts), computed once and then read back from a CSV.

    The table is saved to results/token_presence.csv (or path). Later calls
    return the saved table without scanning anything, as long as it has the
    same tokens and the same column labels as this call would produce.
    A changed token list or different labels triggers a recompute on its own;
    changed *data* does not, so pass refresh=True after re-downloading.
    """
    path = Path(path) if path is not None else RESULTS_DIR / "token_presence.csv"
    expected = pd.MultiIndex.from_tuples(_fragments(), names=["category", "token"])

    if path.is_file() and not refresh:
        saved = pd.read_csv(path, index_col=[0, 1])
        if saved.index.equals(expected) and list(saved.columns) == list(texts):
            return saved

    presence = token_presence(texts)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    presence.to_csv(tmp)
    tmp.replace(path)  # atomic: an interrupted run never leaves a half-written CSV
    return presence


def hit_context(
    texts: pd.Series,
    token: str,
    width: int = 60,
    sample: int | None = None,
    seed: int | None = None,
) -> pd.DataFrame:
    """Every line that contains token, trimmed to width characters either side of the hit.

    token is a regex fragment such as r"errors?" or an entry from ERROR_TOKENS.
    Matching is whole-word and case-insensitive, like token_presence.
    Returns one row per hit line: "row" is the index label in texts, "context"
    is the trimmed line. A line with several hits appears once, cut around the first.

    sample=n returns n hit lines drawn uniformly at random without replacement
    (all of them if there are fewer than n); seed makes the draw repeatable.

    All the scanning runs in Arrow's C++ kernels (RE2), not Python's re:
    filter the texts that hit, split them into lines, filter the lines that hit,
    then cut a window around the hit.
    """
    pattern = rf"\b(?:{token})\b"

    array = pa.array(texts, type=pa.large_string(), from_pandas=True)
    if isinstance(array, pa.ChunkedArray):
        array = array.combine_chunks()

    # 1. texts with at least one hit (missing text counts as no hit)
    text_hit = pc.fill_null(pc.match_substring_regex(array, pattern, ignore_case=True), False)
    positions = pc.indices_nonzero(text_hit)

    # 2. split those texts into lines, remembering which text each line came from
    lines = pc.split_pattern(array.filter(text_hit), "\n")
    parent = pc.list_parent_indices(lines)
    flat = pc.list_flatten(lines)

    # 3. keep the lines that hit
    line_hit = pc.match_substring_regex(flat, pattern, ignore_case=True)
    flat = flat.filter(line_hit)
    parent = parent.filter(line_hit)

    # optional: uniform random sample of the hit lines, before the window is cut
    if sample is not None and sample < len(flat):
        chosen = np.sort(np.random.default_rng(seed).choice(len(flat), size=sample, replace=False))
        chosen = pa.array(chosen)
        flat = flat.take(chosen)
        parent = parent.take(chosen)

    # 4. cut a window of width characters around the first hit on each line
    window = rf"(?i)(?P<context>.{{0,{width}}}{pattern}.{{0,{width}}})"
    context = pc.utf8_trim_whitespace(pc.struct_field(pc.extract_regex(flat, window), [0]))

    return pd.DataFrame(
        {
            "row": texts.index.take(pc.take(positions, parent).to_numpy()),
            "context": context.to_pandas(),
        }
    )
