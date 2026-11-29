# Failure loops in GitHub Agentic Workflows (NLBSE 2027, CS440 group 20)

This project is for the [NLBSE 2027](https://nlbse2027.github.io/) [GitHub Agentic Workflows Challenge](https://pavt.github.io/GHAW-H/calls/nlbse-2027-ghaw-challenge/).
It looks at how agentic workflows change over time and tries to spot when one is going wrong: error signals per edit,
a bad-state label per workflow version, run-level failure loops, and a rule that pauses a workflow early.

- Dataset: [GHAW-H](https://pavt.github.io/GHAW-H/) v0.1.2 (Hugging Face `pavtch/GHAW-H`); format described in the [GHAW-H paper](https://pavt.github.io/GHAW-H/assets/GHAW-H.pdf)
- Report: [report/cs440_g20_nlbse_team_draft.pdf](report/cs440_g20_nlbse_team_draft.pdf)
- Where each report section, table and figure comes from: [CONTENTS.md](CONTENTS.md)

## Requirements

- Python 3.10 or newer (tested on 3.11)
- The packages in [requirements.txt](requirements.txt)
- A few GB of free disk space (PyTorch, pulled in by `sentence-transformers`, is the largest package)
- An internet connection the first time, to download the GHAW-H tables
- No GPU and no GitHub token are needed to run the analysis. A token is only needed to fetch the GitHub data again (see [Optional: fetch the GitHub data again](#optional-fetch-the-github-data-again)).

## Setup

Run these from the repository root.

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m util.download_data
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m util.download_data
```

`python -m util.download_data` downloads the five GHAW-H Parquet tables into `data/`. It only fetches what is missing,
so it is safe to rerun (`--force` downloads them again). If you skip this step, the loaders read the tables straight from
Hugging Face instead, which works but is slower every time.

### What data is already in the repository

| Path | Contents |
| --- | --- |
| `data/repo_github_activity/` | commits, PR conversations, check runs and the full workflow-run history fetched from the GitHub API, one CSV per repository |
| `data/processed/pairs_scored.parquet` | the scored edits table written by `notebooks/repair_score.ipynb` |
| `results/` | the CSV outputs and figures behind the report |

The GHAW-H tables are not in the repository; `python -m util.download_data` downloads them.

## How to run

Start Jupyter from the repository root, then open the notebooks in `notebooks/`:

```bash
jupyter lab
```

Each notebook finds the project root on its own, so you can run it from anywhere inside the repository. Run the cells top to bottom.
Each notebook rebuilds what it needs from the data, so you can run any one of them on its own. The one hand-off is that
`04` reads `results/bad_state_labels.csv` from `03`, and that file is committed. This is the order the report follows:

| # | Notebook | What it does | Needs GHAW-H tables | Writes |
| --- | --- | --- | --- | --- |
| 1 | `report_analysis.ipynb` | error keywords, what was excluded and why, the error signals in use | yes | |
| 2 | `repair_score.ipynb` | repair score per edit and error rate over time | yes | `data/processed/pairs_scored.parquet` |
| 3 | `03_error_signals_bad_state.ipynb` | considerations when reading the signals; bad-state label per workflow version | yes | `results/bad_state_labels.csv`, `results/bad_state_annotation_sample.csv` |
| 4 | `04_workflow_run_history.ipynb` | ties every workflow run to the version that was live; adds `bad_live` to the bad-state labels | yes | `results/bad_state_labels.csv`, `results/live_run_summary.csv` |
| 5 | `02_run_markov_early_stop.ipynb` | run-level failure loops: Markov chain, next-run failure prediction, pause-after-k and circuit-breaker replays | **no** (only the CSVs in git) | `results/run_*.csv`, `results/figures/` |
| 6 | `05_repair_value_model.ipynb` | value model of how much repair is still to come for a workflow file | yes | |

Supporting notebooks: `01_boilerplate_audit.ipynb` (audit of boilerplate lines behind keyword hits, writes `results/boilerplate_candidates.csv`),
`data_pre_research.ipynb` (first look at the tables), and `_ghaw_old/` (the original GHAW-H notebooks, kept for reference).
`06_prompt_correction_model.ipynb` is currently an identical copy of `05_repair_value_model.ipynb`.

If you only want to reproduce the report's main results quickly, run `02_run_markov_early_stop.ipynb`. It needs no download
and runs on a laptop CPU.

**Prompt embeddings (notebook 05).** The prompt-embedding features are read from a local cache that is not in the
repository. With the default `RUN_ENCODER = False`, the notebook skips those feature blocks and runs everything else.
Set `RUN_ENCODER = True` to compute the embeddings with `sentence-transformers/all-MiniLM-L6-v2`. That downloads the model
and is slow without a GPU.

### Report figures

The three figures in Section V of the report are in `results/figures/`. To draw them again, run this from the repository root:

```bash
python -m report.figures                    # all three
python -m report.figures fig_pause_policy   # just one
```

Notebook `02_run_markov_early_stop.ipynb` draws the same figures.

### Building the report

The LaTeX source is [report/cs440_g20_nlbse_team_draft.tex](report/cs440_g20_nlbse_team_draft.tex) (IEEE conference class).
It uses the figures in `results/figures/`, so it builds as the repository is:

```bash
cd report
pdflatex cs440_g20_nlbse_team_draft.tex
pdflatex cs440_g20_nlbse_team_draft.tex
```

The same report in the IEEE Word template is `report/cs440_g20_nlbse_team_draft_ieee.docx`.

### Optional: fetch the GitHub data again

The fetched GitHub data is already in `data/repo_github_activity/`, so this is only needed to refresh or extend it.
Both fetchers skip repositories that are already on disk and need a GitHub token in `GITHUB_TOKEN`
(`workflow_runs_fetch` can also use `gh auth token`).

```bash
python -m util.workflow_runs_fetch --repos 5     # full run history, first 5 repositories not fetched yet
python -m util.workflow_runs_fetch               # all repositories
python -m util.github_fetch_og commits --limit 5 # commits / conversations / runs on the edit commits
```

The full fetch takes hours because of GitHub's rate limit.

## Repository layout

| Directory | Contents |
| --- | --- |
| `notebooks/` | the analysis, as listed above |
| `util/` | shared code: data download and loading (`download_data.py`, `ghaw_data.py`, `github_fetch.py`), error tokens (`error_tokens.py`), edits, signals, repair score and bad-state labels (`preprocess.py`), model features (`features.py`), run sequences, Markov chain and early-stop replays (`run_sequences.py`), GitHub fetchers (`github_fetch_og.py`, `workflow_runs_fetch.py`) |
| `data/` | input data (see above) |
| `results/` | CSV outputs and figures |
| `report/` | the report (PDF, LaTeX, Word) and `figures.py` |
| `research/` | write-ups behind the report: problem framing and research questions, error-token results, repair score, error signals and bad state, run-level Markov notes |
| `guide/` | short guide to the data and the error-token analysis |
| `ERROR_TOKENS.md` | every error token, phrase and regex, by the file that defines it |
| `CONTENTS.md` | report section → notebook → code → output |
