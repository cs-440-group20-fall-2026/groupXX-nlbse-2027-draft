# Failure loops in workflow runs: Markov chain and early stop

This is Approach 3 in the report (Section V). It looks at runs, not workflow versions.

- Code: `util/run_sequences.py`
- Notebook: `notebooks/02_run_markov_early_stop.ipynb`
- Tables: `results/run_*.csv`
- Charts: `results/figures/fig_*.png`

Every number below comes from the notebook output. Numbers in [brackets] are 95% confidence intervals.
It answers RQ2 (do failures keep happening?) and RQ3 (can we predict the next failure and stop it early?) from the report.

---

## 1. Why look at runs

The GHAW-H tables only hold versions of workflow files. They do not show what happened when a workflow ran, so they
cannot show an agent getting stuck. Part 1 fetched the full run history of every compiled workflow (`workflow_runs`).
Each run is one agent session with an outcome. This is the closest our data gets to the session logs from our topic
proposal. Part 2 labels each workflow version as good or bad. This part looks at the order of the runs within and
across those versions.

## 2. Method

**Run sequences.** Part 1 fetched 673,814 runs of compiled workflows (`*.lock.yml`). We keep completed runs on the
default branch and label them S (success), F (failure, including `startup_failure` and `timed_out`) or C (cancelled).
We drop skipped, neutral and `action_required` runs because they did no work. We also drop runs on other branches
because those test a proposed change and not the live workflow.

Each run is linked to the workflow version that was active when it ran. If the run's head commit is a version commit
we use that version. If not, we use the latest version that had reached the default branch when the run was created
(its PR merge time, or its commit time if there was no PR). This is the same rule Part 2 uses for its labels.

This gives us 68,661 runs of 426 workflows in 206 repositories from January 12 to June 27, 2026, under 1,766 workflow
versions. 4,154 runs were matched by exact commit and 64,507 by time. A run's length is `updated_at` minus
`run_started_at`. For 9.8% of runs this is negative or longer than 6 hours (GitHub's limit for a job). We treat those
as missing and use the median length of runs with the same outcome instead.

**Failure loops.** A failure streak is a run of consecutive failures in one workflow. Three or more failures in a row
is a failure loop.

**Markov chain (RQ2).** We model each workflow's outcomes S, F and C as a Markov chain. We estimate first and second
order transition probabilities by pooling transitions within each workflow. First order means looking at the last run
and second order means looking at the last two runs. The confidence intervals for P(F | F) and P(F | S) come from
1,000 bootstrap resamples of whole workflows. We resample whole workflows so that runs from the same workflow do not
make the intervals too narrow.

**Predicting the next run (RQ3).** For each run that has a next run we predict whether the next run fails. We only use
what is known when that next run is triggered. This includes the last outcome, the current failure streak, failures in
the last three runs, the failure rate so far, the number of runs so far, the hours since the last run, whether the
workflow changed in between and the trigger event. We compare five models. These are the base rate, the last outcome,
a first order Markov chain, logistic regression and gradient boosted trees. We use 5 fold cross validation grouped by
repository so no repository is in both the training and test data. We report ROC AUC and PR AUC. We also report a
ROC AUC where each workflow counts equally so that big workflows do not take over the result.

**Early stop replay (RQ3).** We replay two rules on the real run sequences for k = 1 to 6.

1. *Pause until edited.* After k failures in a row the workflow is paused and a maintainer is alerted. It resumes when
   the workflow is next changed.
2. *Circuit breaker.* After k failures in a row runs are skipped but every 5th run is let through as a test (a probe).
   It resumes when a probe succeeds or when the workflow is changed. It only reacts to outcomes it would actually see.

Skipped failures are saved work. Skipped successes are the cost of a false alarm. We also check how often to probe
and we test a learned model that skips single runs. That last one is a best case only (see section 5).

**Big workflows.** The 5 workflows with the most failed runs hold 27% of all failed runs (15% of all runs). We report
every result twice, once with all workflows and once without these 5.

## 3. Results

**Failure loops hold most failed runs (Figure 1).** 11.9% of runs fail and 30.3% are cancelled. Most cancellations
come from concurrency settings, where a new run cancels the one still in progress. Out of 2,048 failure streaks,
1,293 are single failures. The 459 loops of three or more (in 193 workflows across 122 repositories) contain 77.0%
of all failed runs. Seventy loops span two or more workflow versions, which means the workflow was changed while it
kept failing. When the data ends, 77 loops were still failing. The longest loop is 214 failed runs in a row.

**Failures are sticky (RQ2, Figure 2).** After a failure the next run fails with probability 0.76 [0.72, 0.80].
After a success it fails with probability 0.035 [0.024, 0.051]. That is about 22 times lower (ratio 21.7
[15.1, 31.5]). Without the 5 biggest workflows the result does not change: 0.76 [0.70, 0.80] against 0.033
[0.022, 0.048]. The second order chain shows where a loop starts. After a success followed by one failure the next
run fails 38% of the time. After two failures in a row this jumps to 89% (also 89% without the 5 biggest workflows).

**The next failure is predictable (RQ3).** 11.8% of next runs fail.

| Model | ROC AUC | PR AUC | ROC AUC, each workflow counts equally |
| --- | ---: | ---: | ---: |
| base rate | 0.500 | 0.118 | 0.500 |
| last outcome | 0.864 | 0.607 | 0.814 |
| Markov chain (1st order) | 0.824 | 0.599 | 0.815 |
| logistic regression | 0.946 | 0.832 | 0.888 |
| gradient boosted trees | **0.948** | **0.840** | **0.891** |
| *without top 5:* gradient boosted trees | 0.946 | 0.823 | 0.889 |

The last outcome alone gets 0.86 ROC AUC. The other features (mostly the failure streak and the recent failure count)
add about 0.08 and raise PR AUC from 0.61 to 0.84. The results barely change when each workflow counts equally or
when the 5 biggest workflows are removed.

**A circuit breaker avoids about half of all failed runs and rarely blocks a success (RQ3, Figure 3).**

| Rule (k = 3) | Runs blocked | Would have failed | Failures avoided | Successes blocked |
| --- | ---: | ---: | ---: | ---: |
| pause until edited | 13,024 | 45.5% | 72.5% | 4,471 |
| circuit breaker, probe every 5th run | 5,402 | 82.0% | 54.1% | 522 |
| circuit breaker, without top 5 | 3,571 | 84.9% | 50.7% | 399 |

Pausing until someone edits the workflow avoids the most failures but blocks too many successful runs. Many loops end
on their own, for example when an outage ends or a quota resets. The workflow then runs fine again without any edit.
The circuit breaker keeps most of the saving and is right much more often. At k = 3 it trips 347 times and avoids
4,428 failed runs (about 16,000 runner minutes). It blocks 522 successful runs, which is about 1.3% of all successes
(about 4,800 minutes). Probing more often makes it right more often but saves less. Probing every 2nd run gives 87.8%
precision and avoids 33.1% of failures. Probing every 10th run gives 72.0% precision and avoids 62.4% of failures.

A learned model that skips single runs does even better. When it skips runs with a predicted chance of failing of 0.8
or more it is right 95.7% of the time and avoids 53.7% of failures. This is a best case only, because the model uses
the outcomes of runs it would have skipped.

**Compared with our first, smaller sample.** Our first try only used the 6,304 runs recorded on the commits that edited
a workflow. The Markov chain numbers are close (89% after two failures here and 91% there, 38% after one failure here
and 39% there). But the small sample made the pause rule look much better than it is (93% precision there and 46%
here) because it only saw runs close to an edit.

## 4. Discussion

Failures of agentic workflows come in loops. After two failed runs in a row the next run fails 9 times out of 10. Also
77% of all failed runs happen inside loops of three or more. This is the "stuck agent" problem that started our
project. Here we see it across repeated sessions of a workflow and not inside one session. It also matches Part 2,
where a bad version is usually followed by another bad version.

There are two practical points. First, a simple rule with no training would have avoided about half of all failed
agent runs while blocking about one successful run in a hundred. The rule trips after three failures, probes every
5th run and hands the problem to a person. A learned model mostly helps choose which runs to skip. Second, the obvious
fix of pausing until someone edits the workflow is the wrong choice here. Many failure loops have outside causes and
end without an edit, so the breaker has to keep testing. For the people who build gh-aw this suggests a built in
circuit breaker that probes and alerts a maintainer. Right now scheduled and event triggered agents can just keep
failing.

The saving is in runs as much as in minutes. Failed runs are short (median 2.1 minutes against 2.8 for successes).
But each avoided failure also saves an agent call, its model requests and a failure notification.

## 5. Threats to validity

- **We see the outcome but not the cause.** A run's result tells us that it failed but not why. It could be an agent
  error, a server problem, a missing secret or a rate limit. Some loops are setup or server problems and not agents
  getting stuck.
- **Matching runs to versions.** 94% of runs are matched to a version by time and not by exact commit. Part 1 found
  that both ways agree on 99.8% of runs where both can be used. We rebuilt the version list from the fetched commits
  so this works without the GHAW-H Parquet tables. That list can differ slightly from the GHAW-H version table.
- **Cancelled runs.** 30% of runs are cancelled, mostly by concurrency settings. We keep them as their own outcome.
  A cancelled run resets the failure streak, which makes the circuit breaker a bit more careful.
- **The replay is a "what if".** It assumes that skipping a run does not change later runs. In real life an earlier
  alert could lead to an earlier fix. The learned model result is a best case for the reason given in section 3.
- **Timestamps.** 9.8% of runs have unusable lengths. Minute estimates use the median for those runs.
- **Copied files.** Some workflow files are copied between repositories. Cross validation keeps each repository's
  runs together but does not keep copies of the same template together.

## 6. Leads for related work (check before citing)

The closest research is on predicting and skipping CI builds. Examples are Ni and Li (MSR 2017) on predicting build
results cheaply, Jin and Servant on cheaper CI and on testing ways to speed up CI (ICSE 2020 and 2021) and Gallaba
et al. on noise in old build data. The circuit breaker idea comes from Nygard's book *Release It!*. Those works
predict builds or protect services. We use the same ideas on agent sessions. Check each reference before it goes in.
