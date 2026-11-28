# Error signals and bad states

Part 2 of the project: which error signals we use, what we have to be careful about, and what a "bad state" is.
Numbers from `notebooks/03_error_signals_bad_state.ipynb` (run 2026-11-27); the signal definitions and the keyword
analysis behind them are in `notebooks/report_analysis.ipynb`. Code: `util/preprocess.py`.

## 1. The error signals

Error keywords in the workflow files are not signals: they describe what a workflow is about (RQ1, `report_analysis.ipynb` sections 2 to 4).
The signals come from outside the files, from the commit, the pull request and the runs.

| Family | Signal | Weight | Edits | Commits |
| --- | --- | ---: | ---: | ---: |
| stated | `sig_revert`: headline starts with Revert, or a revert branch | 0.9 | 40 | 9 |
| stated | `sig_fix_lead`: commit type or first word is a repair verb | 0.6 | 507 | 369 |
| stated | `sig_fix_branch`: a branch segment starts with fix / bugfix / hotfix / bug | 0.5 | 380 | 277 |
| stated | `sig_fix_mention`: a repair verb later in the headline | 0.2 | 90 | 67 |
| reviewed | `sig_file_comment`: a person commented on the workflow file | 0.5 | 145 | 135 |
| reviewed | `sig_changes_requested`: a review asked for changes | 0.3 | 22 | 17 |
| observed | `sig_run_failed`: the workflow's own compiled file failed on the commit | 0.8 | 215 | 206 |

2,216 edits in 406 workflow files; 968 edits fire at least one signal. Weights are guesses until a hand-labelled
sample sets them (`results/bad_state_annotation_sample.csv`, section 4). 13 more signals are measured but not used yet (`pp.ADDITIONAL_SIGNALS`).

## 2. Special considerations

| # | Consideration | Evidence | What we do |
| --- | --- | --- | --- |
| 1 | **Stated and observed signals describe different versions.** A fix is about the version before it; a failed run is about the version after the edit | a stated repair follows a failed run 39.2% of the time (27.7% for other edits), but its own run fails *less* often (27.2% vs 32.2%). 34 of 40 reverts quote the edit they undo, always the one just before | the bad-state label shifts stated signals back one edit. The repair score stays as a measure of repair activity, not of a broken version |
| 2 | **A failed run is not always the workflow's error** | of 215 failing edits: 101 agent, 60 gate (pre_activation / activation), 32 outputs (detection / safe_outputs), 12 infra only (e.g. `push_repo_memory`), 10 unknown. Infra failures are never followed by a stated repair (0 of 12); the other stages are, 31–37% of the time vs 26% after a passing run | infra-only failures do not count as a bad state; stage is kept (`own_fail_stage`) |
| 3 | **One failure among many runs sets the flag** | runs per failing edit: median 2, max 125 (scheduled runs pile up on a long-lived commit); 144 of 215 fail on every run, 18 on 20% or fewer | `own_fail_share` kept so part 3 can require a minimum share |
| 4 | **Failures are seen after merge** | failed own runs are mostly `schedule` (268) and `workflow_dispatch` (132); `pull_request` 4 | a run failure is a post-merge outcome of the version on the default branch |
| 5 | **No run recorded ≠ run passed** | 32% of edits have an own run; none before 2026-01 | versions with no run and no next edit are `observable = False` and left out, not counted as good |
| 6 | **One commit, many edits** | 250 commits touch several workflow files and hold 885 edits (40%); the largest touches 15 | report counts per commit as well as per edit |
| 7 | **Stated signals measure team style** | share of edits with a fix headline per repository (20+ edits): 0% to 76%, median 17%; top 5 repositories hold 24% of edits | split train / test by repository in part 3 |
| 8 | **Copies across repositories** | 174 of 604 workflow files start with a prompt identical to a file in another repository (24 templates) | `template_group` saved with the labels; keep a template on one side of a split |
| 9 | **PR and non-PR edits see different signals** | direct pushes: no review signals, stated 18% vs 39%, but an own run recorded more often (43% vs 27%) | report results for both groups; families complement each other |
| 10 | **Agent-written commits describe themselves** | bot-authored commits (mostly the Copilot coding agent) lead with `fix` 42% of the time vs 21% for people, and fail their own run more often (46% vs 30%) | report bot and human authors separately |
| 11 | **Bots typed as users** | `pulumi-bot` (45) and `MauiBot` (42) comments are typed `User` by GitHub | add a login-based bot filter before the reviewed family gets more weight |
| 12 | **Errors caused by the tool** | maintenance edits fail their own run 37.6% of the time and upstream-wave edits 44.5% (all edits: 30.5%), but authors call them repairs only 11% of the time | failures count whatever caused them; `maintenance` / `add_upstream_wave` / `add_after_compiler_bump` kept to split "own error" from "broken by the tool" |
| 13 | **The maintenance discount hides those failures** | the repair score multiplies everything, including `sig_run_failed`, by 0.2 on maintenance edits: their mean score is 0.04 | recommended: apply the discount to stated and reviewed signals only (not changed yet; it would change `pairs_scored.parquet`) |
| 14 | **Exposure: long histories look worse** | a file is ever bad 3% of the time with one edit, 93% with 8+; the share of bad versions per file is flatter (3%, 23%, 32%, 32%) | predict per version or per unit of time, not "is this workflow ever bad" |

## 3. The bad-state label

A version of a workflow file is live from the edit that creates it until the next edit. It is **bad** when

- `bad_observed`: its own compiled workflow failed when it ran on that commit, at the gate, agent or output stage, or
- `bad_stated`: the next edit of the file is a stated repair (revert, fix headline or fix branch, in scope).

`observable` says a label could have fired (a run was recorded, or there is a next edit). The reviewed family is not used
(a review is about the change before it is merged), nor `sig_fix_mention` (mostly workflow names). The label looks at the next
edit, so it is a prediction target and never a model input. Code: `pp.run_failure_detail`, `pp.bad_state_labels`.
Output: `results/bad_state_labels.csv` (ids and labels, no text).

| | Versions | Share of observable |
| --- | ---: | ---: |
| `bad_observed` | 203 | 10.5% |
| `bad_stated` | 493 | 25.6% |
| `bad_state` | 635 | 33.0% |
| observable | 1,927 of 2,216 | |

- the sources agree on 61 versions; 142 are observed only, 432 stated only. After a failed run the next edit is a stated repair 35.3% of the time, after a passing run 25.6%: related, but neither is a ground truth on its own
- bad states persist: the next version is bad 46.5% of the time after a bad version, 24.9% after a good one
- bad versions are short-lived: median 0.93 days to the next edit, against 2.85 for good versions
- 30 of 406 workflow files end on a version observed failing (the "unresolved end" track of RQ3)

### 3.1 With the run history (`notebooks/04_workflow_run_history.ipynb`)

Every run of every compiled workflow, not only the runs on the edit's commit, fetched into `data/repo_github_activity/workflow_runs/`
(`python -m util.workflow_runs_fetch`). Runs on the default branch are tied to the version that was live: by commit when they ran on it,
otherwise the latest version that had landed (merged) before the run started. On the 6,621 runs where both apply, the time rule picks the
same version 99.6% of the time. Skipped runs (most of them: the trigger fired but the workflow's condition stopped it) are not counted.

- versions with run evidence: 32% before, 61% with live runs
- `bad_live`: at least half of the version's live runs failed (`pp.LIVE_FAIL_SHARE`); 304 versions, 141 of them not bad before
- live failures agree with both earlier sources: the next edit is a stated repair 33.2% of the time after a mostly failing version, 24.5% after a mostly passing one; the version's own run failed on its commit 84.1% vs 13.2%
- `bad_state_live = bad_state | bad_live`: 776 versions, 37.4% of 2,077 observable (`observable_live`)
- persistence holds: the next version is bad 48.9% of the time after a bad version, 28.6% after a good one
- 72 of 406 workflow files end on a version that mostly failed while live (30 from runs on the commit only)
- one repository (`Azure/azure-sdk-for-net`, 2 files) is still being fetched; rerunning the fetch adds it

## 4. What it means for part 3

- the target is `bad_state` per version, on observable versions only; `bad_state_live` / `observable_live` is the version with the run history (more labelled versions; compare both)
- features must exist when the version is created: the edit itself, the file's past labels and past error rate, the agent spec and prompt features. Nothing from the next edit
- split by repository (and keep a `template_group` on one side); report PR / non-PR and bot / human separately
- persistence (46.5% vs 24.9%) is the baseline a model has to beat: "the last version was bad" is already a strong predictor
- before the weights are trusted, label `results/bad_state_annotation_sample.csv` (60 versions, 15 per stratum: both sources, observed only, stated only, neither). It measures how often each label is right and gives precision-based weights

## 5. Limits

- the stated label depends on wording: an unlabelled repair is missed, and a team that writes `fix:` for everything fires often
- `bad_stated` cannot fire on the last version of a file, so recent versions are under-labelled (right censoring)
- the run evidence on the edit's commit covers a third of edits, with the run history 61%; almost none before 2026-01
- one person's "fix" may repair something older than the version just before it; the label blames the version that was live when it was fixed
