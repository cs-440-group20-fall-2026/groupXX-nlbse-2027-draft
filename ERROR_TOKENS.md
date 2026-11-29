# Error-analysis tokens

Every word list, phrase list and regex the project uses to read an error out of text or run data,
by the code file that defines it. Companion to `CONTENTS.md`.

- written by hand from the code on 2026-11-28; the code is the source of truth, line numbers are from that date
- all matching is whole-word and case-insensitive unless a row says otherwise
- only two files define vocabularies: `util/error_tokens.py` and `util/preprocess.py`; `util/run_sequences.py` adds a run-outcome map

## 1. Overview: which file uses which tokens

| File | Vocabulary | Lines | Matched against | Produces |
| --- | --- | --- | --- | --- |
| `util/error_tokens.py` | `ERROR_TOKENS`: 30 tokens in 4 categories | 31-74 | prompt body, frontmatter, lock file of each version | token presence tables (report Tables I, II) |
| `util/error_tokens.py` | `ERROR_PHRASES`: 6 phrases in 3 categories | 76-89 | same | same |
| `util/error_tokens.py` | `CODE_CONTEXT`: 6 noise shapes, blanked before any match | 98-111 | same | exclusion of config / code syntax |
| `util/preprocess.py` | the four category patterns, imported | 28, 115-118 | added and removed lines of an edit (body + frontmatter) | `<category>_added`, `<category>_removed` |
| `util/preprocess.py` | repair, failure, defect categories, imported | 195-199 | commit first line + PR title | `msg_repair` (weak label) |
| `util/preprocess.py` | failure, defect categories, imported | 248-251 | review comments by people on the workflow file | `add_review_problem` |
| `util/preprocess.py` | `REPAIR_VERB`, `REVERT_VERB` | 335-344 | commit first line, PR title | `sig_fix_lead`, `sig_fix_mention`, `sig_revert` |
| `util/preprocess.py` | `FIX_BRANCH`, `REVERT_BRANCH` | 61, 344 | PR head branch name | `sig_fix_branch`, `sig_revert` |
| `util/preprocess.py` | `MAINTENANCE` | 55-59 | commit first line + PR title | `msg_maintenance` (discounts the score) |
| `util/preprocess.py` | `FAILED`, `RAN` | 65-66 | run and check-run conclusions | `sig_run_failed`, CI counts |
| `util/preprocess.py` | `FAIL_STAGE_OF_JOB`, `STATE_STAGES` | 646-657 | name of the first failing job | `own_fail_stage`, `bad_observed` |
| `util/preprocess.py` | `EVENT_KEYS` | 40-51 | changed frontmatter keys | `event_<name>` flags |
| `util/preprocess.py` | `GUARDRAIL`, `EMPHASIS`, `BODY_CUE`, `CORRECTIVE_LEAD`, `CORRECTIVE_ANY`, `BUG_LABEL` | 445-464 | prompt lines, commit body, headline, PR labels | `add_*` signals (measured, not in the score) |
| `util/run_sequences.py` | `STATE_OF` | 40-46 | workflow-run conclusions | S / F / C run states |

Files that use the vocabularies without defining any:

| File | Uses |
| --- | --- |
| `notebooks/report_analysis.ipynb` | `util/error_tokens.py`, `util/preprocess.py` |
| `notebooks/data_pre_research.ipynb` | `util/error_tokens.py` |
| `notebooks/01_boilerplate_audit.ipynb` | `util/error_tokens.py` |
| `notebooks/repair_score.ipynb`, `notebooks/03_error_signals_bad_state.ipynb` | signals from `util/preprocess.py` |
| `notebooks/02_run_markov_early_stop.ipynb` | `util/run_sequences.py` |

No error vocabulary in: `util/features.py`, `util/github_fetch.py`, `util/github_fetch_og.py`, `util/workflow_runs_fetch.py`, `util/ghaw_data.py`, `util/download_data.py`.

## 2. `util/error_tokens.py`

### 2.1 `ERROR_TOKENS` (lines 31-74): 30 tokens

| Category | Meaning | Token (regex fragment) | Matches |
| --- | --- | --- | --- |
| failure | something went wrong at run time | `errors?` | error, errors |
| failure | | `fail(?:s\|ed\|ing\|ures?)?` | fail, fails, failed, failing, failure, failures |
| failure | | `crash(?:es\|ed\|ing)?` | crash, crashes, crashed, crashing |
| failure | | `exceptions?` | exception, exceptions |
| failure | | `time(?:d\|s)?[\s-]?outs?` | timeout, timeouts, time out, timed out, time-out, times out |
| failure | | `denied` | denied |
| failure | | `forbidden` | forbidden |
| failure | | `unauthori[sz]ed` | unauthorized, unauthorised |
| defect | something is wrong with the thing itself | `bug(?:s\|gy)?` | bug, bugs, buggy |
| defect | | `broken` | broken |
| defect | | `break(?:s\|ing)` | breaks, breaking (not bare "break") |
| defect | | `wrong(?:ly)?` | wrong, wrongly |
| defect | | `incorrect(?:ly)?` | incorrect, incorrectly |
| defect | | `invalid` | invalid |
| defect | | `mistakes?` | mistake, mistakes |
| defect | | `typos?` | typo, typos |
| defect | | `regress(?:ion\|ions\|ed)` | regression, regressions, regressed |
| defect | | `flaky` | flaky |
| defect | | `problems?` | problem, problems |
| repair | somebody dealt with it | `fix(?:es\|ed\|ing)?` | fix, fixes, fixed, fixing |
| repair | | `hotfix(?:es)?` | hotfix, hotfixes |
| repair | | `bugfix(?:es)?` | bugfix, bugfixes |
| repair | | `repair(?:s\|ed\|ing)?` | repair, repairs, repaired, repairing |
| repair | | `correct(?:ed\|ion\|ions)` | corrected, correction, corrections (not bare "correct") |
| repair | | `revert(?:s\|ed\|ing)?` | revert, reverts, reverted, reverting |
| repair | | `workarounds?` | workaround, workarounds |
| marker | code-comment markers | `TODO` | todo |
| marker | | `FIXME` | fixme |
| marker | | `XXX` | xxx |
| marker | | `HACK` | hack |

### 2.2 `ERROR_PHRASES` (lines 76-89): 6 phrases

| Category | Phrase (regex fragment) | Matches |
| --- | --- | --- |
| failure | `(?:does\|did\|do)(?:\s+not\|n['’]?t)\s+work` | does not work, didn't work, dont work |
| failure | `not\s+working` | not working |
| failure | `no\s+longer\s+work(?:s\|ing)?` | no longer work, no longer works, no longer working |
| failure | `unable\s+to` | unable to |
| defect | `known\s+issues?` | known issue, known issues |
| repair | `work(?:s\|ed\|ing)?\s+around` | work around, works around, worked around, working around |

Count per category, tokens + phrases:

| Category | Tokens | Phrases | Total |
| --- | --- | --- | --- |
| failure | 8 | 4 | 12 |
| defect | 11 | 1 | 12 |
| repair | 7 | 1 | 8 |
| marker | 4 | 0 | 4 |
| all | 30 | 6 | 36 |

- phrases are tried before tokens (line 142), so "does not work" is one hit
- deliberately left out as everyday GH-AW vocabulary (lines 6-8): issue, check, patch, resolve, missing, bare "correct"

### 2.3 `CODE_CONTEXT` (lines 98-111): noise shapes blanked before matching

Built from the 30 tokens (phrases are not included), so a new token is covered automatically. Only the span is blanked, not the line.

| Rule | Shape | Example blanked |
| --- | --- | --- |
| `compound_left` | token joined to a word on its left by `-`, `_` or `.` | `continue-on-error`, `core.error` |
| `compound_right` | token joined to a word on its right | `timeout-minutes`, `error.message` |
| `call` | token directly followed by `(` | `failure()`, `Error(` |
| `literal` | token alone inside quotes | `'failure'`, `"timed out"` |
| `assigned` | token directly after `=` | `conclusion=failure` |
| `catch` | a catch clause | `catch (error)`, `catch (err)` |

- separate, optional filter for generated files: `drop_common_lines()` (line 259) drops whole lines found in more than 4 repositories

## 3. `util/preprocess.py`

### 3.1 Tokens imported from `util/error_tokens.py`

| Where | Categories used | Text | Output |
| --- | --- | --- | --- |
| `category_counts()`, lines 115-118, called at 142-143 | failure, defect, repair, marker | added / removed lines of the body and frontmatter | `failure_added` ... `marker_removed` |
| `attach_commits()`, lines 195-199 | repair, failure, defect | commit first line + PR title | `msg_repair` |
| lines 248-251 | failure, defect | review comments on the file, bots excluded | `pr_file_problem_comments`, then `add_review_problem` (line 544) |

- noise spans are blanked first in all three

### 3.2 Repair and revert verbs: the stated signals of the repair score

| Name | Line | Pattern | Matches |
| --- | --- | --- | --- |
| `REPAIR_VERB` | 335-338 | `fix(?:es\|ed\|ing\|up)?` | fix, fixes, fixed, fixing, fixup |
| | | `hotfix(?:es)?` | hotfix, hotfixes |
| | | `bugfix(?:es)?` | bugfix, bugfixes |
| | | `repair(?:s\|ed\|ing)?` | repair, repairs, repaired, repairing |
| | | `correct(?:s\|ed\|ing)?` | correct, corrects, corrected, correcting |
| | | `work(?:s\|ed\|ing)?\s+around` | work around, works around, worked around, working around |
| | | `workarounds?` | workaround, workarounds |
| `REVERT_VERB` | 339 | `revert(?:s\|ed\|ing)?` | revert, reverts, reverted, reverting |
| `FIX_BRANCH` | 61 | branch segment starting with `fix`, `bugfix`, `hotfix`, `bug` or `revert`, then `/`, `_` or `-` | `fix/x`, `copilot/fix-x`, `dev/bug_x` |
| `REVERT_BRANCH` | 344 | branch segment starting with `revert`, then `/`, `_` or `-` | `revert/x` |

| Signal | Weight | Fires when | Lines |
| --- | --- | --- | --- |
| `sig_revert` | 0.9 | headline type or first word is a revert verb, or the branch is a revert branch | 342, 344, 421 |
| `sig_fix_lead` | 0.6 | headline type or first word is a repair verb | 341, 423 |
| `sig_fix_branch` | 0.5 | `FIX_BRANCH` hits and it is not a revert branch | 424 |
| `sig_fix_mention` | 0.2 | a repair verb later in the headline, and `sig_fix_lead` did not fire | 343, 427 |

- headline = commit first line or PR title, after a leading `[tag]` / `- ` and a conventional-commit type (`fix(ci):`) are read off (lines 331-332)
- a verb that starts a name is not a hit: `fix-test-failures`, `fix_review.md` (line 340)
- differs from `util/error_tokens.py`: verbs only, the failure / defect nouns are left out on purpose (lines 333-334); adds `fixup`, `corrects`, `correcting` and bare `correct`; drops `correction(s)`

### 3.3 Maintenance wording (discounts the score)

| Name | Line | Matches |
| --- | --- | --- |
| `MAINTENANCE` | 55-59 | `gh aw update` / `upgrade` / `compile`, recompile(d/s), bump(s/ed), upgrade(d/s), `update ... to latest / version / lock`, dependabot, renovate |

### 3.4 Run outcomes

| Name | Line | Values | Use |
| --- | --- | --- | --- |
| `FAILED` | 65 | `failure`, `timed_out`, `startup_failure` | a run or check run counts as failed |
| `RAN` | 66 | `FAILED` + `success` | a run counts as having run; skipped, cancelled, neutral, action_required say nothing |
| `FAIL_STAGE_OF_JOB` | 646-653 | `pre_activation`, `activation` → gate; `agent` → agent; `detection`, `safe_outputs`, `conclusion` → outputs; any other job → infra | stage of the first failing job |
| `STATE_STAGES` | 657 | gate, agent, outputs, unknown | stages that count as a bad state (infra does not) |

### 3.5 Frontmatter key groups, `EVENT_KEYS` (lines 40-51)

| Event | Keys |
| --- | --- |
| timeout | `timeout-minutes`, `timeout_minutes`, `timeout`, `stop-after`, `max-turns` |
| model | `model`, `engine` |
| source_bump | `source`, `version` |
| permissions | `permissions`, `copilot-requests`, `contents`, `issues`, `pull-requests`, `actions`, `roles`, `github-token`, `min-integrity`, `id-token`, `discussions` |
| trigger | `on`, `schedule`, `cron`, `workflow_dispatch`, `if`, `skip-bots`, `types`, `branches`, `paths` |
| reporting | `report-failure-as-issue`, `report-as-issue`, `noop`, `missing-tool`, `missing-data` |
| tools | `tools`, `mcp-servers`, `safe-outputs`, `network`, `allowed`, `toolsets`, `bash`, `uses` |

- `source_bump` also marks an edit as maintenance (line 429)

### 3.6 Additional signals (lines 445-464): measured, not part of the repair score

| Name | Line | Text | Words | Signal |
| --- | --- | --- | --- | --- |
| `GUARDRAIL` | 445-448 | prompt lines added vs. removed | do not, don't, never, must not, mustn't, should not, shouldn't, under no circumstances, not allowed, prohibited | `add_guardrail` |
| `EMPHASIS` | 449 | same; upper case only | IMPORTANT, CRITICAL, WARNING, NEVER, MUST NOT, DO NOT | `add_guardrail` |
| `BODY_CUE` | 451-455 | commit message below the first line | was / were / is / are / kept / keeps failing, fail(s/ed) with / because / when / due, caused, causes, causing, due to, because, broke, didn't work, did not work, doesn't work, does not work, no longer, root cause, regression | `add_body_cue` |
| `CORRECTIVE_LEAD` | 457-462 | first word of the headline | disable, stop, prevent, increase, raise, reduce, lower, extend, harden, guard, restrict, tighten, address (with inflections) | `add_corrective` |
| `CORRECTIVE_ANY` | 463 | anywhere in the headline | to avoid, to prevent, avoid(s/ed/ing), prevent(s/ed/ing), instead of | `add_corrective` |
| `BUG_LABEL` | 464 | PR labels | bug, bugfix, regression, defect, incident, hotfix | `add_bug_label` |

## 4. `util/run_sequences.py`

`STATE_OF` (lines 40-46): workflow-run conclusion to run state.

| Conclusion | State |
| --- | --- |
| `success` | S |
| `failure` | F |
| `startup_failure` | F |
| `timed_out` | F |
| `cancelled` | C |

- any other conclusion (skipped, neutral, action_required) is dropped from the sequence
- same failure set as `FAILED` in `util/preprocess.py`, defined separately; here `cancelled` is kept as its own state
