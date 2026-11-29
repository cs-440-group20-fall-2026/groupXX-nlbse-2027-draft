# Run-level failure loops: Markov model and early-stop replay

Part 3b (run level). Code: `util/run_sequences.py`. Notebook: `notebooks/02_run_markov_early_stop.ipynb`.
Tables: `results/run_*.csv`. Figures: `results/figures/fig_*.png`. Every number below comes from the notebook output.

Sections 2-5 are written to be pasted into the paper (Method / Results / Discussion / Threats).
Numbers in [brackets] are 95% bootstrap intervals.

---

## 1. Why the run level

The GHAW-H tables hold workflow file versions, not executions, so they cannot show an agent "getting stuck".
Part 1 fetched the complete run history of every compiled agentic workflow (`workflow_runs`). Each run is one agent
session with an outcome. This is the closest the data gets to the session logs our topic proposal described. It
complements the version-level bad-state labels (part 2), which describe *versions*; this part describes the
*sequence of sessions* within and across versions.

## 2. Method (paper text)

**Run sequences.** From the complete run histories of the compiled agentic workflows (`*.lock.yml`, 673,814 runs) we
kept runs on the default branch that did work: success (S), failure (F; also `startup_failure` and `timed_out`) and
cancelled (C). Skipped, neutral and `action_required` runs were dropped, as were runs on other branches, which test a
proposed change rather than the live workflow. Each run is tied to the workflow version that was live when it ran:
the version whose commit is the run's head commit if there is one, else the latest version that had landed on the
default branch (its PR merge time, else its commit time) when the run was created, the same rule as the version-level
labels. This gives 68,661 runs of 426 agentic workflows in 206 repositories (2026-01-12 to 2026-06-27), under 1,766
workflow versions; 4,154 runs were tied by exact commit and 64,507 by time. Run duration is `updated_at` minus
`run_started_at`; 9.8% of runs have a negative or >6 h duration (the GitHub job limit), which we treat as missing and
replace with the median duration of runs with the same outcome.

**Failure loops.** A failure streak is a maximal sequence of consecutive failed runs of one workflow; a streak of
three or more is a *failure loop*.

**Markov model (RQ4).** We model each workflow's run outcomes as a Markov chain over {S, F, C} and estimate
first- and second-order transition probabilities by pooling transitions within workflows. For the key quantities
P(F|F) and P(F|S) we report 95% intervals from 1,000 bootstrap resamples of *workflows*, so that dependence between
runs of the same workflow does not narrow the interval.

**Next-run prediction (RQ5).** For each run with a successor we predict whether the successor fails from what is
known when it is triggered: last outcome, current failure streak, failures in the last three runs, smoothed failure
rate so far, number of runs so far, hours since the last run, whether the workflow was changed in between, and the
trigger event. We compare a base rate, the last outcome, a first-order Markov chain, logistic regression and
gradient-boosted trees under 5-fold cross-validation grouped by repository. We report ROC AUC, PR AUC, and a
workflow-weighted ROC AUC in which each workflow carries equal total weight.

**Early-stop replay (RQ6).** We replay two rules on the observed sequences for k = 1..6. (1) *Pause until edited*:
after k consecutive failures, pause the workflow and alert a human; resume when the workflow is next changed.
(2) *Circuit breaker*: after k consecutive failures, skip runs but let every fifth run through as a probe; resume as
soon as a probe succeeds or the workflow is changed. The breaker only reacts to outcomes it would actually observe.
Blocked failures are avoided waste; blocked successes are the cost of a false alarm. We also report how the probe
interval trades the two off, and an optimistic upper bound for a learned per-run gate.

**Concentration.** The five workflows with the most failed runs hold 27% of failed runs (15% of runs). We report
every result on all workflows and without these five.

## 3. Results (paper text)

**Failure loops hold most failed runs (Fig. `fig_failure_streaks`).** 11.9% of runs fail and 30.3% are cancelled
(mostly concurrency cancellations). Of 2,048 failure streaks, 1,293 are a single failure, but 459 are loops of three
or more, in 193 workflows across 122 repositories, and these loops contain 77.0% of all failed runs. 70 loops span
two or more workflow versions, i.e. the workflow was changed while it kept failing; 77 were still failing when the
data ends. The longest loop is 214 consecutive failed runs.

**Failures are sticky (RQ4, Fig. `fig_markov_next_failure`).** After a failure, the next run fails with probability
0.76 [0.72, 0.80]; after a success, 0.035 [0.024, 0.051], a ratio of 21.7 [15.1, 31.5]. Without the five workflows
with the most failures the result is unchanged: 0.76 [0.70, 0.80] vs 0.033 [0.022, 0.048]. The second-order chain
shows where a loop sets in: after a failure that followed a success, the next run fails 38% of the time; after two
failures in a row, 89% (89% without the five workflows as well).

**The next failure is predictable (RQ5).** 11.8% of next runs fail.

| Model | ROC AUC | PR AUC | ROC AUC, workflow-weighted |
| --- | ---: | ---: | ---: |
| base rate | 0.500 | 0.118 | 0.500 |
| last outcome | 0.864 | 0.607 | 0.814 |
| Markov-1 | 0.824 | 0.599 | 0.815 |
| logistic regression | 0.946 | 0.832 | 0.888 |
| gradient-boosted trees | **0.948** | **0.840** | **0.891** |
| *without top 5:* gradient-boosted trees | 0.946 | 0.823 | 0.889 |

The last outcome alone gives 0.86 ROC AUC; the features (mainly the failure streak and recent failure count) add
about 0.08 and lift PR AUC from 0.61 to 0.84. Results barely change when each workflow is weighted equally or when
the five workflows with the most failures are removed.

**A circuit breaker avoids half of all failed runs and rarely blocks a success (RQ6, Fig. `fig_pause_policy`).**

| Rule (k = 3) | runs blocked | of which failed (precision) | share of all failures avoided | successes blocked |
| --- | ---: | ---: | ---: | ---: |
| pause until edited | 13,024 | 45.5% | 72.5% | 4,471 |
| circuit breaker, probe every 5th run | 5,402 | 82.0% | 54.1% | 522 |
| breaker, without top 5 | 3,571 | 84.9% | 50.7% | 399 |

Pausing until someone edits the workflow avoids the most failures but blocks more successes than it should: many
loops end on their own (an outage clears, a quota resets) and the workflow then runs fine with no edit. The circuit
breaker keeps most of the saving at much higher precision: with k = 3 it trips 347 times, avoids 4,428 failed runs
(about 16,000 runner minutes) and blocks 522 successful runs (about 1.3% of all successful runs; about 4,800 minutes).
Probing more often raises precision and lowers the saving (every 2nd run: 87.8% precision, 33.1% of failures avoided;
every 10th: 72.0% and 62.4%). A learned per-run gate does better still (at P(fail) >= 0.8: 95.7% precision, 53.7% of
failures avoided), but this is an optimistic bound, since its features use outcomes of runs it would have skipped.

**Agreement with the earlier sample.** Our first analysis used only the 6,304 runs recorded on the commits that
edited a workflow. The transition probabilities agree closely (P(F|FF) 0.91 there, 0.89 here; P(F|SF) 0.39 vs 0.38),
but the sample overstated the pause rule's precision (93% vs 46%) because it only saw runs close to an edit.

## 4. Discussion (paper text)

Failures of agentic workflows cluster into loops: after two failed runs in a row, the next run fails nine times out
of ten, and 77% of all failed runs sit in loops of three or more. This mirrors the "stuck agent" behaviour that
motivated our project, observed across repeated sessions of a workflow rather than within one session, and it matches
the version-level finding of part 2 that bad versions tend to be followed by bad versions.

Two practical points follow. First, a simple, non-learned **circuit breaker** (trip after three failures, probe every
fifth run, hand off to a human) would have avoided about half of all failed agent runs while blocking roughly one
successful run in a hundred. A learned model helps mainly in ranking which runs to skip. Second, the obvious design,
pausing until someone fixes the workflow, is wrong for this setting: many failure loops are external and resolve
without an edit, so the breaker has to keep testing. For gh-aw maintainers this suggests a built-in breaker with
probing and a maintainer notification, rather than letting scheduled or event-triggered agents fail repeatedly. The
saving is in runs as much as in minutes: failed runs are short (median 2.1 vs 2.8 minutes for successes), but each
avoided failure also saves an agent invocation, its model requests and a failure notification.

## 5. Threats to validity (paper text)

- **Outcome, not cause.** A run's conclusion says that it failed, not why (agent error, infrastructure, missing
  secret, rate limit). Some loops are configuration or infrastructure failures rather than agents "getting stuck".
- **Version attribution.** 94% of runs are tied to a version by time rather than by exact commit. Part 1 found the
  two rules agree on 99.8% of runs where both apply. We rebuilt the version list from the fetched commits so the
  analysis runs without the GHAW-H Parquet tables, which can differ slightly from the GHAW-H version table.
- **Cancelled runs.** 30% of runs are cancelled, mostly by concurrency settings. We keep them as a separate state;
  they reset the failure streak, which makes the breaker slightly more conservative.
- **Replay is counterfactual.** The replays assume that skipping a run does not change later runs. In practice an
  earlier alert could lead to an earlier fix. The learned gate is an upper bound for the reason given above.
- **Timestamps.** 9.8% of runs have unusable durations; minute estimates use per-outcome medians for those.
- **Copies across repositories.** Some workflow files are copied between repositories; folds are grouped by
  repository, which keeps a repository's runs together but not copies of a template across repositories.

## 6. Related-work leads (verify before citing)

CI build-outcome prediction and skipping work is the closest literature: e.g. Ni & Li (MSR 2017) on cost-effective
build outcome prediction, Jin & Servant on cost-efficient CI and on evaluating CI acceleration strategies
(ICSE 2020/2021), and Gallaba et al. on noise in historical build data. The circuit-breaker pattern comes from
Nygard, *Release It!*. Those predict *builds* or protect *services*; we apply the same ideas to *agent sessions*.
Check each reference before it goes in.
