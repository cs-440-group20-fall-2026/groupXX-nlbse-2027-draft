# Error token presence: results

- value = share of rows containing the token at least once (presence, not total occurrences)
- 2,820 rows per column: `body` and `frontmatter` from `source_markdown_file_snapshot`, `lock` from `lock_file_snapshot.content`
- every version counted, so files with many versions weigh more
- whole-word, case-insensitive; a token covers its inflections (fix = fix, fixes, fixed, fixing)
- source: `data_pre_research.ipynb` cell 8 output, run on helena 2026-11-11, 2 min 35 s
- token definitions: `util/error_tokens.py`

## Top 10 per column

| Rank | body | | frontmatter | | lock | |
| ---: | --- | ---: | --- | ---: | --- | ---: |
| 1 | fix | 58.4% | timeout | 71.7% | error | 100.0% |
| 2 | fail | 50.1% | fail | 40.2% | timeout | 100.0% |
| 3 | error | 45.5% | fix | 28.9% | fail | 99.6% |
| 4 | bug | 42.4% | bug | 22.2% | fix | 98.5% |
| 5 | break | 26.1% | error | 16.4% | bug | 34.0% |
| 6 | problem | 18.2% | break | 13.3% | workaround | 29.0% |
| 7 | flaky | 15.6% | invalid | 2.9% | break | 20.6% |
| 8 | wrong | 13.5% | broken | 2.0% | invalid | 14.4% |
| 9 | broken | 12.9% | flaky | 1.7% | bugfix | 12.3% |
| 10 | workaround | 12.7% | TODO | 1.6% | does not work | 9.9% |

## By category

Sorted by `body` within each category.

### Failure

| Token | body | frontmatter | lock |
| --- | ---: | ---: | ---: |
| fail / failure | 50.1% | 40.2% | 99.6% |
| error | 45.5% | 16.4% | 100.0% |
| timeout / timed out | 9.5% | 71.7% | 100.0% |
| exception | 6.9% | 0.2% | 1.7% |
| crash | 2.9% | 0.1% | 0.1% |
| denied | 1.5% | 0.0% | 3.2% |
| unable to | 1.0% | 0.9% | 1.3% |
| does not / doesn't / didn't work | 0.9% | 0.0% | 9.9% |
| forbidden | 0.8% | 0.0% | 2.8% |
| not working | 0.4% | 0.0% | 0.0% |
| no longer works | 0.3% | 0.0% | 0.0% |
| unauthorized | 0.1% | 0.1% | 4.0% |

### Defect

| Token | body | frontmatter | lock |
| --- | ---: | ---: | ---: |
| bug / buggy | 42.4% | 22.2% | 34.0% |
| breaks / breaking | 26.1% | 13.3% | 20.6% |
| problem | 18.2% | 0.5% | 2.0% |
| flaky | 15.6% | 1.7% | 1.7% |
| wrong | 13.5% | 0.2% | 0.6% |
| broken | 12.9% | 2.0% | 2.0% |
| regression / regressed | 12.0% | 1.5% | 1.9% |
| incorrect | 8.4% | 0.0% | 0.4% |
| invalid | 3.5% | 2.9% | 14.4% |
| typo | 3.2% | 0.2% | 0.4% |
| mistake | 1.8% | 0.4% | 0.3% |
| known issue | 1.3% | 0.0% | 0.0% |

### Repair

| Token | body | frontmatter | lock |
| --- | ---: | ---: | ---: |
| fix | 58.4% | 28.9% | 98.5% |
| workaround | 12.7% | 0.1% | 29.0% |
| revert | 5.9% | 0.1% | 0.3% |
| corrected / correction | 2.7% | 0.3% | 0.7% |
| bugfix | 1.5% | 0.0% | 12.3% |
| hotfix | 0.6% | 0.0% | 0.0% |
| repair | 0.4% | 0.0% | 3.0% |
| work around | 0.1% | 0.0% | 1.8% |

### Marker

| Token | body | frontmatter | lock |
| --- | ---: | ---: | ---: |
| XXX | 1.5% | 0.1% | 0.5% |
| TODO | 1.1% | 1.6% | 0.8% |
| HACK | 0.5% | 0.3% | 0.3% |
| FIXME | 0.4% | 0.3% | 0.3% |

## Reading the numbers

- lock: error, timeout, fail, fix at 98.5 to 100% = present in essentially every lock file, so no discriminating power there
- frontmatter: timeout at 71.7% is far above everything else in that column
- body: fix, fail, error, bug each in 42 to 58% of rows
- markers are rare everywhere (at most 1.6%)
- phrases are rare in body and frontmatter (at most 1.3%); "does not work" reaches 9.9% in lock

## Saturated tokens in context

- question: what are the hits behind the 98.5 to 100% lock cells and the 71.7% frontmatter timeout cell?
- one row per line containing the token, trimmed to 60 characters either side of the first hit (`hit_context` in `util/error_tokens.py`)
- same line repeated across files = boilerplate; long tail of one-offs = written text
- source: `data_pre_research.ipynb` cell 10 output, run on helena
- lines below are verbatim, including where the 60-character window cuts them

### Hit counts

| Column | Token | Hit lines | Rows with a hit | Distinct lines | Hit lines per row |
| --- | --- | ---: | ---: | ---: | ---: |
| lock | error | 66,788 | 2,819 | 613 | 23.7 |
| lock | timeout | 9,144 | 2,819 | 47 | 3.2 |
| lock | fail | 17,957 | 2,809 | 835 | 6.4 |
| lock | fix | 7,466 | 2,777 | 527 | 2.7 |
| frontmatter | timeout | 2,098 | 2,023 | 32 | 1.0 |

- rows with a hit / 2,820 reproduces the presence table (2,819 → 100.0%, 2,809 → 99.6%, 2,777 → 98.5%, 2,023 → 71.7%)

### Ten most repeated hit lines

lock / error

```text
33420  continue-on-error: true
 3214  } catch (error) {
  984  const msg = 'ERR_SYSTEM: ❌ Unexpected error loading threat detection module: ' + (loadErr && loadErr.me
  984  core.error(msg);
  691  inference_access_error: ${{ steps.detect-inference-error.outputs.inference_access_error || 'false' }}
  691  - name: Detect inference access error
  691  id: detect-inference-error
  655  . If the branch is required and not available, exit with an error and ask the user to add it to the `fetch:` option of the `c
  571  agentic_engine_timeout: ${{ steps.detect-copilot-errors.outputs.agentic_engine_timeout || 'false' }}
  571  inference_access_error: ${{ steps.detect-copilot-errors.outputs.inference_access_error || 'false' }}
```

lock / timeout

```text
 3501  timeout-minutes: 20
 2910  timeout-minutes: 15
  758  timeout-minutes: 10
  597  timeout-minutes: 60
  343  timeout-minutes: 30
  324  timeout-minutes: 45
   93  timeout-minutes: 5
   62  statusText = "timed out";
   58  timeout-minutes: 90
   50  timeout-minutes: 120
```

lock / fail

```text
 2571  if awf command exists (it may not be installed if workflow failed before install step)
 1615  - name: Handle agent failure
 1093  - name: Handle Agent Failure
  984  core.setOutput('conclusion', 'failure');
  632  iled = process.env.DETECTION_AGENTIC_EXECUTION_OUTCOME === 'failure';
  543  echo "conclusion=failure" >> "$GITHUB_OUTPUT"
  378  # - Updates its own PRs when CI fails or merge conflicts arise
  342  ate space. If these limits are exceeded, the tool call will fail with a detailed error message indicating which constraint w
  326  ent.issue.number }}.\",\"runFailure\":\"Automated PR review failed for #${{ github.event.pull_request.number || github.event.i
  287  es, CI improvements, tooling\n- Updates its own PRs when CI fails or merge conflicts arise\n- Nudges stale PRs waiting for au
```

lock / fix

```text
 1419  # Fix permissions on firewall logs so they can be uploaded as art
 1271  # Fix permissions on firewall logs/audit dirs so they can be uplo
  373  # - Identifies issues that can be fixed and creates draft pull requests with fixes
  278  tors and onboard newcomers\n- Identifies issues that can be fixed and creates draft pull requests with fixes\n- Improves perf
  245  nst GITHUB_ISSUE_CLOSING_KEYWORDS = '(?:close|closes|closed|fix|fixes|fixed|resolve|resolves|resolved)';
  229  nst GITHUB_ISSUE_CLOSING_KEYWORDS = '(?:close|closes|closed|fix|fixes|fixed|resolve|resolves|resolved)';\n\n/**\n * GitHub
  164  vestigation and Comment',\n    3:  'Issue Investigation and Fix',\n    4:  'Engineering Investments',\n    5:  'Coding Impr
  145  ts to an existing PR, such as addressing review feedback or fixing issues. Changes must be committed locally before calling th
   91  tors and onboard newcomers\n- Identifies issues that can be fixed and creates draft pull requests with fixes\n- Studies the c
   91  3:  'Issue Investigation and Fix',
```

frontmatter / timeout

```text
  595  timeout-minutes: 60
  395  timeout-minutes: 15
  334  timeout-minutes: 30
  187  timeout-minutes: 10
  146  timeout-minutes: 20
  101  timeout-minutes: 45
   58  timeout-minutes: 90
   58  timeout-minutes: 5
   50  timeout-minutes: 120
   49  timeout-minutes: 35
```

### Random sample of hit lines

5 per check, `random_state=0`; number = row index in the text column.

lock / error

```text
  504  if (!branchName) throw new Error("GH_AW_ASSETS_BRANCH not set");
 1111  continue-on-error: true
  109  continue-on-error: true
 2086  error: `Line ${lineNum}: ${fieldName} must be one of: ${inputSche
 2154  0 links. Exceeding these limits will result in an immediate error with specific guidance. CONSTRAINTS: Maximum 1 comment(s) c
```

lock / timeout

```text
 1386  timeout-minutes: 20
 1549  timeout-minutes: 15
  531  timeout-minutes: 20
 1051  -health-cmd="redis-cli ping" --health-interval=10s --health-timeout=5s --health-retries=5
 2681  timeout-minutes: 20
```

lock / fail

```text
  279  group: "gh-aw-conclusion-ci-failure-scan"
  718  failed.push({ label: staleLabel, message: err.message });
  834  - if: failure()
  527  GH_AW_SETUP_WORKFLOW_NAME: "Failed Test Investigator"
 1251  - name: Handle agent failure
```

lock / fix

```text
  928  # Fix permissions on firewall logs so they can be uploaded as art
 2502  GH_AW_WORKFLOW_ID: "ci-failure-fix"
   20  GH_AW_WORKFLOW_ID: "fix-top-improvement"
 2469  # Fix permissions on firewall logs so they can be uploaded as art
 1932  # Fix permissions on firewall logs so they can be uploaded as art
```

frontmatter / timeout

```text
 1012  timeout-minutes: 60
 1374  timeout-minutes: 10
  707  timeout-minutes: 30
 2096  timeout-minutes: 30
   62  timeout-minutes: 60
```

### Reading the context

- lock / error: `continue-on-error: true` = 33,420 of 66,788 hit lines (50.0%); rest of the top 10 is compiled JS error handling and step names
- lock / timeout: `timeout-minutes: N` = 8,634 of 9,144 hit lines (94.4%) in the top 10 alone; only 47 distinct lines in total
- frontmatter / timeout: all top 10 are `timeout-minutes: N`, 1,973 of 2,098 hit lines (94.0%) = a config key, not an error report
- lock / fail: top lines are generated step names and scripts (`Handle agent failure`, `conclusion=failure`); most repeated line = 2,571 of 17,957 (14.3%)
- lock / fix: the two "Fix permissions on firewall logs" compiler comments = 2,690 of 7,466 hit lines (36.0%); also the issue-closing-keywords regex
- some lock hits are the workflow's own prompt text embedded in the lock file ("Updates its own PRs when CI fails...", "Identifies issues that can be fixed...")
- so the saturated cells are compiler boilerplate + config keys, consistent with the "lock files are machine-generated" guess in `notes.md`
- top 10 covers a small share of distinct lines for error / fail / fix (613 / 835 / 527 distinct), so the tail is unread
