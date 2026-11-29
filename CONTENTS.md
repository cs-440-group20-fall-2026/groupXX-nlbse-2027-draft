# Repository contents

CS440 group 20. This file lists where everything is, in the order the report presents it. The report
(`report/cs440_g20_nlbse_team_draft.pdf`) describes the methods and results; the code details live here.
Setup and how to run everything: `README.md`.

- dataset: GHAW-H v0.1.2 (`pavtch/GHAW-H`)
- setup: `pip install -r requirements.txt`, then `python -m util.download_data` for the GHAW-H tables (not in git)
- the fetched GitHub data is in git, so nothing has to be fetched again
- error tokens, phrases and patterns, by the file that defines them: `ERROR_TOKENS.md`
- short guide to the data and the error-token analysis: `guide/README.md`

## 1. Report section to code

| Report section | Notebook | Code | Write-up | Outputs |
| --- | --- | --- | --- | --- |
| II. Data Analysis: dataset | `notebooks/report_analysis.ipynb` (section 1) | `util/ghaw_data.py`, `util/download_data.py` | `research/notes.md`, `guide/01_dataset.md` | |
| II. Data Analysis: error tokens | `notebooks/report_analysis.ipynb` (sections 2 to 4), `notebooks/data_pre_research.ipynb`, `notebooks/01_boilerplate_audit.ipynb` | `util/error_tokens.py`, `util/preprocess.py` | `research/error_token_results.md`, `research/annotation_log.md`, `guide/03_error_tokens.md` to `guide/05_token_findings.md` | `results/token_presence_d2c71d17.csv`, `results/boilerplate_candidates.csv` |
| II. Data Analysis: data augmentation | `notebooks/report_analysis.ipynb` (section 5), `notebooks/04_workflow_run_history.ipynb` | `util/github_fetch.py` (loader), `util/github_fetch_og.py` and `util/workflow_runs_fetch.py` (fetchers) | `research/notes.md` (section 2), `guide/02_github_data.md` | `data/repo_github_activity/` |
| III. Approach 1: Predicting Bad Runs (bad-state label per version) | `notebooks/03_error_signals_bad_state.ipynb`, `notebooks/04_workflow_run_history.ipynb` (adds `bad_live`) | `util/preprocess.py` | `research/error_signals_and_bad_state.md` | `results/bad_state_labels.csv`, `results/bad_state_annotation_sample.csv`, `results/live_run_summary.csv` |
| IV. Approach 2: Repair Score (signals, score and rate) | `notebooks/report_analysis.ipynb` (sections 6 to 8), `notebooks/repair_score.ipynb` | `util/preprocess.py` | `research/repair_score_notes.md`, `research/error_signals_and_bad_state.md` (section 1) | `data/processed/pairs_scored.parquet` |
| IV. Approach 2: Learning from the Score (value model) | `notebooks/05_repair_value_model.ipynb`, `notebooks/06_prompt_correction_model.ipynb` | `util/preprocess.py`, `util/features.py` | | |
| V. Approach 3: Markov Chain over Runs and Early Stop | `notebooks/02_run_markov_early_stop.ipynb` | `util/run_sequences.py`, `report/figures.py` | `research/run_markov_notes.md` | `results/run_*.csv`, `results/figures/` |

The research questions and negative-outcome tracks behind all three approaches are in `research/problem_framing_and_rqs.md`.

## 2. Report tables and figures to their source

| In the report | Source |
| --- | --- |
| Table: token presence, raw and processed | `guide/04_token_presence.md` (raw: `research/error_token_results.md`; processed: `results/token_presence_d2c71d17.csv`) |
| Data fetched from GitHub | `research/notes.md` (section 2) |
| Table: bad-state labels | `results/bad_state_labels.csv`, via `research/error_signals_and_bad_state.md` (section 3) |
| Table: error signals per edit | `research/error_signals_and_bad_state.md` (section 1) |
| Equations: repair score and error rate | `research/repair_score_notes.md`, `util/preprocess.py` |
| Table: predicting the future rate | `notebooks/05_repair_value_model.ipynb` |
| Run-level data | `results/run_data_summary.csv`, `results/run_sampled_vs_full.csv` |
| Next-run failure probability | `results/run_markov_stickiness.csv` |
| Failure streaks and loops | `results/run_failure_loops.csv` |
| Next-failure models | `results/run_next_failure_models.csv` |
| Pause-after-k replay | `results/run_pause_policy.csv` |
| Circuit-breaker replay | `results/run_circuit_breaker.csv`, `results/run_circuit_breaker_probe.csv` |
| Score gate | `results/run_score_gate.csv` |
| Figure: failure streaks | `report/figures.py`, `fig_failure_streaks()` |
| Figure: next-run failure after two runs | `report/figures.py`, `fig_markov_next_failure()` |
| Figure: pause-after-k vs circuit breaker | `report/figures.py`, `fig_pause_policy()` |

## 3. Directories

### `report/`

| File | What it is |
| --- | --- |
| `cs440_g20_nlbse_team_draft.tex` | the report, IEEE conference format |
| `cs440_g20_nlbse_team_draft.pdf` | the compiled report |
| `cs440_g20_nlbse_team_draft_ieee.docx` | the same report in the IEEE Word template |
| `ieee-conf-template-original.docx` | the unmodified IEEE Word template |
| `figures.py` | one function per report figure; `python -m report.figures` draws them |

The report's figures are in `results/figures/`. To build the report, run `pdflatex cs440_g20_nlbse_team_draft.tex`
twice from `report/`.

### `notebooks/`

| File | What it does |
| --- | --- |
| `report_analysis.ipynb` | error keywords, what was excluded and how, the error signals |
| `repair_score.ipynb` | repair score per edit and error rate over time |
| `01_boilerplate_audit.ipynb` | audit of boilerplate lines behind keyword hits |
| `02_run_markov_early_stop.ipynb` | run-level failure loops: Markov chain, next-failure prediction, pause-after-k and circuit-breaker replays (needs no GHAW-H download) |
| `03_error_signals_bad_state.ipynb` | considerations for the signals and the bad-state label per version |
| `04_workflow_run_history.ipynb` | every run of every workflow file, tied to the version that was live; adds `bad_live` to the bad-state label |
| `05_repair_value_model.ipynb` | value model (direct evaluation and TD learning) of how much repair is still to come for a file |
| `06_prompt_correction_model.ipynb` | prompt-correction checks for the value model (currently an identical copy of `05`) |
| `data_pre_research.ipynb` | first queries on the GHAW-H tables and keyword hits in context |
| `_ghaw_old/` | the original GHAW-H repository notebooks, kept for reference |

### `util/`

| File | What it does |
| --- | --- |
| `download_data.py` | downloads the GHAW-H parquet tables into `data/` |
| `ghaw_data.py` | loads the GHAW-H tables (from `data/`, or from Hugging Face when they are not downloaded) |
| `error_tokens.py` | keyword vocabulary, matching, hit context, the two exclusions |
| `github_fetch.py` | loads the fetched GitHub CSVs (read-only) |
| `github_fetch_og.py` | the fetcher that produced the commits, conversations and runs CSVs from the GitHub REST API |
| `workflow_runs_fetch.py` | the fetcher that produced the full workflow-run history CSVs |
| `preprocess.py` | edits, signals, repair score, error rate, bad-state labels, live runs per version |
| `features.py` | model inputs: agent spec features and prompt embeddings |
| `run_sequences.py` | run sequences, Markov chain, prediction models, early-stop replay |

### `research/`

| File | What it covers |
| --- | --- |
| `notes.md` | where the project stands |
| `problem_framing_and_rqs.md` | research questions and negative-outcome tracks |
| `error_token_results.md` | keyword presence tables and hit-line context |
| `annotation_log.md` | manual spot-check of keyword hits |
| `repair_score_notes.md` | how the repair score and error rate are defined |
| `error_signals_and_bad_state.md` | the signals, 14 considerations, the bad-state label |
| `run_markov_notes.md` | method, results, discussion and threats for the run-level part |

### `guide/`

| File | What it covers |
| --- | --- |
| `README.md` | index and the key numbers in one table |
| `01_dataset.md` | GHAW-H: tables, the three texts per version, versions and edits |
| `02_github_data.md` | what was fetched from GitHub, coverage, where it is on disk |
| `03_error_tokens.md` | the vocabulary: 30 tokens, 6 phrases, the two exclusions |
| `04_token_presence.md` | presence of every token in prompt, config and lock, before and after the exclusions |
| `05_token_findings.md` | what the hits are, and why tokens are not used as error signals |

### `results/`

| File | Written by |
| --- | --- |
| `token_presence_d2c71d17.csv` | `notebooks/report_analysis.ipynb` |
| `boilerplate_candidates.csv` | `notebooks/01_boilerplate_audit.ipynb` |
| `bad_state_labels.csv`, `bad_state_annotation_sample.csv` | `notebooks/03_error_signals_bad_state.ipynb` (`bad_live` column added by `04`) |
| `live_run_summary.csv` | `notebooks/04_workflow_run_history.ipynb` |
| `run_data_summary.csv`, `run_sampled_vs_full.csv`, `run_failure_loops.csv`, `run_markov_stickiness.csv`, `run_next_failure_models.csv`, `run_pause_policy.csv`, `run_circuit_breaker.csv`, `run_circuit_breaker_probe.csv`, `run_score_gate.csv` | `notebooks/02_run_markov_early_stop.ipynb` |
| `figures/` | `notebooks/02_run_markov_early_stop.ipynb` |

### `data/`

| Path | What it holds |
| --- | --- |
| `repo_github_activity/commits/` | one CSV per repository: commit messages and pull requests |
| `repo_github_activity/conversations/` | one CSV per repository: PR comments and reviews |
| `repo_github_activity/runs/` | one CSV per repository: check runs and workflow runs on the edit commits |
| `repo_github_activity/workflow_runs/` | one gzipped CSV per repository: every run of every workflow file over the dataset window |
| `processed/pairs_scored.parquet` | the scored edits table |
