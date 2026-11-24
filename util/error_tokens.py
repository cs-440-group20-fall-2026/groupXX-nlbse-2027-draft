"""Tokens and phrases that suggest a piece of text is about an error or its fix.

Each entry is a regex fragment covering a word and its inflections, grouped by
what it signals. ERROR_PATTERN matches any of them as whole words, ignoring case.

Deliberately left out because they are everyday vocabulary in GH-AW prompts:
"issue" (a GitHub issue), "check", "patch", "resolve", "missing", and bare
"correct" (as in "the correct format").

CODE_CONTEXT lists the shapes a token takes when it is config or code syntax
rather than somebody talking about an error (timeout-minutes, continue-on-error,
core.error(...), 'failure', catch (error)). Those spans, "noise" below, are
blanked out before any token is matched, everywhere in this module.

drop_common_lines() is a separate, optional filter for generated files: it
removes whole lines that repeat across many repositories.
"""
from __future__ import annotations

import hashlib
import os
import re
from concurrent.futures import ThreadPoolExecutor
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


# Any single token (phrases left out: a phrase is prose by construction).
_ANY_TOKEN = "(?:" + "|".join(f for group in ERROR_TOKENS.values() for f in group) + ")"

# Shapes a token takes when it is config or code syntax, not a statement about an error.
# Built from the token list, so a new token is covered without touching this.
# Only the span is blanked out: "timeout-minutes: 5  # raised after a timeout" still hits.
CODE_CONTEXT: dict[str, str] = {
    # joined to another word by - _ or . on the left: continue-on-error, core.error, a.detect-error.b
    "compound_left": rf"(?:[\w$]+[-_.])+{_ANY_TOKEN}\b(?:[-_.][\w$]+)*",
    # ... or on the right: timeout-minutes, failure-scan, error.message
    "compound_right": rf"\b{_ANY_TOKEN}(?:[-_.][\w$]+)+",
    # called: failure(), Error(   (no space allowed, so "error (see log)" still hits)
    "call": rf"\b{_ANY_TOKEN}\(",
    # alone inside quotes: 'failure', "timed out"
    "literal": rf"['\"]{_ANY_TOKEN}['\"]",
    # assigned: conclusion=failure
    "assigned": rf"={_ANY_TOKEN}\b",
    # catch (error), catch (err)
    "catch": r"catch[ \t]*\([ \t]*\w+[ \t]*\)",
}
_NOISE_BODY = "|".join(CODE_CONTEXT.values())

# (?i) is written into the pattern instead of passed as a flag, so the same string
# works in Python's re and in Arrow's RE2. No lookarounds, for the same reason.
NOISE_REGEX = f"(?i)(?:{_NOISE_BODY})"
NOISE_SPAN_REGEX = f"(?i)(?P<span>{_NOISE_BODY})"  # same, with the span captured (noise_spans)
NOISE_PATTERN = re.compile(NOISE_REGEX)


# Threads used by token_presence and hit_context when workers is not given.
# Threads (not processes) are enough: the scans run in Arrow's C++ kernels, which
# release the GIL, and every thread reads the same text buffers without copying them.
# Capped at 8 so a shared machine is not taken over; pass workers= to change it.
WORKERS = min(8, os.cpu_count() or 1)


def _arrow_text(texts: pd.Series) -> pa.Array:
    """texts as one contiguous Arrow string array (large_string: offsets past 2 GB are fine)."""
    array = pa.array(texts, type=pa.large_string(), from_pandas=True)
    if isinstance(array, pa.ChunkedArray):
        array = array.combine_chunks()
    return array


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
    """Every error token or phrase found in text, lower-cased, in order of appearance.

    Noise spans (CODE_CONTEXT) are blanked out first, so "continue-on-error: true" gives no hit.
    """
    if not text:
        return []
    return [match.group(0).lower() for match in ERROR_PATTERN.finditer(NOISE_PATTERN.sub(" ", text))]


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


def _signature() -> str:
    """Short hash of the token, phrase and noise definitions, used to name the saved table."""
    spec = repr((_fragments(), NOISE_REGEX))
    return hashlib.sha1(spec.encode()).hexdigest()[:8]


def token_presence(texts: dict[str, pd.Series], workers: int | None = None) -> pd.DataFrame:
    """Share of rows in each text column that contain each token or phrase at least once.

    texts maps a column label to a Series of strings, e.g. {"body": snapshot["body"]}.
    The result has one row per (category, token) and one column per label.
    Missing text counts as no hit. Noise spans (CODE_CONTEXT) are blanked out before matching.

    Every (column, token) scan is independent of the others, so they run on a pool
    of workers threads (default WORKERS). The scans are Arrow C++ kernels (RE2), like
    hit_context. workers=1 runs the same scans one after another; the table is the
    same for any workers.
    """
    fragments = _fragments()
    labels = list(texts)

    def clean(label: str) -> pa.Array:
        # one pass per column to blank the noise; the token scans below share the result
        return pc.replace_substring_regex(_arrow_text(texts[label]), NOISE_REGEX, " ")

    def hit_rows(task: tuple[pa.Array, str]) -> int:
        array, fragment = task
        hits = pc.match_substring_regex(array, rf"\b(?:{fragment})\b", ignore_case=True)
        return pc.sum(hits).as_py() or 0  # sum skips missing text, so it counts as no hit

    with ThreadPoolExecutor(max_workers=workers or WORKERS) as pool:
        arrays = dict(zip(labels, pool.map(clean, labels)))
        # map() returns results in task order: label by label, token by token
        tasks = [(arrays[label], fragment) for label in labels for _, fragment in fragments]
        counts = list(pool.map(hit_rows, tasks))

    # counts[i * T + j] is the number of hit rows for label i, token j (T tokens per label)
    presence = pd.DataFrame(
        {
            label: {
                key: counts[i * len(fragments) + j] / len(arrays[label]) if len(arrays[label]) else float("nan")
                for j, key in enumerate(fragments)
            }
            for i, label in enumerate(labels)
        }
    )
    presence.index.names = ["category", "token"]
    return presence


def saved_token_presence(
    texts: dict[str, pd.Series],
    path: str | Path | None = None,
    refresh: bool = False,
    workers: int | None = None,
) -> pd.DataFrame:
    """token_presence(texts), computed once and then read back from a CSV.

    The table is saved to results/token_presence_<signature>.csv (or path), where
    the signature is a hash of the token, phrase and CODE_CONTEXT definitions. Later calls
    return the saved table without scanning anything, as long as it has the
    same tokens and the same column labels as this call would produce.
    Changing a token, a phrase or CODE_CONTEXT changes the file name, so it triggers a
    recompute on its own and the table from the old definitions stays on disk.
    Changed *data* does not, so pass refresh=True after re-downloading. With an
    explicit path a CODE_CONTEXT change is not detected either: pass refresh=True.
    workers is passed on to token_presence and only matters when it recomputes.
    """
    path = Path(path) if path is not None else RESULTS_DIR / f"token_presence_{_signature()}.csv"
    expected = pd.MultiIndex.from_tuples(_fragments(), names=["category", "token"])

    if path.is_file() and not refresh:
        saved = pd.read_csv(path, index_col=[0, 1])
        if saved.index.equals(expected) and list(saved.columns) == list(texts):
            return saved

    presence = token_presence(texts, workers=workers)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    presence.to_csv(tmp)
    tmp.replace(path)  # atomic: an interrupted run never leaves a half-written CSV
    return presence


def drop_common_lines(texts: pd.Series, repos: pd.Series, max_repos: int = 4) -> pd.Series:
    """texts without the lines that occur, verbatim, in more than max_repos repositories.

    For generated files (lock files): a line the compiler writes shows up in most
    repositories, a line somebody wrote shows up in one or a few. repos gives the
    repository of each text, in the same order as texts.

    Lines are compared after trimming leading and trailing whitespace. Kept lines
    are joined back with newlines, in their original order. Missing text comes
    back as an empty string. The result has the same index as texts, so it can be
    passed to token_presence and hit_context in place of the raw column.

    The label in the texts dict is all saved_token_presence sees: after changing
    max_repos, change the label or pass refresh=True.
    """
    if len(texts) != len(repos):
        raise ValueError(f"texts has {len(texts)} rows, repos has {len(repos)}")
    array = _arrow_text(texts)

    # every line of every text, and the position of the text it came from
    lines = pc.split_pattern(array, "\n")
    parent = pc.list_parent_indices(lines).to_numpy(zero_copy_only=False)
    flat = pc.list_flatten(lines)

    # one integer code per distinct (trimmed) line, one per repository (0 = repository missing)
    encoded = pc.utf8_trim_whitespace(flat).dictionary_encode()
    line_code = encoded.indices.to_numpy(zero_copy_only=False).astype(np.int64)
    repo_code = pd.factorize(repos.to_numpy())[0].astype(np.int64) + 1
    repo_span = int(repo_code.max(initial=0)) + 1

    # distinct (line, repository) pairs, packed into one integer each,
    # then count the pairs per line = number of repositories the line occurs in
    pairs = np.unique(line_code * repo_span + repo_code[parent])
    repo_count = np.bincount(pairs // repo_span, minlength=len(encoded.dictionary))
    keep = repo_count[line_code] <= max_repos

    # glue the kept lines back together, text by text (parent is ascending, so order is kept)
    offsets = np.concatenate([[0], np.cumsum(np.bincount(parent[keep], minlength=len(array)))])
    kept = pa.ListArray.from_arrays(pa.array(offsets, type=pa.int32()), flat.filter(pa.array(keep)))
    joined = pc.binary_join(kept, pa.scalar("\n", type=pa.large_string()))
    return pd.Series(joined.to_pandas().to_numpy(), index=texts.index)


def noise_spans(texts: pd.Series) -> pd.Series:
    """How often each span is blanked out as noise, most common first (lower-cased).

    An audit of CODE_CONTEXT: real prose near the top of this list (say
    "error-prone") means a rule is too wide. Counts the first span on each line.
    """
    array = _arrow_text(texts)
    text_hit = pc.fill_null(pc.match_substring_regex(array, NOISE_REGEX), False)
    flat = pc.list_flatten(pc.split_pattern(array.filter(text_hit), "\n"))
    flat = flat.filter(pc.match_substring_regex(flat, NOISE_REGEX))
    spans = pc.struct_field(pc.extract_regex(flat, NOISE_SPAN_REGEX), [0])
    return pc.utf8_lower(spans).to_pandas().value_counts()


def _hit_lines(array: pa.Array, offset: int, pattern: str) -> tuple[pa.Array, pa.Array]:
    """Hit lines in one slice of the texts, and the position of the text each came from.

    array is rows offset .. offset + len(array) of the full column; the returned
    positions are in the full column, so slices can simply be concatenated.
    """
    # 1. texts with at least one hit, noise included: a cheap pre-filter (missing text counts as no hit)
    text_hit = pc.fill_null(pc.match_substring_regex(array, pattern, ignore_case=True), False)
    positions = pc.indices_nonzero(text_hit)

    # 2. split those texts into lines, remembering which text each line came from
    lines = pc.split_pattern(array.filter(text_hit), "\n")
    parent = pc.list_parent_indices(lines)
    flat = pc.list_flatten(lines)

    # 3. keep the lines that still hit once the noise spans are blanked out
    line_hit = pc.match_substring_regex(
        pc.replace_substring_regex(flat, NOISE_REGEX, " "), pattern, ignore_case=True
    )
    rows = pc.add(pc.take(positions, parent.filter(line_hit)), pa.scalar(offset, pa.uint64()))
    return flat.filter(line_hit), rows


def hit_context(
    texts: pd.Series,
    token: str,
    width: int = 60,
    sample: int | None = None,
    seed: int | None = None,
    workers: int | None = None,
) -> pd.DataFrame:
    """Every line that contains token, trimmed to width characters either side of the hit.

    token is a regex fragment such as r"errors?" or an entry from ERROR_TOKENS.
    Matching is whole-word and case-insensitive, like token_presence.
    Returns one row per hit line: "row" is the index label in texts, "context"
    is the trimmed line. A line with several hits appears once, cut around the first.

    A line whose only hits sit inside noise spans (CODE_CONTEXT) is dropped. Kept lines are shown
    as written, noise included, so the window can open on a noise span when the
    real hit comes later on the same line.

    sample=n returns n hit lines drawn uniformly at random without replacement
    (all of them if there are fewer than n); seed makes the draw repeatable.

    All the scanning runs in Arrow's C++ kernels (RE2), not Python's re:
    filter the texts that hit, split them into lines, filter the lines that hit,
    then cut a window around the hit.

    Steps 1 to 3 run on slices of the rows in a pool of workers threads (default
    WORKERS). Slices are put back in row order, so the result (and a seeded
    sample) is the same for any workers.
    """
    pattern = rf"\b(?:{token})\b"
    workers = workers or WORKERS
    array = _arrow_text(texts)

    # Cut the rows into more slices than threads: texts differ a lot in length, and
    # small slices let a thread that finishes early pick up another one.
    slices = max(1, min(len(array), 4 * workers))
    bounds = np.linspace(0, len(array), slices + 1, dtype=int)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        parts = list(
            pool.map(
                lambda span: _hit_lines(array.slice(span[0], span[1] - span[0]), int(span[0]), pattern),
                zip(bounds[:-1], bounds[1:]),
            )
        )
    flat = pa.concat_arrays([lines for lines, _ in parts])
    rows = pa.concat_arrays([positions for _, positions in parts])

    # optional: uniform random sample of the hit lines, before the window is cut
    if sample is not None and sample < len(flat):
        chosen = np.sort(np.random.default_rng(seed).choice(len(flat), size=sample, replace=False))
        chosen = pa.array(chosen)
        flat = flat.take(chosen)
        rows = rows.take(chosen)

    # 4. cut a window of width characters around the first hit on each line
    window = rf"(?i)(?P<context>.{{0,{width}}}{pattern}.{{0,{width}}})"
    context = pc.utf8_trim_whitespace(pc.struct_field(pc.extract_regex(flat, window), [0]))

    return pd.DataFrame(
        {
            "row": texts.index.take(rows.to_numpy()),
            "context": context.to_pandas(),
        }
    )
