# Repair score and error rate notes

How the error signals become one number per edit and one rate per workflow file. The signals themselves are described in `research/notes.md` and `notebooks/report_analysis.ipynb`.

- code: `repair_score` and `error_rate` in `util/preprocess.py`
- numbers: `notebooks/repair_score.ipynb`, which saves `data/processed/pairs_scored.parquet`
- every weight and constant here is a starting guess, not measured
- last updated 2026-11-25

## 1. Why a soft score

- no single signal is a trustworthy label: wording is loose, runs are only partly visible
- the signals still agree in the expected direction, so adding evidence up beats picking one rule
- a strict yes/no label would need a hand-labelled set and would force a call on every borderline edit
- what we care about is a workflow that keeps needing fixes, which is a matter of degree

## 2. Repair score per edit

Each edit gets s between 0 and 1.

| Family | Signal | Weight |
| --- | --- | ---: |
| stated | `sig_revert` | 0.9 |
| stated | `sig_fix_lead` | 0.6 |
| stated | `sig_fix_branch` | 0.5 |
| stated | `sig_fix_mention` | 0.2 |
| reviewed | `sig_file_comment` | 0.5 |
| reviewed | `sig_changes_requested` | 0.3 |
| observed | `sig_run_failed` | 0.8 |

- m_f = largest (weight × fired) among the signals of family f: the strongest signal
- a_f = 1 − Π over the signals of family f of (1 − weight × fired): all signals, as if independent
- e_f = m_f + β · (a_f − m_f), β = 0.5 (`FAMILY_BLEND`)
- s = (1 − Π over families of (1 − e_f)) · (1 − 0.8 · maintenance)
- inside a family a second signal adds half of what an independent one would: the stated signals are partly one author decision written in several places
- β = 0 counts only the strongest signal (the rule until 2026-11-28), β = 1 every signal in full
- across families the evidence combines in full, and never reaches 1

| Signals fired | Score |
| --- | ---: |
| fix in the lead | 0.60 |
| fix in the lead + fix branch | 0.6 + 0.5 · (0.8 − 0.6) = 0.70 |
| fix in the lead + comment on the file | 1 − (0.4)(0.5) = 0.80 |
| all three families | 1 − (0.4)(0.5)(0.2) = 0.96 |

Two adjustments:

- **scope**: the four stated signals count at half weight when under half of the commit's files are under `.github/` (the commit is mostly about something else)
- **maintenance**: the score is cut by 80% on a routine-update headline ("bump", "gh aw update") or a template `source` bump

Why a blend and not a plain noisy-OR: with every signal independent, "fix" in the headline plus "fix" in the branch scored 0.80 for what is largely one piece of evidence (the two fire together on 273 edits). Why not the maximum alone: it throws the second signal away. β = 0.5 sits halfway and is a guess: fitting it needs labelled edits, which we do not have.

## 3. Error rate over time

For one workflow file, edit t, with an edit n steps away weighted γⁿ:

| Column | Formula | Reads as |
| --- | --- | --- |
| `error_rate` | r_t = (N_t + α · r_0) / (D_t + α) | share of recent edits that are repair |
| `future_rate` | the same as `error_rate`, summing over the edits after t | the prediction target |

- N_t = Σ over j ≤ t of s_j · γ^(t − j); D_t = Σ over j ≤ t of γ^(t − j)
- γ = 0.8 (`RATE_GAMMA`): each step further away counts 0.8 of the nearer one, so about the last 5 edits matter (1 / (1 − γ))
- the decay counts edits, not days (changed 2026-11-28): gaps are very uneven (17% of edits within an hour of the previous one, 18% after more than two weeks), and with days a file edited in bursts got a different rate from a slowly edited one with the same scores
- what is lost: a repair from months ago counts like yesterday's when the two edits are adjacent
- with a constant γ, D_t and its future counterpart depend only on the number of edits, so `future_rate` is a weighted mean of the coming scores
- α = 2 pulls short histories toward the mean score r_0
- computed in one forward and one backward pass per file: N_t = s_t + γ · N_(t−1), F_t = γ · (s_(t+1) + F_(t+1))
- example, γ = 0.8, α = 0, scores 0.1, 0.76, 0.4: N = 0.064 + 0.608 + 0.4 = 1.072, D = 0.64 + 0.8 + 1 = 2.44, r = 0.44
- a file's last edit has nothing after it, so its `future_rate` is exactly r_0: no information, not a low rate
- a target is usable (`target_usable`) when at least one edit follows and the data window does not end within 14 days (`RATE_SCALE_DAYS`)
- `pp.error_rate(..., scale_days=14)` still gives the day-based decay k(d) = exp(−d / 14); `repair_per_day` is only filled then

## 4. Numbers (local run, 2026-11-25)

**Updated 2026-11-28 where marked.** The blend changed the score of 299 edits (all upward, by 0.083 on average); which edits fire, the two-family count and the usable targets are unchanged. `notebooks/repair_score.ipynb` was rerun on helena the same day.

| Measure | Value |
| --- | ---: |
| Edits | 2,216 |
| Edits with any repair evidence | 968 |
| Mean repair score | 0.249 (helena, 2026-11-28; 0.238 before the blend) |
| Edits with signals from two or more families | 126 |
| Usable targets | 1,675 edits in 305 workflow files |
| Baseline: past rate vs future rate (Spearman) | 0.518 over all usable edits at once (0.48 before); 0.417 as the mean of 5 folds, spread 0.127 |

- the baseline is what any model has to beat: the past rate alone already predicts the future rate
- the ranking of workflow files by final rate barely moves with γ: Spearman 0.99 between γ = 0.7 and 0.8, 0.985 between 0.8 and 0.9, 0.97 between 0.7 and 0.9
- against the earlier 14-day decay: 0.93 for γ = 0.8 (0.94 for 0.7, 0.90 for 0.9), so the switch reorders files a little, not a lot
- by engine (not a model input): copilot 0.28, default 0.22, claude 0.19, codex 0.34 on only 44 edits

## 5. Open points

- **run failures score edits that are not repairs.** 147 of 215 run-failure edits fire nothing else and score 0.80 ("Switch pr-review agent to copilot"). That is evidence of an error state, so "repair score" is a slightly wrong name
- **the maintenance discount swallows 79 observed failures.** A template bump whose run failed drops to 0.16; the observed family could be exempt
- **weights are guesses.** A small hand-labelled sample (50 to 80 edits) would set them; results should be reported with a check of how they move when weights, β and γ change
- **`sig_fix_mention` is mostly workflow names** ("auto fix"): a candidate to drop
- **one commit that touches several workflow files scores each of them**
- **edits outside pull requests can fire fewer signals**, so push-to-main repositories look healthier
- **the thirteen additional signals are not in the score** (`research/notes.md` section 3): red to green and failure streak are the first candidates, for the observed family

## 5b. Caused score (added 2026-11-29, not run yet)

`pp.caused_score(edits)`: the same signals pointed at the edit that did the damage, not at the edit that repaired it.

- own_t = 1 − Π over observed, reviewed of (1 − e_f(t)): its own run failed, reviewers objected
- later_j = e_stated(j) · (1 − 0.8 · maintenance_j): edit j says it repairs or reverts
- c_t = 1 − (1 − own_t) · Π over k = 1..5 of (1 − γ^k · later_(t+k)), following edits of the same file, γ = 0.8
- example: edit 5's run fails (0.8), edit 6 is "fix: ..." (0.6): c_5 = 1 − 0.2 · (1 − 0.8 · 0.6) = 0.90
- answers two open points of section 5: a failed run now counts against the edit that failed, and is not cut by the maintenance discount
- a file's last edit can only be blamed through its own run or review
- infra-only run failures are not excluded yet (12 of 215)
- nothing uses it yet: `repair_score`, the rates and every result so far are unchanged. Rates on it: `pp.error_rate(edits, score="caused_score")` after adding the column

## 6. Rules for modelling

- nothing in the score is ever a model input: commit text, PR discussion, runs
- `error_rate` (past only) is the baseline input; `future_rate` is the target
- template copies stay on one side of any train / test split
