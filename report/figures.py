"""Every figure in report/cs440_g20_nlbse_mt_rt_lg.tex, one function per figure.

Each function names the data it reads and the util function that computes the plotted numbers,
so a figure in the paper can be traced back to its source:

    figure                        function here               data                                   computed by
    fig_failure_streaks.png       fig_failure_streaks()       data/repo_github_activity/runs/*.csv   rs.failure_streaks
    fig_markov_next_failure.png   fig_markov_next_failure()   data/repo_github_activity/runs/*.csv   rs.transition_matrix(order=2)
    fig_pause_policy.png          fig_pause_policy()          results/run_pause_policy.csv           rs.replay_pause_policy (notebook 02)

(rs = util/run_sequences.py.) The plotting code is the code of notebooks/02_run_markov_early_stop.ipynb
(cells 7, 11 and 16), moved here unchanged apart from the output folder.

Figures are written to report/figures/. cs440_g20_nlbse_mt_rt_lg.tex looks there first and falls back to
results/figures/ (the copies saved by the notebook), so the paper builds before this has been run.

From the project root:
    python -m report.figures                      all figures
    python -m report.figures fig_pause_policy     one figure
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write files only; no window needed
import matplotlib.pyplot as plt
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from util import run_sequences as rs  # noqa: E402

RESULTS_DIR = PROJECT_ROOT / "results"
FIG_DIR = Path(__file__).resolve().parent / "figures"
DPI = 200

BLUE, ORANGE, INK, GRID = "#257de0", "#f47230", "#2b2b2b", "#e7e7e7"
STYLE = {
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#c2c2c2",
    "axes.grid": True,
    "grid.color": GRID,
    "axes.axisbelow": True,
    "font.size": 10,
    "text.color": INK,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
}

# the two views every run-level result is reported on
ALL, REST = "all workflows", "without top 5"


# --------------------------------------------------------------------------------------
# data
# --------------------------------------------------------------------------------------


def run_sequences() -> dict[str, pd.DataFrame]:
    """Run sequences for both views: {ALL: ..., REST: ...}.

    Same steps as notebook 02 cell 1: load the agentic workflow runs, order them per workflow,
    then build the sequences again without the five workflows that have the most runs.
    """
    runs = rs.load_agent_runs()
    seqs = rs.build_sequences(runs)
    top5 = seqs.groupby("workflow").size().sort_values(ascending=False).head(5).index
    return {ALL: seqs, REST: rs.build_sequences(runs[~runs["workflow"].isin(top5)])}


def _save(fig: plt.Figure, name: str) -> Path:
    FIG_DIR.mkdir(exist_ok=True)
    path = FIG_DIR / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


# --------------------------------------------------------------------------------------
# figures
# --------------------------------------------------------------------------------------


def fig_failure_streaks(data: dict[str, pd.DataFrame] | None = None) -> Path:
    """Failure streaks by length (left) and the failed runs inside them (right). All workflows.

    Data: rs.failure_streaks on the run sequences, one row per maximal run of consecutive failures.
    Bins: 1, 2, 3-4, 5-9, 10-24, 25+ runs. The totals match results/run_failure_loops.csv.
    """
    data = data or run_sequences()
    streaks = rs.failure_streaks(data[ALL])
    bins = [1, 2, 3, 5, 10, 25, 1000]
    labels = ["1", "2", "3-4", "5-9", "10-24", "25+"]
    cut = pd.cut(streaks["length"], bins=bins, right=False, labels=labels)
    counts = cut.value_counts().reindex(labels)
    runs_in = streaks.groupby(cut, observed=False)["length"].sum().reindex(labels)

    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(1, 2, figsize=(8, 2.8))
        for ax, vals, title in [(axes[0], counts, "Failure streaks"), (axes[1], runs_in, "Failed runs inside them")]:
            bars = ax.bar(labels, vals, color=BLUE, width=0.7)
            ax.bar_label(bars, fmt="%d", fontsize=8, padding=2)
            ax.set_title(title, loc="left", fontsize=10)
            ax.set_xlabel("streak length (consecutive failed runs)")
            ax.grid(axis="x", visible=False)
            ax.set_ylim(0, vals.max() * 1.18)
        axes[0].set_ylabel("count")
        fig.suptitle(
            "Most streaks are one failure, but most failed runs sit in long loops", x=0.01, ha="left", fontsize=11
        )
        return _save(fig, "fig_failure_streaks")


def fig_markov_next_failure(data: dict[str, pd.DataFrame] | None = None) -> Path:
    """P(next run fails) given the outcomes of the last two runs, for both views.

    Data: rs.transition_matrix(order=2), column F, rows SS / FS / SF / FF (older, newer).
    """
    data = data or run_sequences()
    second_order = {name: rs.transition_matrix(seqs, order=2) for name, seqs in data.items()}
    hist = ["SS", "FS", "SF", "FF"]
    names = {"SS": "success, success", "FS": "failure, success", "SF": "success, failure", "FF": "failure, failure"}

    with plt.rc_context(STYLE):
        fig, ax = plt.subplots(figsize=(7, 3))
        w = 0.38
        x = range(len(hist))
        for i, (name, col) in enumerate([(ALL, BLUE), (REST, ORANGE)]):
            vals = second_order[name].loc[hist, "F"]
            bars = ax.bar([xi + (i - 0.5) * (w + 0.02) for xi in x], vals, width=w, color=col, label=name)
            ax.bar_label(bars, labels=[f"{v:.0%}" for v in vals], fontsize=8, padding=2)
        ax.set_xticks(list(x))
        ax.set_xticklabels([names[h] for h in hist])
        ax.set_xlabel("outcome of the last two runs (older, newer)")
        ax.set_ylabel("P(next run fails)")
        ax.set_ylim(0, 1.05)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
        ax.grid(axis="x", visible=False)
        ax.legend(frameon=False, loc="upper left")
        ax.set_title("After two failures in a row, the next run almost always fails", loc="left", fontsize=11)
        return _save(fig, "fig_markov_next_failure")


def fig_pause_policy() -> Path:
    """Pause-after-k replay: share of failed runs avoided (left) and precision (right), k = 1 to 6.

    Data: results/run_pause_policy.csv, written by notebook 02 cell 15 from rs.replay_pause_policy.
    The same file is the source of the pause-policy table in cs440_g20_nlbse_mt_rt_lg.tex.
    """
    policy = pd.read_csv(RESULTS_DIR / "run_pause_policy.csv").set_index(["data", "k"])

    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(1, 2, figsize=(8, 3))
        for name, col in [(ALL, BLUE), (REST, ORANGE)]:
            p = policy.loc[name]
            axes[0].plot(p.index, p["share of all failures avoided"], color=col, lw=2, marker="o", ms=6, label=name)
            axes[1].plot(p.index, p["precision"], color=col, lw=2, marker="o", ms=6, label=name)
            axes[0].annotate(
                name,
                (p.index[-1], p["share of all failures avoided"].iat[-1]),
                xytext=(6, 0),
                textcoords="offset points",
                va="center",
                fontsize=8,
                color=INK,
            )
        axes[0].set_title("Share of all failed runs avoided", loc="left", fontsize=10)
        axes[1].set_title("Blocked runs that would have failed", loc="left", fontsize=10)
        for ax in axes:
            ax.set_xlabel("k = failures in a row before pausing")
            ax.set_ylim(0, 1.02)
            ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
            ax.set_xticks(range(1, 7))
        axes[0].set_xlim(0.7, 7.6)
        axes[1].legend(frameon=False, loc="lower right")
        fig.suptitle(
            "Pausing after 2-3 failures catches most wasted runs and rarely blocks a success",
            x=0.01,
            ha="left",
            fontsize=11,
        )
        return _save(fig, "fig_pause_policy")


FIGURES = {
    "fig_failure_streaks": fig_failure_streaks,
    "fig_markov_next_failure": fig_markov_next_failure,
    "fig_pause_policy": fig_pause_policy,
}
NEEDS_RUNS = {"fig_failure_streaks", "fig_markov_next_failure"}  # these two share one load of the run CSVs


def main(names: list[str]) -> int:
    unknown = sorted(set(names) - set(FIGURES))
    if unknown:
        print(f"unknown figure(s) {unknown}; choose from {sorted(FIGURES)}", file=sys.stderr)
        return 2
    names = names or list(FIGURES)
    data = run_sequences() if NEEDS_RUNS & set(names) else None
    for name in names:
        path = FIGURES[name](data) if name in NEEDS_RUNS else FIGURES[name]()
        print(path.relative_to(PROJECT_ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
