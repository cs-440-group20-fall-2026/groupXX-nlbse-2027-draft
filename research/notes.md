# Project notes

Where the project stands. Last updated 2026-11-28.

- dataset: GHAW-H v0.1.2 (`pavtch/GHAW-H`): 262 repositories, 604 workflow files, 2,820 versions, 2025-10-03 to 2026-06-27
- research questions: `research/problem_framing_and_rqs.md`
- scoring details: `research/repair_score_notes.md`

## 1. Findings so far

- **Error words in the workflow files measure topic, not errors (RQ1).** After excluding syntax and compiler output, the remaining hits are prompt instructions, workflow names, error-handling code and config values.
- **The dataset has no outcome.** It holds file versions only, so we fetched commit messages, pull requests and run results from GitHub.
- **The unit is the edit**: 2,216 pairs of consecutive versions in 406 workflow files. 65% change 10 lines or fewer, 56% touch only the config.
- **No single error signal is reliable, but they agree.** Each edit gets a soft repair score, smoothed over time into an error rate per workflow file.

## 2. Data we added

| Fetch | Result |
| --- | --- |
| commits and their pull requests | 2,001 commits in 261 repositories; 1,409 in a PR |
| PR comments and reviews | 9,618 comments on 1,167 PRs; about half from bots |
| check runs and workflow runs | 274,384 rows; the workflow's own run failed on 215 edits |
| every run of every workflow file (run history) | 395,584 runs of 340 workflow files in 256 repositories; 61% of versions have a run while live (32% before) |

- in git under `data/repo_github_activity/<kind>/`, one CSV per repository; no need to fetch again
- to refetch: `GITHUB_TOKEN=... python -m util.github_fetch {commits|conversations|runs}` (about 75 minutes each; skips what is on disk)
- run history: `python -m util.workflow_runs_fetch` (several hours: `elastic/kibana` alone has 215,534 runs; gzipped CSVs; skips what is on disk). `Azure/azure-sdk-for-net` still to add
- one repository no longer exists on GitHub (9 commits)

## 3. Error signals

In use (7), in three families:

| Family | Signals |
| --- | --- |
| stated by the author | revert; fix as the commit type or first word; fix in the branch name; fix later in the headline |
| reviewed | a person commented on the workflow file; changes requested on the PR |
| observed | the workflow's own run failed on the commit |

Measured but not used yet (13, `pp.additional_signals`):

| Group | Signals | Edits |
| --- | --- | --- |
| run sequence | red to green; failure streak | 69; 52 |
| run detail | agentic job failed; cancelled; retried | 143; 44; 20 |
| the prompt edit | guardrail added ("do not", "never") | 330 |
| wording beyond "fix" | commit body explains a problem; corrective headline (disable, stop, to avoid) | 343; 210 |
| people | bug label; review comment names a problem | 19; 40 |
| across repositories | upstream wave; after a compiler bump | 321; 456 |
| compiled file | stale lock | 59 |

- 968 edits fire a signal in use; 744 more fire only an additional one
- upstream-wave edits fail their own run about twice as often as average while authors rarely call them repairs: errors caused by changes in the tool

## 4. Model inputs (built, not yet used)

- agent spec: 35 counts and flags from the config
- prompt: embeddings of the whole prompt and of the text each edit added
- kept out: engine and model (only used to split results), and everything behind the signals
- 167 of 604 workflow files start as an exact copy of a file in another repository: keep copies on one side of any split

## 5. Where things are

| File | Does |
| --- | --- |
| `notebooks/report_analysis.ipynb` | error keywords, what we excluded and how, the error signals |
| `notebooks/repair_score.ipynb` | repair score and error rate; saves `data/processed/pairs_scored.parquet` |
| `util/ghaw_data.py`, `util/download_data.py` | load and download the GHAW-H tables |
| `util/error_tokens.py` | keyword vocabulary and the two exclusions |
| `util/github_fetch.py` | loads the fetched CSVs (read-only; the fetcher itself is not committed) |
| `notebooks/03_error_signals_bad_state.ipynb` | special considerations for the signals; bad-state label per version (`research/error_signals_and_bad_state.md`) |
| `notebooks/04_workflow_run_history.ipynb` | run history: attribution check, coverage, `bad_live` and the label with live runs |
| `util/workflow_runs_fetch.py` | fetches the run history |
| `util/preprocess.py` | edits, signals, repair score, error rate, live-run attribution, bad-state labels |
| `util/features.py` | agent spec features and prompt embeddings |

To run: `python -m util.download_data` for the GHAW-H tables (not in git), then either notebook.

## 6. Limits

- most signals depend on how people word commits
- run failures: on the edit's commit for 32% of versions, while live for 61%; almost none before 2026-01
- 29% of edits are outside pull requests and can fire fewer signals
- short histories: 198 of 604 workflow files have one version
- planned: re-edit churn, config rollbacks, an embedding score for commit and PR text, failure-report issues
