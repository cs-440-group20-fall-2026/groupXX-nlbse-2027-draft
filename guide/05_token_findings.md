# 5. What the token analysis showed

Sources: `notebooks/report_analysis.ipynb` (sections 4 and 8), `research/error_token_results.md`,
`research/annotation_log.md`, `results/boilerplate_candidates.csv`.

## Finding

- error tokens in a workflow file say what the workflow is *about*, not whether it went wrong
- so tokens are not used as error signals; the signal comes from outside the file ([02_github_data.md](02_github_data.md))
- tokens stay useful as a description of a workflow's topic

## What the hits are

| Kind of hit | Where | Example |
| --- | --- | --- |
| config key | config, lock | `timeout-minutes: 60` |
| compiler boilerplate | lock | `continue-on-error: true`, `- name: Handle agent failure` |
| generated comment | lock | `# Fix permissions on firewall logs so they can be uploaded` |
| error handling in an embedded script | lock | `} catch (error) {`, `core.setOutput('conclusion', 'failure');` |
| workflow name or id | lock | `GH_AW_WORKFLOW_ID: "ci-failure-fix"` |
| instruction to the agent | prompt | `If you accidentally modified a test file, revert those changes.` |
| the workflow's task | prompt | `Review issues labelled bug, help wanted, or good first issue` |
| an author explaining a real problem | prompt | a handful of lines among hundreds |

- the first five are removed, mostly, by the two exclusions
- the prompt kinds cannot be removed by a rule: they are ordinary sentences
- inflation: one template sentence is counted once for every version of every copy of the file

## Manual spot-check of prompt hits

| Token | Snippet | Real issue? |
| --- | --- | --- |
| bug | `Review issues labelled bug, help wanted, or good first issue` | no: triage instruction |
| bug | `bugs -> investigate the code and suggest a root cause or workaround` | no: workflow rule |
| flaky | `<!-- flaky-test-id: <testName> -->` | maybe: tracking marker |
| flaky | `Stabilize unreliable tests` | maybe: goal description |
| workaround | `#234 (similar problem in different area), #567 (potential workaround)` | maybe: example reference |
| revert | `If you accidentally modified a test file, revert those changes.` | no: guardrail |

- 6 lines checked: 3 no, 3 maybe, 0 yes

## Do tokens on added lines agree with the error signals?

Tokens counted only on the lines an edit *added*, for edits with and without one of the seven signals.

| Token on an added line | Edits with a signal | Edits without | Difference |
| --- | ---: | ---: | ---: |
| repair | 13.5% | 9.8% | 3.8 pts |
| failure | 18.4% | 10.2% | 8.2 pts |
| defect | 12.4% | 9.0% | 3.4 pts |

- if tokens marked repairs, they would be far more common on edits that carry a signal
- the differences are small, so tokens stay out of the signal set

## Limits of this analysis

- the spot-check is 6 lines; the tail of distinct lock-file lines (613 for error, 835 for fail, 527 for fix) is unread
- the compiler-line threshold (4 repositories) is a choice with no natural value
- presence ignores how often a token occurs within a version
- the syntax rules are built from the token list and were audited by their most common blanked spans, not line by line
