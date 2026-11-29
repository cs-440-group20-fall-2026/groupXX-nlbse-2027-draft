# Manual Spot-Check Log

Quick audit of sampled lines to separate actual failure/repair clues from config, boilerplate, or general prompt instructions

| # | Section | Token | Snippet | Looks Like Real Issue? | Notes |
| --- | --- | --- | --- | --- | --- |
| 1 | body | bug | `Review issues labelled bug, help wanted, or good first issue` | no | General triage instruction |
| 2 | body | bug | `bugs -> investigate the code and suggest a root cause or workaround` | no | Workflow rule/instruction |
| 3 | body | flaky | `<!-- flaky-test-id: <testName> -->` | maybe | Tracking marker for flaky test workflow |
| 4 | body | flaky | `Stabilize unreliable tests` | maybe | Goal description rather than active failure |
| 5 | body | workaround | `#234 (similar problem in different area), #567 (potential workaround)` | maybe | References a problem/workaround example |
| 6 | body | revert | `If you accidentally modified a test file, revert those changes.` | no | Guardrail instruction on edits |
