"""Model inputs per version: agent spec features and prompt embeddings.

This is the input side. The label side (signals, repair score, error rate) is
util/preprocess.py; nothing here reads commit messages, pull requests or runs.

    spec = spec_features(versions)                  # one row per version, from the frontmatter
    chunks = version_chunks(versions)               # prompt and edit text, cut into chunks
    vectors = embed_chunks(all_chunk_texts(chunks)) # chunk hash -> vector, cached on disk
    embeddings = version_embeddings(chunks, vectors)

Every step can be repeated: tables are loaded from data/processed/ when they exist
(build_or_load), and a chunk is only sent to the encoder when its hash is not in the
cache yet (embed_chunks). Pass force=True to redo a step.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import yaml

from util import preprocess as pp

# The encoder is used frozen, as a feature extractor. The cache is kept per encoder name,
# so changing this never mixes vectors from two models.
ENCODER_NAME = "sentence-transformers/all-MiniLM-L6-v2"
# Short encoders cut their input after a few hundred tokens; chunks are kept under this many
# characters so that little is lost (about 4 characters per token for English prose).
MAX_CHUNK_CHARS = 800
EMBED_DIR = pp.PROCESSED_DIR / "embeddings"

HEADING = re.compile(r"(?m)^(?=#{1,6}\s)")  # split point in front of every Markdown heading
PARAGRAPH = re.compile(r"\n\s*\n")

TRIGGERS = [
    "workflow_dispatch", "schedule", "slash_command", "issues",
    "pull_request", "pull_request_target", "issue_comment", "push",
]
TOOLS = {"github": "github", "bash": "bash", "web-fetch": "web_fetch", "edit": "edit"}
MEMORY_TOOLS = {"repo-memory", "cache-memory"}
SAFE_OUTPUTS = {
    "create-pull-request": "create_pull_request",
    "push-to-pull-request-branch": "push_to_branch",
    "create-issue": "create_issue",
    "add-comment": "add_comment",
}

# Held out of the model on purpose: only used to split results by engine / model.
STRATA_COLUMNS = ["strata_engine", "strata_model"]


def _size(value: object) -> int:
    """How many entries a frontmatter value holds: a mapping or list by length, a plain value as 1, nothing as 0."""
    if value is None:
        return 0
    return len(value) if isinstance(value, (dict, list)) else 1


def parse_frontmatter(text: object) -> dict:
    """The frontmatter as a mapping; {} when it is missing or is not valid YAML.

    YAML reads the bare key `on` as the boolean True, so the triggers are moved back under "on".
    """
    if not isinstance(text, str):
        return {}
    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError:
        return {}
    if not isinstance(parsed, dict):
        return {}
    if True in parsed:
        parsed["on"] = parsed.pop(True)
    return parsed


def spec_row(spec: dict) -> dict[str, object]:
    """Numbers and flags describing one agent spec (one parsed frontmatter)."""
    def mapping(key: str) -> dict:
        value = spec.get(key)
        return value if isinstance(value, dict) else {}

    on = spec.get("on")
    triggers = set(on) if isinstance(on, dict) else {on} if isinstance(on, str) else set()
    tools, outputs, permissions = mapping("tools"), mapping("safe-outputs"), mapping("permissions")
    timeout = spec.get("timeout-minutes", spec.get("timeout_minutes"))
    allowed = mapping("network").get("allowed")
    engine = spec.get("engine")

    return {
        "spec_parsed": bool(spec),
        "has_timeout": isinstance(timeout, (int, float)),
        "timeout_minutes": float(timeout) if isinstance(timeout, (int, float)) else 0.0,
        "n_triggers": len(triggers),
        **{f"trig_{name}": name in triggers for name in TRIGGERS},
        "n_tools": len(tools),
        **{f"tool_{column}": key in tools for key, column in TOOLS.items()},
        "tool_memory": bool(MEMORY_TOOLS & set(tools)),
        "n_mcp_servers": _size(spec.get("mcp-servers")),
        "n_safe_outputs": len(outputs),
        **{f"out_{column}": key in outputs for key, column in SAFE_OUTPUTS.items()},
        "n_permissions": _size(spec.get("permissions")),
        "n_write_permissions": sum(value == "write" for value in permissions.values()),
        "permissions_shorthand": isinstance(spec.get("permissions"), str),  # read-all, write-all, ...
        "n_network_allowed": _size(allowed),
        "n_imports": _size(spec.get("imports")),
        "n_steps": _size(spec.get("steps")),
        "n_jobs": _size(spec.get("jobs")),
        "uses_template": "source" in spec,
        "strict_set": isinstance(spec.get("strict"), bool),
        "strict": spec.get("strict") is True,
        "has_if": "if" in spec,
        "strata_engine": str(engine.get("id", "default") if isinstance(engine, dict) else engine or "default"),
        "strata_model": str(engine.get("model", "") if isinstance(engine, dict) else ""),
    }


SPEC_COLUMNS = [name for name in spec_row({}) if name not in STRATA_COLUMNS]


def spec_features(versions: pd.DataFrame) -> pd.DataFrame:
    """One row per version: the SPEC_COLUMNS (model inputs) and the STRATA_COLUMNS (not inputs).

    Keys: source_markdown_file_version_id, source_markdown_file_history_id, repo_full_name.
    Identical frontmatter text is parsed once.
    """
    parsed = {text: spec_row(parse_frontmatter(text)) for text in versions["frontmatter"].dropna().unique()}
    empty = spec_row({})
    rows = [parsed.get(text, empty) for text in versions["frontmatter"]]
    keys = versions[["source_markdown_file_version_id", "source_markdown_file_history_id", "repo_full_name"]]
    return pd.concat([keys.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


# --------------------------------------------------------------------------------------
# text -> chunks
# --------------------------------------------------------------------------------------

def text_hash(text: str) -> str:
    """Short content hash: the cache key of a chunk, and the identity of a prompt."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def chunk_text(text: object, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """text cut into pieces of at most max_chars, along its own structure where possible.

    1. cut in front of every Markdown heading, so a section stays together;
    2. a section that is too long is cut at blank lines, and the paragraphs are packed back
       together greedily up to max_chars;
    3. a paragraph that is still too long is cut at line ends, then by length.
    Empty pieces are dropped. Joining the chunks gives back the text up to whitespace.
    """
    if not isinstance(text, str) or not text.strip():
        return []

    def pack(parts: list[str], joiner: str) -> list[str]:
        packed, current = [], ""
        for part in parts:
            if current and len(current) + len(joiner) + len(part) > max_chars:
                packed.append(current)
                current = part
            else:
                current = current + joiner + part if current else part
        return packed + [current] if current else packed

    chunks = []
    for section in HEADING.split(text):
        section = section.strip()
        if len(section) <= max_chars:
            chunks.append(section)
            continue
        for block in pack([p.strip() for p in PARAGRAPH.split(section) if p.strip()], "\n\n"):
            if len(block) <= max_chars:
                chunks.append(block)
                continue
            for piece in pack(block.split("\n"), "\n"):
                chunks.extend(piece[i : i + max_chars] for i in range(0, len(piece), max_chars))
    return [chunk for chunk in chunks if chunk.strip()]


def version_chunks(versions: pd.DataFrame, max_chars: int = MAX_CHUNK_CHARS) -> pd.DataFrame:
    """One row per version with its prompt cut into chunks, and the same for the text this edit added.

    versions must be sorted by workflow file and rank (pp.versions_view does that).
    prompt_hash    hash of the whole prompt body (equal hash = identical prompt)
    prompt_chunks  chunks of the prompt body
    edit_chunks    chunks of the body lines added since the previous version of the file
                   (pp.changed_lines, bag-of-lines difference); [] for a file's first version
                   and for edits that leave the prompt alone
    """
    previous = versions.groupby("source_markdown_file_history_id")["body"].shift(1)
    first = versions.groupby("source_markdown_file_history_id").cumcount().eq(0)
    chunked: dict[str, list[str]] = {}
    rows = []
    for body, before, is_first in zip(versions["body"], previous, first):
        body = body if isinstance(body, str) else ""
        if body not in chunked:
            chunked[body] = chunk_text(body, max_chars)
        added = [] if is_first else pp.changed_lines(before, body)[1]
        rows.append(
            {
                "prompt_hash": text_hash(body),
                "prompt_chars": len(body),
                "prompt_chunks": chunked[body],
                "edit_chars": sum(len(line) for line in added),
                "edit_chunks": chunk_text("\n".join(added), max_chars),
            }
        )
    keys = versions[["source_markdown_file_version_id", "source_markdown_file_history_id", "repo_full_name"]]
    return pd.concat([keys.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def all_chunk_texts(chunks: pd.DataFrame) -> dict[str, str]:
    """Every distinct chunk in the table, keyed by its hash."""
    texts = pd.concat([chunks["prompt_chunks"].explode(), chunks["edit_chunks"].explode()]).dropna().unique()
    return {text_hash(text): text for text in texts}


# --------------------------------------------------------------------------------------
# chunks -> vectors (cached)
# --------------------------------------------------------------------------------------

def cache_file(encoder_name: str = ENCODER_NAME) -> Path:
    """data/processed/embeddings/<encoder>/chunks.npz"""
    return EMBED_DIR / re.sub(r"[^\w.-]+", "__", encoder_name) / "chunks.npz"


def load_cache(encoder_name: str = ENCODER_NAME) -> dict[str, np.ndarray]:
    """chunk hash -> vector for everything embedded so far with this encoder ({} if nothing yet)."""
    path = cache_file(encoder_name)
    if not path.is_file():
        return {}
    with np.load(path) as saved:
        return dict(zip(saved["hashes"].tolist(), saved["vectors"]))


def _save_cache(cache: dict[str, np.ndarray], encoder_name: str) -> Path:
    path = cache_file(encoder_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("chunks.part.npz")  # np.savez wants the .npz ending
    hashes = sorted(cache)
    np.savez(tmp, hashes=np.array(hashes), vectors=np.stack([cache[h] for h in hashes]).astype(np.float32))
    tmp.replace(path)
    return path


def load_encoder(encoder_name: str = ENCODER_NAME, device: str | None = None):
    """The sentence-transformers model (imported here, so the rest of the module works without it)."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(encoder_name, device=device)


def embed_chunks(
    texts: dict[str, str],
    encoder_name: str = ENCODER_NAME,
    force: bool = False,
    encoder: object | None = None,
    device: str | None = None,
    batch_size: int = 64,
) -> dict[str, np.ndarray]:
    """chunk hash -> unit-length vector for every chunk in texts.

    Only chunks missing from the cache are encoded, then the cache file is rewritten in one move,
    so an interrupted run loses at most the batch in progress and a repeated run encodes nothing.
    force=True ignores the cache for these chunks and encodes them again.
    encoder: anything with .encode(list_of_str, ...) -> array; loaded from encoder_name when needed.
    """
    cache = load_cache(encoder_name)
    missing = sorted(h for h in texts if force or h not in cache)
    if missing:
        encoder = encoder or load_encoder(encoder_name, device)
        vectors = encoder.encode(
            [texts[h] for h in missing], batch_size=batch_size, normalize_embeddings=True, show_progress_bar=True
        )
        cache.update(zip(missing, np.asarray(vectors, dtype=np.float32)))
        _save_cache(cache, encoder_name)
    print(f"{len(texts)} chunks: {len(missing)} encoded now, {len(texts) - len(missing)} from {cache_file(encoder_name)}")
    return {h: cache[h] for h in texts}


# --------------------------------------------------------------------------------------
# vectors -> one row per version
# --------------------------------------------------------------------------------------

def _unit(vector: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vector)
    return vector / norm if norm > 0 else vector


def pool(chunk_texts: list[str], vectors: dict[str, np.ndarray], dim: int) -> np.ndarray:
    """Mean of the chunks' vectors, scaled back to length 1; zeros when there are no chunks."""
    if len(chunk_texts) == 0:
        return np.zeros(dim, dtype=np.float32)
    return _unit(np.mean([vectors[text_hash(text)] for text in chunk_texts], axis=0)).astype(np.float32)


def version_embeddings(chunks: pd.DataFrame, vectors: dict[str, np.ndarray]) -> pd.DataFrame:
    """One row per version (same order as chunks) with its prompt vectors.

    state            e_t: pooled vector of the whole prompt
    edit             a_t: pooled vector of the text this edit added (zeros when has_edit is False)
    residual         e_t - e_0, e_0 = the state of the file's first version (what was built on top of the start)
    drift            1 - cos(e_t, e_(t-1)); 0 for a file's first version and when the prompt did not change
    dist_from_first  1 - cos(e_t, e_0)
    Vectors have length 1, so the cosine is their dot product.
    """
    dim = len(next(iter(vectors.values())))
    pooled: dict[str, np.ndarray] = {}
    for prompt, texts in zip(chunks["prompt_hash"], chunks["prompt_chunks"]):
        if prompt not in pooled:
            pooled[prompt] = pool(list(texts), vectors, dim)
    state = np.stack([pooled[prompt] for prompt in chunks["prompt_hash"]])
    edit = np.stack([pool(list(texts), vectors, dim) for texts in chunks["edit_chunks"]])

    # rows of one workflow file are next to each other and in rank order (version_chunks keeps
    # the order of pp.versions_view), so "first" and "previous" are plain row offsets
    files = chunks["source_markdown_file_history_id"].to_numpy()
    runs = 1 + int((files[1:] != files[:-1]).sum())
    assert runs == len(set(files)), "chunks must keep each workflow file's rows together"
    position = chunks.groupby("source_markdown_file_history_id").cumcount().to_numpy()
    index = np.arange(len(chunks))
    start = state[index - position]  # the file's first version
    before = state[np.where(position > 0, index - 1, index)]  # the previous version (itself for the first)

    out = chunks[["source_markdown_file_version_id", "source_markdown_file_history_id", "repo_full_name",
                  "prompt_hash", "prompt_chars", "edit_chars"]].copy()
    out["n_chunks"] = chunks["prompt_chunks"].map(len).to_numpy()
    out["has_edit"] = chunks["edit_chunks"].map(len).to_numpy() > 0
    out["drift"] = np.clip(1 - np.einsum("ij,ij->i", state, before), 0, 2)
    out["dist_from_first"] = np.clip(1 - np.einsum("ij,ij->i", state, start), 0, 2)
    out["state"] = list(state)
    out["edit"] = list(edit)
    out["residual"] = list(state - start)
    return out


def matrix(table: pd.DataFrame, column: str) -> np.ndarray:
    """A vector column (state, edit, residual) as one 2-D float32 array, rows in table order."""
    return np.stack(table[column].to_numpy()).astype(np.float32)


def build_or_load(name: str, build: Callable[[], pd.DataFrame], force: bool = False) -> pd.DataFrame:
    """data/processed/<name>.parquet if it exists, otherwise build() saved there. force=True always rebuilds."""
    path = pp.table_path(name)
    if path.is_file() and not force:
        print(f"{name}: loaded {path}")
        return pp.load_table(name)
    table = build()
    pp.save_table(table, name)
    print(f"{name}: built and saved {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return table
