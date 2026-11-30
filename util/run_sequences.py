"""Run-level failure loops in agentic workflows: Markov model and early-stop replay.

The GHAW-H tables hold workflow *versions*; they say nothing about what happened
when a workflow ran. util.github_fetch added the GitHub Actions runs recorded on
the commits that edited the workflows (data/repo_github_activity/runs/). This
module treats each run of an agentic workflow (a ``*.lock.yml`` workflow run) as
one agent session and asks:

    RQ4  Are failures "sticky"? Once an agentic workflow fails, how likely is the
         next run to fail too (a failure loop), compared with after a success?
    RQ5  Can the outcome of the next run be predicted from the runs so far,
         early enough to stop a loop?
    RQ6  How many runs (and runner minutes) would a simple "pause after k
         failures in a row and alert a human" rule have saved, and at what cost
         in successful runs that would have been blocked?

States: S = success, F = failure (failure / startup_failure / timed_out),
C = cancelled. Skipped, neutral and action_required runs did no work and are
dropped. A workflow's runs are ordered by start time; the commit a run was
recorded on marks the workflow version ("episode") it ran under.

    runs = load_agent_runs()
    seqs = build_sequences(runs)
    T = transition_matrix(seqs)
    X = next_run_features(seqs)
    pol = replay_pause_policy(seqs, k=3)

Background and caveats: research/run_markov_notes.md.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = PROJECT_ROOT / "data" / "repo_github_activity" / "runs"

STATE_OF = {
    "success": "S",
    "failure": "F",
    "startup_failure": "F",
    "timed_out": "F",
    "cancelled": "C",
}
STATES = ["S", "F", "C"]
MAX_MINUTES = 360.0  # GitHub's job limit; longer "durations" are bad timestamps


# --------------------------------------------------------------------------- load

def load_agent_runs(runs_dir: Path = RUNS_DIR) -> pd.DataFrame:
    """One row per completed run of an agentic workflow, with state and minutes.

    Keeps workflow runs whose workflow file is a compiled gh-aw workflow
    (``.lock.yml``) and whose conclusion maps to S / F / C. ``minutes`` is NaN
    where the timestamps give a negative or > 6 h duration; ``minutes_filled``
    replaces those with the median of valid runs with the same state.
    """
    frames = [pd.read_csv(f, low_memory=False) for f in sorted(runs_dir.glob("*.csv"))]
    r = pd.concat(frames, ignore_index=True)
    r = r[(r["kind"] == "workflow_run") & r["workflow_path"].fillna("").str.endswith(".lock.yml")]
    r = r.drop_duplicates("run_id")
    r = r[r["conclusion"].isin(STATE_OF)].copy()
    r["state"] = r["conclusion"].map(STATE_OF)
    r["started_at"] = pd.to_datetime(r["started_at"], utc=True)
    r["completed_at"] = pd.to_datetime(r["completed_at"], utc=True)
    minutes = (r["completed_at"] - r["started_at"]).dt.total_seconds() / 60
    r["minutes"] = minutes.where((minutes >= 0) & (minutes <= MAX_MINUTES))
    med = r.groupby("state")["minutes"].transform("median")
    r["minutes_filled"] = r["minutes"].fillna(med)
    r["workflow"] = r["repo_full_name"] + ":" + r["workflow_path"]
    cols = [
        "repo_full_name", "workflow", "workflow_path", "name", "commit_sha", "run_id", "event",
        "conclusion", "state", "started_at", "minutes", "minutes_filled", "run_attempt",
    ]
    return r[cols].reset_index(drop=True)


WORKFLOW_RUNS_DIR = PROJECT_ROOT / "data" / "repo_github_activity" / "workflow_runs"
COMMITS_DIR = PROJECT_ROOT / "data" / "repo_github_activity" / "commits"


def load_version_commits(commits_dir: Path = COMMITS_DIR) -> pd.DataFrame:
    """One row per (workflow, version commit): the commits that changed a top-level
    ``.github/workflows/<name>.md`` file, with the time the version went live.

    ``landed`` is the PR merge time when the commit came through a merged PR (and
    merged after it was committed), else the commit time. This is the same rule as
    ``util.preprocess.live_run_table``, rebuilt from the commits CSVs so it runs
    without the GHAW-H Parquet tables.
    """
    import json

    frames = [pd.read_csv(f, low_memory=False) for f in sorted(commits_dir.glob("*.csv")) if f.name != "_repos.csv"]
    c = pd.concat(frames, ignore_index=True).drop_duplicates(["repo_full_name", "commit_sha"])
    files = c["files_changed"].fillna("[]").map(lambda s: json.loads(s) if s.startswith("[") else [])
    c = c.assign(file=files).explode("file").dropna(subset=["file"])
    top_md = c["file"].str.match(r"^\.github/workflows/[^/]+\.md$")
    c = c[top_md].copy()
    c["workflow_path"] = c["file"].str.replace(r"\.md$", ".lock.yml", regex=True).astype(object)
    committed = pd.to_datetime(c["committed_at"], utc=True)
    merged = pd.to_datetime(c["pr_merged_at"], utc=True, errors="coerce")
    c["landed"] = committed.where(~(merged > committed), merged)
    out = c[["repo_full_name", "workflow_path", "commit_sha", "landed"]].reset_index(drop=True)
    for col in ("repo_full_name", "workflow_path", "commit_sha"):  # plain object strings, as in the runs CSVs
        out[col] = out[col].astype(object)
    return out


def load_live_agent_runs(runs_dir: Path = WORKFLOW_RUNS_DIR, commits_dir: Path = COMMITS_DIR) -> pd.DataFrame:
    """Every completed default-branch run of an agentic workflow (from
    ``util.workflow_runs_fetch``), tied to the workflow version live when it ran.

    Same columns as ``load_agent_runs``; here ``commit_sha`` is the commit of the
    *version* the run belongs to (exact head-commit match first, else the latest
    version that had landed when the run was created), ``head_sha`` the run's own
    commit and ``match`` which rule tied it. Runs on other branches (testing a
    proposed change) and runs before a file's first version are dropped.
    Duration = updated_at - run_started_at, cleaned as in ``load_agent_runs``.
    """
    frames = [pd.read_csv(f, low_memory=False) for f in sorted(runs_dir.glob("*.csv.gz"))]
    r = pd.concat(frames, ignore_index=True).drop_duplicates("run_id")
    r = r[r["head_branch"].eq(r["default_branch"]) & r["conclusion"].isin(STATE_OF)].copy()
    for col in ("repo_full_name", "workflow_path", "head_sha"):
        r[col] = r[col].astype(object)
    r["created"] = pd.to_datetime(r["created_at"], utc=True)
    r["started_at"] = pd.to_datetime(r["run_started_at"], utc=True)

    v = load_version_commits(commits_dir)
    exact = r.merge(v[["repo_full_name", "workflow_path", "commit_sha"]],
                    left_on=["repo_full_name", "workflow_path", "head_sha"],
                    right_on=["repo_full_name", "workflow_path", "commit_sha"], how="inner")
    exact["match"] = "sha"
    rest = r[~r["run_id"].isin(exact["run_id"])].sort_values("created")
    by_time = pd.merge_asof(rest, v.sort_values("landed"), left_on="created", right_on="landed",
                            by=["repo_full_name", "workflow_path"], direction="backward")
    by_time = by_time.dropna(subset=["commit_sha"]).drop(columns="landed")
    by_time["match"] = "time"
    r = pd.concat([exact, by_time], ignore_index=True)

    r["state"] = r["conclusion"].map(STATE_OF)
    minutes = (pd.to_datetime(r["updated_at"], utc=True) - r["started_at"]).dt.total_seconds() / 60
    r["minutes"] = minutes.where((minutes >= 0) & (minutes <= MAX_MINUTES))
    r["minutes_filled"] = r["minutes"].fillna(r.groupby("state")["minutes"].transform("median"))
    r["workflow"] = r["repo_full_name"] + ":" + r["workflow_path"]
    r["name"] = r["workflow_path"].str.extract(r"([^/]+)\.lock\.yml$", expand=False)
    cols = [
        "repo_full_name", "workflow", "workflow_path", "name", "commit_sha", "head_sha", "match", "run_id",
        "event", "conclusion", "state", "started_at", "minutes", "minutes_filled", "run_attempt",
    ]
    return r[cols].reset_index(drop=True)


def build_sequences(runs: pd.DataFrame) -> pd.DataFrame:
    """runs sorted within each workflow, with position, episode and streak columns.

    pos          0-based index of the run within its workflow
    n_runs       runs in the workflow
    new_version  the run is on a different commit than the previous run
    episode      counter of versions within the workflow
    fail_streak  consecutive F up to and including this run, reset by S, C or a new version
    """
    s = runs.sort_values(["workflow", "started_at", "run_id"]).reset_index(drop=True)
    g = s.groupby("workflow", sort=False)
    s["pos"] = g.cumcount()
    s["n_runs"] = g["run_id"].transform("size")
    prev_sha = g["commit_sha"].shift()
    s["new_version"] = prev_sha.notna() & (prev_sha != s["commit_sha"])
    s["episode"] = s.groupby("workflow")["new_version"].cumsum()

    streak = np.zeros(len(s), dtype=int)
    is_f = (s["state"] == "F").to_numpy()
    reset = (s["pos"] == 0).to_numpy() | s["new_version"].to_numpy()
    for i in range(len(s)):
        if not is_f[i]:
            streak[i] = 0
        elif reset[i] or i == 0:
            streak[i] = 1
        else:
            streak[i] = streak[i - 1] + 1
    s["fail_streak"] = streak
    return s


# ------------------------------------------------------------------ descriptives

def failure_streaks(seqs: pd.DataFrame) -> pd.DataFrame:
    """One row per maximal run of consecutive F within a workflow (across versions)."""
    rows = []
    for wf, g in seqs.groupby("workflow", sort=False):
        st = g["state"].to_numpy()
        mins = g["minutes_filled"].to_numpy()
        versions = g["commit_sha"].to_numpy()
        i = 0
        while i < len(st):
            if st[i] != "F":
                i += 1
                continue
            j = i
            while j + 1 < len(st) and st[j + 1] == "F":
                j += 1
            ended = "S" if j + 1 < len(st) and st[j + 1] == "S" else (
                "C" if j + 1 < len(st) else "end of data")
            rows.append({
                "workflow": wf, "repo_full_name": g["repo_full_name"].iat[0], "length": j - i + 1,
                "minutes": float(mins[i:j + 1].sum()), "versions": len(set(versions[i:j + 1])),
                "ended_by": ended,
            })
            i = j + 1
    return pd.DataFrame(rows)


# ----------------------------------------------------------------- Markov chain

def transition_counts(seqs: pd.DataFrame, order: int = 1) -> pd.DataFrame:
    """Counts of (history -> next state) within workflows. order 1 or 2."""
    nxt = seqs.groupby("workflow")["state"].shift(-1)
    hist = seqs["state"]
    if order == 2:
        prev = seqs.groupby("workflow")["state"].shift(1)
        hist = prev + hist
    ok = nxt.notna() & hist.notna()
    return pd.crosstab(hist[ok], nxt[ok]).reindex(columns=STATES, fill_value=0)


def transition_matrix(seqs: pd.DataFrame, order: int = 1) -> pd.DataFrame:
    """Row-normalised transition probabilities, with an ``n`` column."""
    c = transition_counts(seqs, order)
    p = c.div(c.sum(axis=1), axis=0)
    p["n"] = c.sum(axis=1)
    return p


def bootstrap_stickiness(seqs: pd.DataFrame, n_boot: int = 1000, seed: int = 0) -> dict[str, float]:
    """P(F|F), P(F|S) and their ratio, with 95% CIs from resampling workflows.

    Resampling whole workflows keeps the dependence between runs of one workflow
    out of the interval (a run-level bootstrap would be far too narrow).
    """
    nxt = seqs.groupby("workflow")["state"].shift(-1)
    pair = pd.DataFrame({"wf": seqs["workflow"], "a": seqs["state"], "b": nxt}).dropna()
    per = pair.assign(ff=(pair.a == "F") & (pair.b == "F"), f_=(pair.a == "F"),
                      sf=(pair.a == "S") & (pair.b == "F"), s_=(pair.a == "S"))
    per = per.groupby("wf")[["ff", "f_", "sf", "s_"]].sum()
    rng = np.random.default_rng(seed)
    arr = per.to_numpy(dtype=float)

    def stats(a: np.ndarray) -> tuple[float, float, float]:
        ff, f_, sf, s_ = a.sum(axis=0)
        pff, psf = ff / f_, sf / s_
        return pff, psf, pff / psf

    point = stats(arr)
    boots = np.array([stats(arr[rng.integers(0, len(arr), len(arr))]) for _ in range(n_boot)])
    lo, hi = np.nanpercentile(boots, [2.5, 97.5], axis=0)
    return {
        "P(F|F)": point[0], "P(F|F) lo": lo[0], "P(F|F) hi": hi[0],
        "P(F|S)": point[1], "P(F|S) lo": lo[1], "P(F|S) hi": hi[1],
        "ratio": point[2], "ratio lo": lo[2], "ratio hi": hi[2],
        "workflows": len(arr),
    }


# ------------------------------------------------------- next-run prediction

FEATURES = [
    "last_S", "last_F", "last_C", "fail_streak", "fails_last3", "fail_rate_so_far",
    "log_runs_so_far", "log_hours_gap", "next_new_version", "next_event_schedule",
    "next_event_comment", "next_event_dispatch",
]


def next_run_features(seqs: pd.DataFrame) -> pd.DataFrame:
    """One row per run that has a next run in the same workflow: features known
    when the next run is triggered, and ``y`` = the next run failed.

    Everything describes runs up to and including the current one, plus three
    facts available at trigger time of the next run: how long since the current
    run, whether the workflow was edited in between (new commit), and the
    trigger event. Nothing from the next run's outcome or duration is used.
    """
    s = seqs
    g = s.groupby("workflow", sort=False)
    is_f = (s["state"] == "F").astype(int)
    out = pd.DataFrame(index=s.index)
    for st in STATES:
        out[f"last_{st}"] = (s["state"] == st).astype(int)
    out["fail_streak"] = s["fail_streak"]
    out["fails_last3"] = is_f.groupby(s["workflow"]).transform(lambda x: x.rolling(3, min_periods=1).sum())
    cum_f = is_f.groupby(s["workflow"]).cumsum()
    out["fail_rate_so_far"] = (cum_f + 1) / (s["pos"] + 1 + 2)  # Laplace-smoothed
    out["log_runs_so_far"] = np.log1p(s["pos"] + 1)
    nxt_start = g["started_at"].shift(-1)
    gap_h = (nxt_start - s["started_at"]).dt.total_seconds() / 3600
    out["log_hours_gap"] = np.log1p(gap_h.clip(lower=0))
    out["next_new_version"] = g["new_version"].shift(-1).astype(float).fillna(0).astype(int)
    ev = g["event"].shift(-1).fillna("")
    out["next_event_schedule"] = (ev == "schedule").astype(int)
    out["next_event_comment"] = ev.isin(["issue_comment", "pull_request_review_comment"]).astype(int)
    out["next_event_dispatch"] = (ev == "workflow_dispatch").astype(int)
    out["y"] = (g["state"].shift(-1) == "F").astype(float).where(nxt_start.notna())
    out["next_minutes"] = g["minutes_filled"].shift(-1)
    out["workflow"] = s["workflow"]
    out["repo"] = s["repo_full_name"]
    out["pos"] = s["pos"]
    return out.dropna(subset=["y"]).reset_index(drop=True)


def evaluate_next_run(X: pd.DataFrame, n_splits: int = 5, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Out-of-fold predictions of P(next run fails) and metrics per model.

    Folds group by repository, so no repository is in both train and test.
    Models: base rate, last outcome, first-order Markov chain (transition
    probabilities fitted on the training folds), logistic regression and
    gradient-boosted trees on FEATURES.
    """
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    y = X["y"].to_numpy()
    preds = {m: np.full(len(X), np.nan) for m in ["base rate", "last outcome", "Markov-1", "logistic", "boosted trees"]}
    last = X[["last_S", "last_F", "last_C"]].to_numpy().argmax(axis=1)
    gkf = GroupKFold(n_splits=n_splits)
    for tr, te in gkf.split(X, y, groups=X["repo"]):
        preds["base rate"][te] = y[tr].mean()
        preds["last outcome"][te] = (last[te] == 1).astype(float)
        p_markov = np.array([(y[tr][last[tr] == k].sum() + 1) / ((last[tr] == k).sum() + 2) for k in range(3)])
        preds["Markov-1"][te] = p_markov[last[te]]
        lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))
        lr.fit(X.iloc[tr][FEATURES], y[tr])
        preds["logistic"][te] = lr.predict_proba(X.iloc[te][FEATURES])[:, 1]
        gb = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                            l2_regularization=1.0, random_state=seed)
        gb.fit(X.iloc[tr][FEATURES], y[tr])
        preds["boosted trees"][te] = gb.predict_proba(X.iloc[te][FEATURES])[:, 1]

    w = 1.0 / X.groupby("workflow")["y"].transform("size").to_numpy()  # each workflow counts once
    rows = []
    for m, p in preds.items():
        rows.append({
            "model": m,
            "ROC AUC": roc_auc_score(y, p) if m != "base rate" else 0.5,
            "PR AUC": average_precision_score(y, p) if m != "base rate" else y.mean(),
            "Brier": brier_score_loss(y, np.clip(p, 0, 1)) if m not in ("logistic",) else np.nan,
            "ROC AUC (workflow-weighted)": roc_auc_score(y, p, sample_weight=w) if m != "base rate" else 0.5,
        })
    metrics = pd.DataFrame(rows).set_index("model")
    oof = X[["workflow", "repo", "pos", "y", "next_minutes"]].copy()
    for m, p in preds.items():
        oof[m] = p
    return metrics, oof


# ----------------------------------------------------------- early-stop replay

def replay_pause_policy(seqs: pd.DataFrame, k: int) -> dict[str, float]:
    """Replay the rule "after k failures in a row, pause the workflow and alert a
    human; resume when the workflow is next changed (a new commit)".

    Every run after the k-th consecutive failure of a version, up to the next
    version, is counted as blocked. Blocked failures are saved work; blocked
    successes and cancellations are the price of a false alarm.
    """
    blocked = np.zeros(len(seqs), dtype=bool)
    alerts = 0
    for _, g in seqs.groupby(["workflow", "episode"], sort=False):
        idx = g.index.to_numpy()
        hit = np.flatnonzero(g["fail_streak"].to_numpy() >= k)
        if len(hit):
            alerts += 1
            blocked[idx[hit[0] + 1:]] = True
    b = seqs[blocked]
    total_f = (seqs["state"] == "F").sum()
    return {
        "k": k,
        "alerts": alerts,
        "workflows alerted": seqs.loc[blocked, "workflow"].nunique(),
        "runs blocked": int(blocked.sum()),
        "failures blocked": int((b["state"] == "F").sum()),
        "successes blocked": int((b["state"] == "S").sum()),
        "precision": float((b["state"] == "F").mean()) if len(b) else np.nan,
        "share of all failures avoided": float((b["state"] == "F").sum() / total_f),
        "failed minutes saved": float(b.loc[b["state"] == "F", "minutes_filled"].sum()),
        "successful minutes lost": float(b.loc[b["state"] == "S", "minutes_filled"].sum()),
    }


def replay_circuit_breaker(seqs: pd.DataFrame, k: int, probe_every: int = 5) -> dict[str, float]:
    """Replay a circuit breaker: after k failures in a row, skip runs, but let every
    ``probe_every``-th run through as a probe; close (resume) when a probe succeeds
    or when the workflow is changed (a new version).

    Unlike ``replay_pause_policy`` this only acts on outcomes it would really see:
    while open, the outcomes of skipped runs are unknown and never update the
    breaker. Executed runs keep their real outcome (the replay assumes skipping a
    run does not change later ones).
    """
    st = seqs["state"].to_numpy()
    ver = seqs["commit_sha"].to_numpy()
    wf = seqs["workflow"].to_numpy()
    blocked = np.zeros(len(seqs), dtype=bool)
    probes = trips = 0
    streak, is_open, open_ver, since = 0, False, None, 0
    for i in range(len(seqs)):
        if i == 0 or wf[i] != wf[i - 1]:
            streak, is_open = 0, False
        if is_open and ver[i] != open_ver:
            is_open, streak = False, 0
        if is_open:
            since += 1
            if since % probe_every:
                blocked[i] = True
                continue
            probes += 1
            if st[i] == "S":
                is_open, streak = False, 0
            continue
        streak = streak + 1 if st[i] == "F" else 0
        if streak >= k:
            is_open, open_ver, since, trips = True, ver[i], 0, trips + 1
    b = seqs[blocked]
    total_f = (seqs["state"] == "F").sum()
    return {
        "k": k, "probe every": probe_every, "trips": trips, "probes": probes,
        "runs blocked": int(blocked.sum()),
        "failures blocked": int((b["state"] == "F").sum()),
        "successes blocked": int((b["state"] == "S").sum()),
        "cancelled blocked": int((b["state"] == "C").sum()),
        "precision": float((b["state"] == "F").mean()) if len(b) else np.nan,
        "share of all failures avoided": float((b["state"] == "F").sum() / total_f),
        "failed minutes saved": float(b.loc[b["state"] == "F", "minutes_filled"].sum()),
        "successful minutes lost": float(b.loc[b["state"] == "S", "minutes_filled"].sum()),
    }


def replay_score_gate(oof: pd.DataFrame, model: str, thresholds: list[float]) -> pd.DataFrame:
    """Gate each run individually: skip it when the model's P(fail) >= threshold."""
    rows = []
    total_f = oof["y"].sum()
    for t in thresholds:
        g = oof[oof[model] >= t]
        rows.append({
            "threshold": t, "runs gated": len(g),
            "precision": g["y"].mean() if len(g) else np.nan,
            "share of failures avoided": g["y"].sum() / total_f,
            "successes gated": int((g["y"] == 0).sum()),
            "failed minutes saved": g.loc[g["y"] == 1, "next_minutes"].sum(),
        })
    return pd.DataFrame(rows)
