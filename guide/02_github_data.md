# 2. Data added from GitHub

Sources: `research/notes.md` (section 2), `notebooks/report_analysis.ipynb` (section 5).

- why: GHAW-H has no outcome, so the outcome is read from what happened around each commit
- key: every (repository, commit SHA) pair behind a version
- source: the GitHub REST API

## The four fetches

| Fetch | Result | Folder under `data/repo_github_activity/` |
| --- | --- | --- |
| commits and their pull requests | 2,001 commits in 261 repositories; 1,409 in a PR | `commits/` |
| PR comments and reviews | 9,618 comments on 1,167 PRs; about half from bots | `conversations/` |
| check runs and workflow runs on those commits | 274,384 rows; the workflow's own run failed on 215 edits | `runs/` |
| run history: every run of every workflow file | 673,814 runs of 340 workflow files in 257 repositories | `workflow_runs/` |

- one CSV per repository, in git: nothing has to be fetched again
- one repository no longer exists on GitHub (9 commits)
- a workflow's *own* run = a run of that file's compiled `.lock.yml`

## Coverage per edit

| Edits with | Count | Share of 2,216 |
| --- | ---: | ---: |
| commit message fetched | 2,198 | 99.2% |
| a pull request | 1,560 | 70.4% |
| a PR comment from a person | 1,041 | 47.0% |
| runs fetched for the commit | 2,198 | 99.2% |
| the workflow's own run recorded on the commit | 704 | 31.8% |

- no single source covers every edit, so signals from all three are used
- 29.6% of edits are outside pull requests and cannot fire branch or review signals
- almost no runs before 2026-01
- with the run history, 62.5% of versions have a run while live (31.8% on the edit's own commit)

## What it gives: seven error signals

| Family | Signal | Weight | Edits |
| --- | --- | ---: | ---: |
| stated | revert headline or branch | 0.9 | 40 |
| stated | repair verb leads the headline | 0.6 | 507 |
| stated | fix / bugfix / hotfix branch | 0.5 | 380 |
| stated | repair verb later in headline | 0.2 | 90 |
| reviewed | person commented on the file | 0.5 | 145 |
| reviewed | changes requested | 0.3 | 22 |
| observed | own compiled workflow failed | 0.8 | 215 |

- 968 of 2,216 edits fire at least one; 126 fire two or more families
- weights are initial guesses
- patterns behind the stated signals: `../ERROR_TOKENS.md`, section 3.2

## Refetching (not needed)

- `GITHUB_TOKEN=... python -m util.github_fetch {commits|conversations|runs}`: about 75 minutes each
- `python -m util.workflow_runs_fetch`: several hours (two repositories hold 278,230 and 215,534 runs)
- both skip what is already on disk
