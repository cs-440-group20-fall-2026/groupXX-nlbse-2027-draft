# 3. The error tokens

Sources: `util/error_tokens.py`, `notebooks/report_analysis.ipynb` (sections 2 and 3). Every regex: `../ERROR_TOKENS.md`.

- idea: a workflow that had problems will mention them
- 30 tokens + 6 phrases in 4 categories
- matched as whole words, ignoring case; a token covers its inflections (fail = fail, fails, failed, failing, failure, failures)

## The vocabulary

| Category | Means | Tokens | Phrases |
| --- | --- | --- | --- |
| failure | something went wrong at run time | error, fail, crash, exception, timeout / timed out, denied, forbidden, unauthorized | does not work, not working, no longer works, unable to |
| defect | something is wrong with the thing itself | bug, broken, breaks / breaking, wrong, incorrect, invalid, mistake, typo, regression, flaky, problem | known issue |
| repair | somebody dealt with it | fix, hotfix, bugfix, repair, corrected / correction, revert, workaround | work around |
| marker | code-comment markers | TODO, FIXME, XXX, HACK | |

| Category | Tokens | Phrases | Total |
| --- | ---: | ---: | ---: |
| failure | 8 | 4 | 12 |
| defect | 11 | 1 | 12 |
| repair | 7 | 1 | 8 |
| marker | 4 | 0 | 4 |
| all | 30 | 6 | 36 |

- left out as everyday words in these prompts: issue, check, patch, resolve, missing, bare "correct"

## What is measured: presence

    presence(token, text) = (versions whose text contains the token at least once) / 2,820

- presence, not occurrences: a version with one hit and a version with fifty count the same
- one value per token per text (prompt, config, lock)
- every version counts, so a file with many versions weighs more
- check: "error" hits 2,819 lock files, 2,819 / 2,820 = 100.0%

## Exclusion 1: syntax rules

A token is not counted when it is part of config or code syntax. Only the matched span is blanked, so
`timeout-minutes: 5  # raised after a timeout` still counts its second "timeout".

| Rule | Skipped when the token is | Example |
| --- | --- | --- |
| compound | joined to another word by `-`, `_` or `.` | `continue-on-error`, `timeout-minutes`, `core.error` |
| call | directly followed by `(` | `failure()` |
| literal | alone inside quotes | `'failure'` |
| assigned | directly after `=` | `conclusion=failure` |
| catch | in a catch clause | `catch (error)` |

- applied to all three texts, before any token is matched

## Exclusion 2: compiler lines in lock files

- lock files are generated: a compiler line appears in nearly every repository, a hand-written line in one or a few
- rule: drop a lock-file line that occurs, verbatim, in more than 4 repositories
- lock files only; prompts and configs are kept whole
- keeps 17.7% of lock-file characters
- the threshold is a choice, see the sweep in [04_token_presence.md](04_token_presence.md)

## Where the tokens are used afterwards

| Use | Categories | Text |
| --- | --- | --- |
| hits on the lines an edit added or removed | all four | prompt + config |
| weak label `msg_repair` | repair, failure, defect | commit first line + PR title |
| `add_review_problem` | failure, defect | review comments by people |

- none of these is part of the repair score; the score uses the repair and revert verbs in commit headlines and branch names instead
