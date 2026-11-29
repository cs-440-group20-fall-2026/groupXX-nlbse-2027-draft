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

- e_f = largest (weight × fired) among the signals of family f
- s = (1 − Π over families of (1 − e_f)) · (1 − 0.8 · maintenance)
- inside a family only the strongest signal counts: the stated signals are one author decision written in several places
- across families the evidence combines, and never reaches 1

| Signals fired | Score |
| --- | ---: |
| fix in the lead | 0.60 |
| fix in the lead + fix branch | max(0.6, 0.5) = 0.60 |
| fix in the lead + comment on the file | 1 − (0.4)(0.5) = 0.80 |
| all three families | 1 − (0.4)(0.5)(0.2) = 0.96 |

Two adjustments:

- **scope**: the four stated signals count at half weight when under half of the commit's files are under `.github/` (the commit is mostly about something else)
- **maintenance**: the score is cut by 80% on a routine-update headline ("bump", "gh aw update") or a template `source` bump

Why family maximum and not a plain noisy-OR: with every signal independent, "fix" in the headline plus "fix" in the branch scored 0.80 for what is one piece of evidence.

## 3. Error rate over time

For one workflow file, edit t at time τ_t, with k(d) = exp(−d / h):

| Column | Formula | Reads as |
| --- | --- | --- |
| `error_rate` | r_t = (N_t + α · r_0) / (D_t + α) | share of recent editing that is repair |
| `repair_per_day` | N_t / h | repairs per recent day |
| `future_rate` | the same as `error_rate`, summing over the edits after t | the prediction target |

- N_t = Σ over j ≤ t of s_j · k(τ_t − τ_j); D_t = Σ over j ≤ t of k(τ_t − τ_j)
- h = 14 days: an edit two weeks old counts e^(−1) ≈ 0.37 of a fresh one
- α = 2 pulls short histories toward the mean score r_0
- computed in one forward and one backward pass per file: N_t = s_t + N_(t−1) · k(gap); exact because k(a + b) = k(a) · k(b)
- example, h = 14, α = 0, scores 0.1, 0.76, 0.4 at days 0, 2, 3: N = 0.081 + 0.708 + 0.4 = 1.19, D = 0.807 + 0.931 + 1 = 2.74, r = 0.43
- a file's last edit has nothing after it, so its `future_rate` is exactly r_0: no information, not a low rate
- a target is usable (`target_usable`) when at least one edit follows and the data window does not end within h days

## 4. Numbers (local run, 2026-11-25)

| Measure | Value |
| --- | ---: |
| Edits | 2,216 |
| Edits with any repair evidence | 968 |
| Mean repair score | 0.238 |
| Edits with signals from two or more families | 126 |
| Usable targets | 1,675 edits in 305 workflow files |
| Baseline: past rate vs future rate (Spearman) | 0.48 |

- the baseline is what any model has to beat: the past rate alone already predicts the future rate
- the ranking of workflow files barely moved across h = 7 / 14 / 30 on an earlier run (Spearman 0.95 to 0.99)
- by engine (not a model input): copilot 0.28, default 0.22, claude 0.19, codex 0.34 on only 44 edits

## 5. Open points

- **run failures score edits that are not repairs.** 147 of 215 run-failure edits fire nothing else and score 0.80 ("Switch pr-review agent to copilot"). That is evidence of an error state, so "repair score" is a slightly wrong name
- **the maintenance discount swallows 79 observed failures.** A template bump whose run failed drops to 0.16; the observed family could be exempt
- **weights are guesses.** A small hand-labelled sample (50 to 80 edits) would set them; results should be reported with a check of how they move when weights and h change
- **`sig_fix_mention` is mostly workflow names** ("auto fix"): a candidate to drop
- **one commit that touches several workflow files scores each of them**
- **edits outside pull requests can fire fewer signals**, so push-to-main repositories look healthier
- **the thirteen additional signals are not in the score** (`research/notes.md` section 3): red to green and failure streak are the first candidates, for the observed family

## 6. Rules for modelling

- nothing in the score is ever a model input: commit text, PR discussion, runs
- `error_rate` and `repair_per_day` (past only) are the baseline inputs; `future_rate` is the target
- template copies stay on one side of any train / test split
