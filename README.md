# groupXX-nlbse-2027-draft

NLBSE Challenge focused on agent coding workflows over time, focused on identifying error/negative outcome tracks
https://nlbse2027.github.io/

Our approach best fits in to the [GitHub Agentic Workflows Challenge](https://pavt.github.io/GHAW-H/calls/nlbse-2027-ghaw-challenge/)

Data Repository
https://pavt.github.io/GHAW-H/

Helpful in understanding format: https://pavt.github.io/GHAW-H/assets/GHAW-H.pdf?v=420906b

Directories
- `notebooks/report_analysis.ipynb`: error keywords, what we excluded, and the error signals we use
- `notebooks/03_error_signals_bad_state.ipynb`: special considerations for the error signals, and the bad-state label per workflow version (writes `results/bad_state_labels.csv`)
- `notebooks/04_workflow_run_history.ipynb`: every run of every workflow file, tied to the version that was live; adds `bad_live` to the bad-state label (fetch: `python -m util.workflow_runs_fetch`)
- `research/error_signals_and_bad_state.md`: part 2 write-up: the signals, 14 special considerations, the bad-state label
- `notebooks/repair_score.ipynb`: repair score per edit and error rate over time (not committed yet)
- `notebooks/02_run_markov_early_stop.ipynb`: run-level failure loops — Markov chain over run outcomes, next-run failure prediction, and a replay of "pause after k failures" vs a probing circuit breaker, on the full run history from `04` (needs only `data/repo_github_activity/workflow_runs/` and `commits/`; no GHAW-H download, no GPU)
- `research/run_markov_notes.md`: method, results, discussion and threats for the run-level part, written for the paper
- `notebooks/`: earlier notebooks (`_ghaw_old/` = original GHAW-H repo notebooks)
- `util/run_sequences.py`: run sequences (each run tied to the live workflow version), Markov chain, prediction models, pause and circuit-breaker replays used by `02_run_markov_early_stop.ipynb`
- `util/`: helpers (download and loading, error tokens, GitHub fetches, preprocessing, model input features)
- `research/notes.md`: where the project stands
- `research/repair_score_notes.md`: how the repair score and error rate are defined
- `data/`: the fetched GitHub CSVs (`data/repo_github_activity/`) and the scored edits table are in git; the GHAW-H tables are not (`python -m util.download_data`)
