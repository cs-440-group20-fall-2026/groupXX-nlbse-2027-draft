# Repository contents

Where everything is, in the order the report presents it. The report describes the methods and results;
the code details live here.

- dataset: GHAW-H v0.1.2 (`pavtch/GHAW-H`)
- setup: `pip install -r requirements.txt`, then `python -m util.download_data` for the GHAW-H tables (not in git)
- the fetched GitHub data is in git, so nothing has to be fetched again
- error tokens, phrases and patterns, by the file that defines them: `ERROR_TOKENS.md`
- short guide to the data and the error-token analysis: `guide/README.md`

## 1. Report section to code

| Report section | Notebook | Code | Write-up | Outputs |
| --- | --- | --- | --- | --- |
| Initial data analysis: dataset | `notebooks/report_analysis.ipynb` (section 1) | `util/ghaw_data.py`, `util/download_data.py` | `research/notes.md` | |
| Initial data analysis: parsing | `notebooks/report_analysis.ipynb` (sections 2 to 4), `notebooks/data_pre_research.ipynb`, `notebooks/01_boilerplate_audit.ipynb` | `util/error_tokens.py`, `util/preprocess.py` | `research/error_token_results.md`, `research/annotation_log.md` | `results/token_presence_d2c71d17.csv`, `results/boilerplate_candidates.csv` |
| Initial data analysis: data augmentation | `notebooks/report_analysis.ipynb` (section 5) | `util/github_fetch.py` (loader), `util/github_fetch_og.py` (fetcher) | `research/notes.md` (section 2) | `data/repo_github_activity/` |
| Approach: error signals and repair score | `notebooks/report_analysis.ipynb` (sections 6 to 8), `notebooks/repair_score.ipynb` | `util/preprocess.py`, `util/features.py` | `research/repair_score_notes.md` | `data/processed/pairs_scored.parquet` |
| Approach: bad-state label per version | `notebooks/03_error_signals_bad_state.ipynb` | `util/preprocess.py` | `research/error_signals_and_bad_state.md` | `results/bad_state_labels.csv`, `results/bad_state_annotation_sample.csv` |
| Approach: run-level failure loops and early stop | `notebooks/02_run_markov_early_stop.ipynb` | `util/run_sequences.py` | `research/run_markov_notes.md` | `results/run_*.csv`, `results/figures/` |

## 2. Report tables and figures to their source

| In the report | Source |
| --- | --- |
| Token presence, top 10 per column | `research/error_token_results.md` |
| Hit lines behind the saturated cells | `research/error_token_results.md` |
| Data fetched from GitHub | `research/notes.md` (section 2) |
| Error signals per edit | `research/error_signals_and_bad_state.md` (section 1) |
| Bad-state labels | `results/bad_state_labels.csv` |
| Considerations when reading the signals | `research/error_signals_and_bad_state.md` (section 2) |
| Run-level data | `results/run_data_summary.csv` |
| Next-run failure probability | `results/run_markov_stickiness.csv` |
| Failure streaks and loops | `results/run_failure_loops.csv` |
| Next-failure models | `results/run_next_failure_models.csv` |
| Pause-after-k replay | `results/run_pause_policy.csv` |
| Circuit-breaker replay | `results/run_circuit_breaker.csv`, `results/run_circuit_breaker_probe.csv` |
| Score gate | `results/run_score_gate.csv` |
| Figure: failure streaks | `report/figures.py`, `fig_failure_streaks()` |
| Figure: next-run failure after two runs | `report/figures.py`, `fig_markov_next_failure()` |
| Figure: pause-until-edited vs circuit breaker | `report/figures.py`, `fig_pause_policy()` |

## 3. Directories

### `report/`

| File | What it is |
| --- | --- |
| `cs440_g20_nlbse_mt_rt_lg.tex` | the report, IEEE conference format |
| `nlbse-report-draft.docx` | the same report in the IEEE Word template |
| `ieee-conf-template-original.docx` | the unmodified IEEE Word template |
| `figures.py` | one function per report figure; `python -m report.figures` writes them to `report/figures/` |
| `appendix_notes.md` | material kept out of the report: framing, research questions, discussion, threats, open items |

### `notebooks/`

| File | What it does |
| --- | --- |
| `report_analysis.ipynb` | error keywords, what was excluded and how, the error signals |
| `repair_score.ipynb` | repair score per edit and error rate over time |
| `02_run_markov_early_stop.ipynb` | run-level failure loops: Markov chain, next-failure prediction, pause-after-k replay |
| `03_error_signals_bad_state.ipynb` | considerations for the signals and the bad-state label per version |
| `01_boilerplate_audit.ipynb` | audit of boilerplate lines behind keyword hits |
| `data_pre_research.ipynb` | first queries on the GHAW-H tables and keyword hits in context |
| `_ghaw_old/` | the original GHAW-H repository notebooks, kept for reference |

### `util/`

| File | What it does |
| --- | --- |
| `download_data.py` | downloads the GHAW-H parquet tables into `data/` |
| `ghaw_data.py` | loads the GHAW-H tables |
| `error_tokens.py` | keyword vocabulary, matching, hit context, the two exclusions |
| `github_fetch.py` | loads the fetched GitHub CSVs (read-only) |
| `github_fetch_og.py` | the fetcher that produced those CSVs from the GitHub REST API |
| `preprocess.py` | edits, signals, repair score, error rate, bad-state labels |
| `features.py` | model inputs: agent spec features and prompt embeddings |
| `run_sequences.py` | run sequences, Markov chain, prediction models, early-stop replay |
| `create_latex.sh` | builds `report/cs440_g20_nlbse_mt_rt_lg.pdf` in Docker |

### `research/`

| File | What it covers |
| --- | --- |
| `notes.md` | where the project stands |
| `problem_framing_and_rqs.md` | research questions and negative-outcome tracks |
| `error_token_results.md` | keyword presence tables and hit-line context |
| `annotation_log.md` | manual spot-check of keyword hits |
| `repair_score_notes.md` | how the repair score and error rate are defined |
| `error_signals_and_bad_state.md` | the signals, 14 considerations, the bad-state label |

### `results/`

| File | Written by |
| --- | --- |
| `token_presence_d2c71d17.csv` | `notebooks/report_analysis.ipynb` |
| `boilerplate_candidates.csv` | `notebooks/01_boilerplate_audit.ipynb` |
| `bad_state_labels.csv`, `bad_state_annotation_sample.csv` | `notebooks/03_error_signals_bad_state.ipynb` |
| `run_data_summary.csv`, `run_failure_loops.csv`, `run_markov_stickiness.csv`, `run_next_failure_models.csv`, `run_pause_policy.csv`, `run_score_gate.csv` | `notebooks/02_run_markov_early_stop.ipynb` |
| `figures/` | `notebooks/02_run_markov_early_stop.ipynb` |

### `data/`

| Path | What it holds | In git |
| --- | --- | --- |
| `*.parquet` | the GHAW-H tables | no, downloaded |
| `repo_github_activity/commits/` | one CSV per repository: commit messages and pull requests | yes |
| `repo_github_activity/conversations/` | one CSV per repository: PR comments and reviews | yes |
| `repo_github_activity/runs/` | one CSV per repository: check runs and workflow runs | yes |
| `processed/pairs_scored.parquet` | the scored edits table | yes |
