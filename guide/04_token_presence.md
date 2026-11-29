# 4. Token presence

Sources: `research/error_token_results.md` (raw columns), `results/token_presence_d2c71d17.csv` (after the exclusions),
`notebooks/report_analysis.ipynb` (sections 2 to 4).

- value = share of the 2,820 versions whose text contains the token at least once, in %
- raw = all text, nothing excluded
- after = after the syntax rules (exclusion 1)
- compiler lines dropped = after both exclusions, lock files only
- prompt = `body`, config = `frontmatter`

## The five headline tokens, step by step

| Token | prompt raw | prompt after | config raw | config after | lock raw | lock after | lock, compiler lines dropped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| error | 45.5 | 44.7 | 16.4 | 14.1 | 100.0 | 90.5 | 18.4 |
| fail | 50.1 | 49.9 | 40.2 | 31.8 | 99.6 | 99.6 | 23.2 |
| timeout | 9.5 | 8.9 | 71.7 | 2.3 | 100.0 | 2.4 | 1.7 |
| bug | 42.4 | 42.1 | 22.2 | 22.2 | 34.0 | 31.1 | 19.5 |
| fix | 58.4 | 57.4 | 28.9 | 27.7 | 98.5 | 98.4 | 19.3 |

- syntax rules: fix "timeout" (71.7 → 2.3 in configs, 100.0 → 2.4 in lock files) and little else
- dropping compiler lines: removes most lock-file hits (error 90.5 → 18.4, fail 99.6 → 23.2, fix 98.4 → 19.3)
- prompts barely move: about half still contain "fail" and "fix"

## Top 10 per text, raw

| Rank | prompt | | config | | lock | |
| ---: | --- | ---: | --- | ---: | --- | ---: |
| 1 | fix | 58.4 | timeout | 71.7 | error | 100.0 |
| 2 | fail | 50.1 | fail | 40.2 | timeout | 100.0 |
| 3 | error | 45.5 | fix | 28.9 | fail | 99.6 |
| 4 | bug | 42.4 | bug | 22.2 | fix | 98.5 |
| 5 | break | 26.1 | error | 16.4 | bug | 34.0 |
| 6 | problem | 18.2 | break | 13.3 | workaround | 29.0 |
| 7 | flaky | 15.6 | invalid | 2.9 | break | 20.6 |
| 8 | wrong | 13.5 | broken | 2.0 | invalid | 14.4 |
| 9 | broken | 12.9 | flaky | 1.7 | bugfix | 12.3 |
| 10 | workaround | 12.7 | TODO | 1.6 | does not work | 9.9 |

## Behind the saturated raw cells

| Text | Token | Hit lines | Versions | Distinct lines | Most repeated line | Its share of hit lines |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| lock | error | 66,788 | 2,819 | 613 | `continue-on-error: true` | 50.0% |
| lock | timeout | 9,144 | 2,819 | 47 | `timeout-minutes: N` (top 10 lines) | 94.4% |
| lock | fail | 17,957 | 2,809 | 835 | `if awf command exists (... workflow failed before install step)` | 14.3% |
| lock | fix | 7,466 | 2,777 | 527 | two `# Fix permissions on firewall logs` comments | 36.0% |
| config | timeout | 2,098 | 2,023 | 32 | `timeout-minutes: N` (top 10 lines) | 94.0% |

- few distinct lines, repeated thousands of times = boilerplate
- check: 33,420 / 66,788 = 50.0%; 2,023 / 2,820 = 71.7%

## Lock files: how much the compiler-line threshold matters

Share of versions with the token, by where a line is dropped.

| Token | more than 2 repositories | more than 4 (used) | more than 10 | more than 20 |
| --- | ---: | ---: | ---: | ---: |
| error | 16.3 | 18.4 | 21.2 | 23.0 |
| fail | 20.2 | 23.2 | 25.4 | 35.0 |
| timeout | 1.7 | 1.7 | 2.4 | 2.4 |
| bug | 18.8 | 19.5 | 27.0 | 31.1 |
| fix | 18.2 | 19.3 | 22.6 | 31.2 |

- no natural threshold: the share keeps rising with it

## All 36, by category

Sorted by prompt presence after the syntax rules.

### Failure

| Token | prompt raw | prompt after | config raw | config after | lock raw | lock after | lock, compiler lines dropped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fail / failure | 50.1 | 49.9 | 40.2 | 31.8 | 99.6 | 99.6 | 23.2 |
| error | 45.5 | 44.7 | 16.4 | 14.1 | 100.0 | 90.5 | 18.4 |
| timeout / timed out | 9.5 | 8.9 | 71.7 | 2.3 | 100.0 | 2.4 | 1.7 |
| exception | 6.9 | 6.9 | 0.2 | 0.2 | 1.7 | 1.7 | 0.2 |
| crash | 2.9 | 2.9 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| denied | 1.5 | 1.4 | 0.0 | 0.0 | 3.2 | 3.2 | 1.6 |
| unable to | 1.0 | 1.0 | 0.9 | 0.9 | 1.3 | 1.3 | 1.3 |
| does not / doesn't / didn't work | 0.9 | 0.9 | 0.0 | 0.0 | 9.9 | 9.9 | 0.0 |
| forbidden | 0.8 | 0.8 | 0.0 | 0.0 | 2.8 | 2.8 | 0.1 |
| not working | 0.4 | 0.4 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| no longer works | 0.3 | 0.3 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| unauthorized | 0.1 | 0.1 | 0.1 | 0.1 | 4.0 | 4.0 | 0.2 |

### Defect

| Token | prompt raw | prompt after | config raw | config after | lock raw | lock after | lock, compiler lines dropped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bug / buggy | 42.4 | 42.1 | 22.2 | 22.2 | 34.0 | 31.1 | 19.5 |
| breaks / breaking | 26.1 | 25.4 | 13.3 | 13.3 | 20.6 | 20.6 | 3.9 |
| problem | 18.2 | 17.9 | 0.5 | 0.5 | 2.0 | 2.0 | 2.0 |
| flaky | 15.6 | 14.6 | 1.7 | 1.3 | 1.7 | 1.3 | 1.3 |
| wrong | 13.5 | 13.1 | 0.2 | 0.2 | 0.6 | 0.6 | 0.6 |
| broken | 12.9 | 12.9 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| regression / regressed | 12.0 | 11.8 | 1.5 | 1.5 | 1.9 | 1.8 | 1.8 |
| incorrect | 8.4 | 8.4 | 0.0 | 0.0 | 0.4 | 0.4 | 0.4 |
| invalid | 3.5 | 3.5 | 2.9 | 2.9 | 14.4 | 14.4 | 5.4 |
| typo | 3.2 | 3.2 | 0.2 | 0.2 | 0.4 | 0.4 | 0.4 |
| mistake | 1.8 | 1.8 | 0.4 | 0.1 | 0.3 | 0.1 | 0.1 |
| known issue | 1.3 | 1.3 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

### Repair

| Token | prompt raw | prompt after | config raw | config after | lock raw | lock after | lock, compiler lines dropped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fix | 58.4 | 57.4 | 28.9 | 27.7 | 98.5 | 98.4 | 19.3 |
| workaround | 12.7 | 12.7 | 0.1 | 0.1 | 29.0 | 29.0 | 2.0 |
| revert | 5.9 | 5.9 | 0.1 | 0.1 | 0.3 | 0.3 | 0.3 |
| corrected / correction | 2.7 | 2.7 | 0.3 | 0.3 | 0.7 | 0.7 | 0.7 |
| bugfix | 1.5 | 1.5 | 0.0 | 0.0 | 12.3 | 0.1 | 0.1 |
| hotfix | 0.6 | 0.5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| repair | 0.4 | 0.4 | 0.0 | 0.0 | 3.0 | 3.0 | 0.3 |
| work around | 0.1 | 0.1 | 0.0 | 0.0 | 1.8 | 1.8 | 0.0 |

### Marker

| Token | prompt raw | prompt after | config raw | config after | lock raw | lock after | lock, compiler lines dropped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| XXX | 1.5 | 1.0 | 0.1 | 0.1 | 0.5 | 0.5 | 0.5 |
| TODO | 1.1 | 0.6 | 1.6 | 1.2 | 0.8 | 0.5 | 0.5 |
| HACK | 0.5 | 0.3 | 0.3 | 0.1 | 0.3 | 0.1 | 0.1 |
| FIXME | 0.4 | 0.2 | 0.3 | 0.1 | 0.3 | 0.1 | 0.1 |

## Reading the numbers

- prompts: fix, fail, error, bug each in 42% to 57% of versions, exclusions or not
- configs: fail (31.8), fix (27.7), bug (22.2), error (14.1) and breaks (13.3) after the syntax rules; every other token is under 3%
- lock files: after both exclusions the top is fail (23.2), bug (19.5), fix (19.3), error (18.4), close to the config values
- markers and phrases are rare in prompts and configs (at most 1.6% raw, 1.3% after); in lock files "does not work" is at 9.9% until compiler lines are dropped, then 0.0%
- "bugfix" in lock files: 12.3% → 0.1% with the syntax rules alone

## Caveats

- the raw columns were run on 2026-11-11, the after columns later; the vocabulary is the same 36 entries, but the two were not produced in one run
- raw and after differ by rounding-size amounts for most tokens; only the large drops are findings
