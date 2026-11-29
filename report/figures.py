"""Draws the 3 charts in Section V of the report (one function per chart).

    chart                         function                    data it uses                               numbers come from
    fig_failure_streaks.png       fig_failure_streaks()       data/repo_github_activity/workflow_runs/   rs.failure_streaks
    fig_markov_next_failure.png   fig_markov_next_failure()   data/repo_github_activity/workflow_runs/   rs.transition_matrix(order=2)
    fig_pause_policy.png          fig_pause_policy()          results/run_pause_policy.csv               rs.replay_pause_policy
                                                              results/run_circuit_breaker.csv            rs.replay_circuit_breaker

rs = util/run_sequences.py. The chart code is the same as in notebooks/02_run_markov_early_stop.ipynb,
it just saves to report/figures/ instead. The .tex file looks in report/figures/ first and then in
results/figures/ (where the notebook saves them), so the paper works even if this was never run.

Run from the main project folder:
    python -m report.figures                      all 3 charts
    python -m report.figures fig_pause_policy     just one chart
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # only save image files, don't open a window
import matplotlib.pyplot as plt
import pandas as pd

project_folder = Path(__file__).resolve().parents[1]  # the main repo folder
sys.path.insert(0, str(project_folder))  # so python can find the util folder
from util import run_sequences as rs  # noqa: E402

results_folder = project_folder / "results"
chart_folder = Path(__file__).resolve().parent / "figures"  # charts get saved here
chart_dpi = 200  # image quality

# colors used in every chart
blue_col, orange_col, text_col, grid_col = "#257de0", "#f47230", "#2b2b2b", "#e7e7e7"

# shared look for all charts (no top/right border, light grid, dark text)
chart_style = {
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#c2c2c2",
    "axes.grid": True,
    "grid.color": grid_col,
    "axes.axisbelow": True,
    "font.size": 10,
    "text.color": text_col,
    "axes.labelcolor": text_col,
    "xtick.color": text_col,
    "ytick.color": text_col,
}

# every result is shown 2 ways: with all workflows and without the 5 with the most failures
all_wf, no_top5 = "all workflows", "without top 5"


# ---------------------------------------------------------------- loading the data


def run_sequences() -> dict[str, pd.DataFrame]:
    """Loads the runs and puts them in order, once with all workflows and once without the top 5."""
    runs = rs.load_live_agent_runs()  # every run, tied to the workflow version that was live
    seqs = rs.build_sequences(runs)  # sort each workflow's runs by time
    fail_counts = (seqs["state"] == "F").groupby(seqs["workflow"]).sum()  # failed runs per workflow
    top5 = fail_counts.sort_values(ascending=False).head(5).index  # the 5 with the most failures
    return {all_wf: seqs, no_top5: rs.build_sequences(runs[~runs["workflow"].isin(top5)])}


def save_chart(fig: plt.Figure, name: str) -> Path:
    """Saves a chart as a png in the chart folder."""
    chart_folder.mkdir(exist_ok=True)  # make the folder if it's not there yet
    path = chart_folder / f"{name}.png"
    fig.tight_layout()  # stop labels from overlapping
    fig.savefig(path, dpi=chart_dpi)
    plt.close(fig)  # free up memory
    return path


# ---------------------------------------------------------------- the 3 charts


def fig_failure_streaks(data: dict[str, pd.DataFrame] | None = None) -> Path:
    """Figure 1: how long failure streaks are (left) and how many failed runs are in them (right)."""
    data = data or run_sequences()
    streaks = rs.failure_streaks(data[all_wf])  # one row per streak of failures in a row
    bins = [1, 2, 3, 5, 10, 25, 1000]  # streak lengths are grouped into these ranges
    labels = ["1", "2", "3-4", "5-9", "10-24", "25+"]
    groups = pd.cut(streaks["length"], bins=bins, right=False, labels=labels)
    streak_counts = groups.value_counts().reindex(labels)  # left chart: number of streaks
    runs_inside = streaks.groupby(groups, observed=False)["length"].sum().reindex(labels)  # right chart: failed runs

    with plt.rc_context(chart_style):
        fig, axes = plt.subplots(1, 2, figsize=(8, 2.8))  # 2 charts side by side
        for ax, vals, title in [(axes[0], streak_counts, "Failure streaks"), (axes[1], runs_inside, "Failed runs inside them")]:
            bars = ax.bar(labels, vals, color=blue_col, width=0.7)
            ax.bar_label(bars, fmt="%d", fontsize=8, padding=2)  # number on top of each bar
            ax.set_title(title, loc="left", fontsize=10)
            ax.set_xlabel("streak length (consecutive failed runs)")
            ax.grid(axis="x", visible=False)  # only horizontal grid lines
            ax.set_ylim(0, vals.max() * 1.18)  # room above the tallest bar for its number
        axes[0].set_ylabel("count")
        fig.suptitle(
            "Most streaks are one failure, but most failed runs sit in long loops", x=0.01, ha="left", fontsize=11
        )
        return save_chart(fig, "fig_failure_streaks")


def fig_markov_next_failure(data: dict[str, pd.DataFrame] | None = None) -> Path:
    """Figure 2: chance the next run fails, based on how the last 2 runs ended (the markov chain)."""
    data = data or run_sequences()
    # 2nd order markov chain = look at the last 2 runs to guess the next one
    second_order = {name: rs.transition_matrix(seqs, order=2) for name, seqs in data.items()}
    last_two = ["SS", "FS", "SF", "FF"]  # S = success, F = failure (older run first)
    nice_names = {"SS": "success, success", "FS": "failure, success", "SF": "success, failure", "FF": "failure, failure"}

    with plt.rc_context(chart_style):
        fig, ax = plt.subplots(figsize=(7, 3))
        bar_w = 0.38  # width of each bar
        spots = range(len(last_two))
        for i, (name, col) in enumerate([(all_wf, blue_col), (no_top5, orange_col)]):
            vals = second_order[name].loc[last_two, "F"]  # chance the next run is F
            # put the blue and orange bars next to each other
            bars = ax.bar([s + (i - 0.5) * (bar_w + 0.02) for s in spots], vals, width=bar_w, color=col, label=name)
            ax.bar_label(bars, labels=[f"{v:.0%}" for v in vals], fontsize=8, padding=2)  # % on top of each bar
        ax.set_xticks(list(spots))
        ax.set_xticklabels([nice_names[h] for h in last_two])
        ax.set_xlabel("outcome of the last two runs (older, newer)")
        ax.set_ylabel("P(next run fails)")
        ax.set_ylim(0, 1.05)
        ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")  # show the y axis as %
        ax.grid(axis="x", visible=False)
        ax.legend(frameon=False, loc="upper left")
        ax.set_title("After two failures in a row, the next run almost always fails", loc="left", fontsize=11)
        return save_chart(fig, "fig_markov_next_failure")


def fig_pause_policy() -> Path:
    """Figure 3: pause until edited (orange) vs circuit breaker (blue) for k = 1 to 6.
    Left = how many failed runs each rule avoids. Right = how many blocked runs really would have failed."""
    # these csv files are made by the notebook (section 5)
    pause = pd.read_csv(results_folder / "run_pause_policy.csv").set_index(["data", "k"])
    breaker = pd.read_csv(results_folder / "run_circuit_breaker.csv").set_index(["data", "k"])

    with plt.rc_context(chart_style):
        fig, axes = plt.subplots(1, 2, figsize=(8, 3))  # 2 charts side by side
        for name, tab, col in [("pause until edited", pause.loc[all_wf], orange_col),
                               ("circuit breaker (probe every 5th)", breaker.loc[all_wf], blue_col)]:
            axes[0].plot(tab.index, tab["share of all failures avoided"], color=col, lw=2, marker="o", ms=6, label=name)
            axes[1].plot(tab.index, tab["precision"], color=col, lw=2, marker="o", ms=6, label=name)
        axes[0].set_title("Share of all failed runs avoided", loc="left", fontsize=10)
        axes[1].set_title("Blocked runs that would have failed", loc="left", fontsize=10)
        for ax in axes:
            ax.set_xlabel("k = failures in a row before tripping")
            ax.set_ylim(0, 1.02)
            ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")  # show the y axis as %
            ax.set_xticks(range(1, 7))
        axes[1].legend(frameon=False, loc="lower right", fontsize=8)
        fig.suptitle(
            "Pausing until someone edits blocks good runs; probing lets the workflow recover",
            x=0.01,
            ha="left",
            fontsize=11,
        )
        return save_chart(fig, "fig_pause_policy")


# ---------------------------------------------------------------- running it

# chart name -> the function that draws it
charts = {
    "fig_failure_streaks": fig_failure_streaks,
    "fig_markov_next_failure": fig_markov_next_failure,
    "fig_pause_policy": fig_pause_policy,
}
needs_runs = {"fig_failure_streaks", "fig_markov_next_failure"}  # these 2 use the run data (loaded once)


def main(names: list[str]) -> int:
    """Draws the charts asked for, or all 3 if none were named."""
    unknown = sorted(set(names) - set(charts))
    if unknown:  # a chart name that doesn't exist
        print(f"unknown figure(s) {unknown}; choose from {sorted(charts)}", file=sys.stderr)
        return 2
    names = names or list(charts)  # no names given = draw all 3
    data = run_sequences() if needs_runs & set(names) else None  # load the runs only if needed
    for name in names:
        path = charts[name](data) if name in needs_runs else charts[name]()
        print(path.relative_to(project_folder))  # show where it was saved
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
