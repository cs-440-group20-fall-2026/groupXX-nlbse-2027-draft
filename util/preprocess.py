"""Version-pair tables for the longitudinal work (RQ2 / RQ3).

The unit here is the version pair: two consecutive versions of one workflow file
(one source_markdown_file_history), ordered by rank. For each pair we record how
much changed, which frontmatter keys changed, which error tokens arrived or left
with the edit, and (when util/github_fetch.py has been run) what the commit and
pull request said about it.

    versions = versions_view(tables)
    pairs = attach_runs(attach_conversations(attach_commits(build_pairs(versions))))
    histories = build_histories(versions, pairs)
    save_table(pairs, "version_pairs"); save_table(histories, "histories")

Tables are saved under data/processed/ (not committed: they contain text from the
source repositories). Background: research/notes.md.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from util import ghaw_data, github_fetch
from util.error_tokens import CATEGORY_PATTERNS, NOISE_PATTERN

PROCESSED_DIR = ghaw_data.DATA_DIR / "processed"

CATEGORIES = list(CATEGORY_PATTERNS)  # failure, defect, repair, marker

# first YAML key on a line: "  - name: x" -> name, "timeout-minutes: 5" -> timeout-minutes, "# note" -> #
YAML_KEY = re.compile(r"\s*(?:-\s*)?(#|[\w.-]+)\s*:?")

# Frontmatter keys grouped into config events (approach D). A first guess from the
# most common one-line config edits, not a checked taxonomy:
# a key missing here just counts under no event.
EVENT_KEYS: dict[str, set[str]] = {
    "timeout": {"timeout-minutes", "timeout_minutes", "timeout", "stop-after", "max-turns"},
    "model": {"model", "engine"},
    "source_bump": {"source", "version"},
    "permissions": {
        "permissions", "copilot-requests", "contents", "issues", "pull-requests", "actions",
        "roles", "github-token", "min-integrity", "id-token", "discussions",
    },
    "trigger": {"on", "schedule", "cron", "workflow_dispatch", "if", "skip-bots", "types", "branches", "paths"},
    "reporting": {"report-failure-as-issue", "report-as-issue", "noop", "missing-tool", "missing-data"},
    "tools": {"tools", "mcp-servers", "safe-outputs", "network", "allowed", "toolsets", "bash", "uses"},
}
EVENTS = list(EVENT_KEYS)

# Weak labels from commit / PR text (approach G1). Heuristics for evaluation, never model inputs.
MAINTENANCE = re.compile(
    r"\b(?:gh aw (?:update|upgrade|compile)|recompile[ds]?|bump(?:s|ed)?|upgrade[ds]?|"
    r"update[ds]? .{0,40}\b(?:to latest|version|lock)|dependabot|renovate)\b",
    re.IGNORECASE,
)
# at the start of the branch name or of a later segment: fix/x, copilot/fix-x, dev/bug_x
FIX_BRANCH = re.compile(r"(?:^|/)(?:fix|bugfix|hotfix|bug|revert)[/_-]", re.IGNORECASE)

# Run conclusions (approach G3). A run "ran" when it ended in success or in one of FAILED;
# skipped / cancelled / neutral / action_required runs say nothing about the commit.
FAILED = {"failure", "timed_out", "startup_failure"}
RAN = FAILED | {"success"}

DISCUSSION_COLUMNS = [
    "pr_comments", "pr_human_comments", "pr_bot_comments", "pr_approvals", "pr_changes_requested", "pr_participants",
]
RUN_COLUMNS = ["ci_jobs", "ci_jobs_failed", "agent_jobs_failed"]
# job names the gh-aw compiler gives every compiled workflow: a failed check run with one of these
# names is an agentic workflow failing, even when the run cannot be tied to one workflow file
AW_JOBS = {"agent", "activation", "pre_activation", "detection", "safe_outputs", "conclusion"}


def versions_view(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per version with its text and repository, sorted by workflow file and rank."""
    version = tables["source_markdown_file_version"]
    snapshot = tables["source_markdown_file_snapshot"]
    repository = tables["repository"]
    versions = (
        version.merge(
            snapshot[["source_markdown_file_snapshot_id", "repository_id", "path", "body", "frontmatter"]],
            on="source_markdown_file_snapshot_id",
            validate="many_to_one",
        )
        .merge(repository[["repository_id", "repo_full_name"]], on="repository_id", validate="many_to_one")
        .sort_values(["source_markdown_file_history_id", "rank"])
        .reset_index(drop=True)
    )
    versions["committed_at"] = pd.to_datetime(versions["committed_at"], utc=True, errors="coerce")
    return versions


def changed_lines(before: object, after: object) -> tuple[list[str], list[str]]:
    """(removed, added) lines between two texts, each compared as a bag of lines.

    An edited line shows up once in each list; a line that only moved shows up in neither.
    Missing text counts as empty.
    """
    old = Counter(before.split("\n")) if isinstance(before, str) else Counter()
    new = Counter(after.split("\n")) if isinstance(after, str) else Counter()
    return list((old - new).elements()), list((new - old).elements())


def key_of(line: str) -> str:
    """The YAML key a frontmatter line sets: "(blank)" for an empty line, "#" for a comment."""
    if not line.strip():
        return "(blank)"
    match = YAML_KEY.match(line)
    return match.group(1) if match else "?"


def category_counts(lines: list[str]) -> dict[str, int]:
    """Error-token hits per category in lines, after the CODE_CONTEXT noise spans are blanked."""
    text = NOISE_PATTERN.sub(" ", "\n".join(lines))
    return {category: len(pattern.findall(text)) for category, pattern in CATEGORY_PATTERNS.items()}


def build_pairs(versions: pd.DataFrame) -> pd.DataFrame:
    """One row per pair of consecutive versions of a workflow file.

    Keys: repo_full_name, source_markdown_file_history_id, previous_version_id,
    source_markdown_file_version_id (the later version), commit_sha (of the later version),
    step (1 for the first pair of a file).
    Size: body_added / body_removed / fm_added / fm_removed line counts.
    Config: fm_keys (changed frontmatter keys) and one event_<name> flag per EVENT_KEYS group.
    Tokens: <category>_added / <category>_removed hits on the changed lines (body + frontmatter).
    Text: the changed lines themselves, for reading.
    """
    previous = versions.groupby("source_markdown_file_history_id")[
        ["source_markdown_file_version_id", "body", "frontmatter", "committed_at"]
    ].shift(1)
    step = versions.groupby("source_markdown_file_history_id").cumcount()

    rows = []
    for i in versions.index[previous["source_markdown_file_version_id"].notna()]:
        body_removed, body_added = changed_lines(previous.at[i, "body"], versions.at[i, "body"])
        fm_removed, fm_added = changed_lines(previous.at[i, "frontmatter"], versions.at[i, "frontmatter"])
        keys = sorted({key_of(line) for line in fm_removed + fm_added} - {"(blank)"})
        added = category_counts(body_added + fm_added)
        removed = category_counts(body_removed + fm_removed)
        rows.append(
            {
                "repo_full_name": versions.at[i, "repo_full_name"],
                "source_markdown_file_history_id": versions.at[i, "source_markdown_file_history_id"],
                "previous_version_id": int(previous.at[i, "source_markdown_file_version_id"]),
                "source_markdown_file_version_id": versions.at[i, "source_markdown_file_version_id"],
                "commit_sha": versions.at[i, "commit_sha"],
                "path": versions.at[i, "path"],
                "step": int(step.at[i]),
                "committed_at": versions.at[i, "committed_at"],
                "gap_days": (versions.at[i, "committed_at"] - previous.at[i, "committed_at"]).total_seconds() / 86400,
                "body_added": len(body_added),
                "body_removed": len(body_removed),
                "fm_added": len(fm_added),
                "fm_removed": len(fm_removed),
                "fm_keys": keys,
                **{f"event_{event}": bool(EVENT_KEYS[event] & set(keys)) for event in EVENTS},
                **{f"{category}_added": added[category] for category in CATEGORIES},
                **{f"{category}_removed": removed[category] for category in CATEGORIES},
                "body_added_lines": body_added,
                "body_removed_lines": body_removed,
                "fm_added_lines": fm_added,
                "fm_removed_lines": fm_removed,
            }
        )
    return pd.DataFrame(rows)


def attach_commits(pairs: pd.DataFrame) -> pd.DataFrame:
    """pairs with the commit / PR text fetched by util.github_fetch (G1), where it exists.

    Adds has_commit (the commit was fetched), has_pr, message, pr_number, pr_title, pr_body,
    pr_head_branch, files_changed_count, files_changed (JSON list of paths), author_type, and three weak labels:
    msg_repair (a repair / failure / defect token in the message's first line or the PR title),
    msg_maintenance (the same headline reads like a routine update), branch_fix (a segment of the PR branch starts with fix, bug, revert ...).
    A commit in several pull requests keeps the first one. Rows without fetched data get
    has_commit=False and empty text, so this is safe to call before or during the fetch.
    """
    commits = github_fetch.load("commits")
    text_columns = ["message", "pr_title", "pr_body", "pr_head_branch", "author_type", "files_changed", "pr_labels"]
    wanted = ["repo_full_name", "commit_sha", "status", "pr_number", "files_changed_count", *text_columns]
    if commits.empty:
        commits = pd.DataFrame(columns=wanted)
    commits = commits[wanted].drop_duplicates(["repo_full_name", "commit_sha"])

    out = pairs.merge(commits, on=["repo_full_name", "commit_sha"], how="left", validate="many_to_one")
    out["has_commit"] = out["status"].isin(["ok", "no_pr"])
    out["has_pr"] = out["status"].eq("ok")
    for column in text_columns:
        out[column] = out[column].fillna("").astype(str)

    headline = out["message"].str.split("\n").str[0] + "\n" + out["pr_title"]
    headline = headline.map(lambda text: NOISE_PATTERN.sub(" ", text))
    out["msg_repair"] = headline.map(
        lambda text: any(CATEGORY_PATTERNS[c].search(text) for c in ("repair", "failure", "defect"))
    )
    # headline only: PR bodies carry templates ("Proposed version increment ...") that would match
    out["msg_maintenance"] = headline.map(lambda text: bool(MAINTENANCE.search(text)))
    out["branch_fix"] = out["pr_head_branch"].map(lambda branch: bool(FIX_BRANCH.search(branch)))
    return out.drop(columns="status")


def pr_discussion(conversations: pd.DataFrame) -> pd.DataFrame:
    """One row per pull request in the G2 table: how much was said, and by whom.

    pr_comments counts every comment, review and review comment; pr_human_comments / pr_bot_comments
    split it by author type; pr_approvals / pr_changes_requested count reviews in that state;
    pr_participants is the number of distinct human authors. A pull request with no discussion
    (kind "none") gets a row of zeros, so "fetched and silent" differs from "not fetched".
    """
    keys = ["repo_full_name", "pr_number"]
    said = conversations["kind"].ne("none")
    human = said & conversations["author_type"].ne("Bot")
    flags = conversations[keys].assign(
        pr_comments=said,
        pr_human_comments=human,
        pr_bot_comments=said & ~human,
        pr_approvals=conversations["state"].eq("APPROVED"),
        pr_changes_requested=conversations["state"].eq("CHANGES_REQUESTED"),
    )
    summary = flags.groupby(keys).sum().astype(int)
    summary["pr_participants"] = conversations[human].groupby(keys)["author_login"].nunique()
    summary["pr_participants"] = summary["pr_participants"].fillna(0).astype(int)
    return summary.reset_index()


def attach_conversations(pairs: pd.DataFrame) -> pd.DataFrame:
    """pairs (after attach_commits) with the discussion on their pull request (G2), where it exists.

    Adds has_conversation (the pull request was fetched by fetch_conversations), the DISCUSSION_COLUMNS
    of pr_discussion, pr_file_comments (review comments a person left on this pair's own workflow file)
    and pr_file_problem_comments (those of them that use a failure or defect word).
    Counts are per pull request, so pairs that share a pull request share them (pr_file_comments aside).
    Pairs without a fetched pull request get zeros and has_conversation=False.
    """
    keys = ["repo_full_name", "pr_number"]
    conversations = github_fetch.load("conversations")
    if conversations.empty:
        conversations = pd.DataFrame(columns=github_fetch.CONVERSATION_FIELDS)
    conversations = conversations.assign(pr_number=conversations["pr_number"].astype("float64"))

    out = pairs.merge(pr_discussion(conversations), on=keys, how="left", validate="many_to_one")
    out["has_conversation"] = out["pr_comments"].notna()

    on_file = conversations[conversations["kind"].eq("review_comment") & conversations["author_type"].ne("Bot")]
    problem = on_file["body"].fillna("").map(
        lambda text: any(CATEGORY_PATTERNS[c].search(NOISE_PATTERN.sub(" ", text)) for c in ("failure", "defect"))
    )
    on_file = (
        on_file[[*keys, "path"]]
        .assign(pr_file_comments=1, pr_file_problem_comments=problem.astype(int))
        .groupby([*keys, "path"])
        .sum()
        .reset_index()
    )
    out = out.merge(on_file, on=[*keys, "path"], how="left", validate="many_to_one")

    counts = [*DISCUSSION_COLUMNS, "pr_file_comments", "pr_file_problem_comments"]
    out[counts] = out[counts].fillna(0).astype(int)
    return out


def lock_path(path: str) -> str:
    """The compiled workflow a source file produces: .github/workflows/x.md -> .github/workflows/x.lock.yml."""
    return re.sub(r"\.md$", ".lock.yml", path)


def attach_runs(pairs: pd.DataFrame) -> pd.DataFrame:
    """pairs with the check runs / workflow runs recorded on their commit (G3), where fetched.

    Per commit (every check on it, whatever workflow it came from):
      has_runs        the commit was fetched by fetch_runs
      ci_jobs         check runs that ran (conclusion success or one of FAILED)
      ci_jobs_failed  of those, the ones in FAILED
      ci_failed       ci_jobs_failed > 0
      agent_jobs_failed  failed check runs named like a compiled agentic workflow's jobs (AW_JOBS)
    Per pair (only runs of this pair's own compiled workflow, matched on lock_path):
      own_runs, own_runs_failed, own_run_failed
      own_runs_cancelled  runs that were cancelled; own_runs_retried  runs on their second or later attempt
    Safe to call while the runs fetch is still going: unfetched commits get has_runs=False and zeros.
    """
    keys = ["repo_full_name", "commit_sha"]
    runs = github_fetch.load("runs")
    if runs.empty:
        runs = pd.DataFrame(columns=github_fetch.RUN_FIELDS)
    ran = runs["conclusion"].isin(RAN)
    failed = runs["conclusion"].isin(FAILED)

    out = pairs.merge(runs[keys].drop_duplicates().assign(has_runs=True), on=keys, how="left", validate="many_to_one")
    out["has_runs"] = out["has_runs"].eq(True)

    is_check = runs["kind"].eq("check_run")
    jobs = (
        runs[keys]
        .assign(
            ci_jobs=is_check & ran,
            ci_jobs_failed=is_check & failed,
            agent_jobs_failed=is_check & failed & runs["name"].isin(AW_JOBS),
        )
        .groupby(keys)
        .sum()
    )
    out = out.merge(jobs.reset_index(), on=keys, how="left", validate="many_to_one")

    own = runs.loc[runs["kind"].eq("workflow_run"), [*keys, "workflow_path"]].assign(
        own_runs=ran,
        own_runs_failed=failed,
        own_runs_cancelled=runs["conclusion"].eq("cancelled"),
        own_runs_retried=pd.to_numeric(runs["run_attempt"], errors="coerce").gt(1),
    )
    own = own.groupby([*keys, "workflow_path"]).sum().reset_index().rename(columns={"workflow_path": "lock_path"})
    out["lock_path"] = out["path"].map(lock_path)
    out = out.merge(own, on=[*keys, "lock_path"], how="left", validate="many_to_one").drop(columns="lock_path")

    counts = [*RUN_COLUMNS, "own_runs", "own_runs_failed", "own_runs_cancelled", "own_runs_retried"]
    out[counts] = out[counts].fillna(0).astype(int)
    out["ci_failed"] = out["ci_jobs_failed"] > 0
    out["own_run_failed"] = out["own_runs_failed"] > 0
    return out


# --------------------------------------------------------------------------------------
# final signal set, repair score and error rate (research/repair_score_notes.md; signals: research/notes.md section 3)
# --------------------------------------------------------------------------------------

# A headline is a commit's first line or a PR title. Leading "[tag]" and "- " are dropped, then
# an optional conventional-commit type is read: "fix(ci): ..." -> fix, "chore(aw): ..." -> chore.
HEAD_LEAD = re.compile(r"^(?:\s*(?:\[[^\]]*\]|[-*])\s*)*")
COMMIT_TYPE = re.compile(r"^([A-Za-z]+)(?:\([^)]*\))?!?:\s*")
# Repair verbs only. The failure / defect nouns of util/error_tokens.py are left out on purpose:
# in a headline they name the workflow's topic ("flaky test triage", "broken link checker").
REPAIR_VERB = (
    r"(?:fix(?:es|ed|ing|up)?|hotfix(?:es)?|bugfix(?:es)?|repair(?:s|ed|ing)?|"
    r"correct(?:s|ed|ing)?|work(?:s|ed|ing)?\s+around|workarounds?)"
)
REVERT_VERB = r"revert(?:s|ed|ing)?"
# (?![-_.]\w): not the start of a name such as fix-test-failures or fix_review.md
LEAD_REPAIR = re.compile(rf"^{REPAIR_VERB}\b(?![-_.]\w)", re.IGNORECASE)
LEAD_REVERT = re.compile(rf"^{REVERT_VERB}\b(?![-_.]\w)", re.IGNORECASE)
ANY_REPAIR = re.compile(rf"\b{REPAIR_VERB}\b", re.IGNORECASE)
REVERT_BRANCH = re.compile(r"(?:^|/)revert[/_-]", re.IGNORECASE)

# Trust in each signal, roughly the precision we expect from it. Guesses until a hand-labelled
# sample sets them; notebooks/report_analysis.ipynb shows what each one catches.
SIGNAL_WEIGHTS: dict[str, float] = {
    "sig_revert": 0.9,  # headline starts with Revert, or the PR branch is revert/...
    "sig_run_failed": 0.8,  # the pair's own compiled workflow failed on this commit (G3)
    "sig_fix_lead": 0.6,  # headline's type or first word is a repair verb
    "sig_fix_branch": 0.5,  # a segment of the PR branch starts with fix, bugfix, hotfix or bug
    "sig_file_comment": 0.5,  # a person left a review comment on this pair's workflow file (G2)
    "sig_changes_requested": 0.3,  # a review asked for changes somewhere in the pull request (G2)
    "sig_fix_mention": 0.2,  # a repair verb elsewhere in the headline
}
SIGNALS = list(SIGNAL_WEIGHTS)
# Signals in one family come from the same decision or the same event, so they are not independent:
# the strongest one that fired counts in full, further ones for FAMILY_BLEND of their independent weight.
# Families are then combined with a noisy-OR.
SIGNAL_FAMILIES: dict[str, list[str]] = {
    "stated": ["sig_revert", "sig_fix_lead", "sig_fix_branch", "sig_fix_mention"],  # what the author wrote
    "reviewed": ["sig_file_comment", "sig_changes_requested"],  # what reviewers did
    "observed": ["sig_run_failed"],  # what the run did
}
assert sorted(sum(SIGNAL_FAMILIES.values(), [])) == sorted(SIGNALS), "every signal belongs to exactly one family"
# signals read from text someone wrote about the whole commit: discounted when the commit is mostly about other files
TEXT_SIGNALS = {"sig_revert", "sig_fix_lead", "sig_fix_branch", "sig_fix_mention"}
WORKFLOW_DIR = ".github/"
SCOPE_SHARE = 0.5  # in scope: at least this share of the commit's files sit under WORKFLOW_DIR
SCOPE_DISCOUNT = 0.5  # text-signal weights are multiplied by this when out of scope
MAINTENANCE_DISCOUNT = 0.8  # the score is multiplied by (1 - this) on a maintenance pair
FAMILY_BLEND = 0.5  # beta: 0 = only the strongest signal of a family counts, 1 = all of its signals count (noisy-OR)
RATE_GAMMA = 0.8  # gamma: an edit one step further away counts this much of the nearer one (about the last 5 edits matter)
RATE_SCALE_DAYS = 14.0  # days of data that must follow an edit for its future rate to count; also h of the optional day-based decay
RATE_PRIOR = 2.0  # alpha: weight of the global mean in every rate
CAUSE_HORIZON = 5  # caused_score looks this many edits ahead for a repair (gamma ** 5 is about a third)
OWN_FAMILIES = ["observed", "reviewed"]  # evidence about the edit itself: its own run, what reviewers did with it
LATER_FAMILIES = ["stated"]  # evidence about an earlier edit: a later commit that says it repairs or reverts


def parse_headline(text: str) -> dict[str, object]:
    """How one headline reads: its commit type and where a repair verb sits.

    type          conventional-commit type, lower-cased, "" when there is none
    lead_repair   the type, or the first word after it, is a repair verb ("fix: x", "chore: fix x", "Fixed x")
    lead_revert   the same for revert ("Revert "x"", "revert: x")
    mention       a repair verb anywhere else, after the CODE_CONTEXT noise spans are blanked
    """
    rest = text[HEAD_LEAD.match(text).end():]
    typed = COMMIT_TYPE.match(rest)
    kind = typed.group(1).lower() if typed else ""
    if typed:
        rest = rest[typed.end():]
    lead_repair = bool(LEAD_REPAIR.match(kind) or LEAD_REPAIR.match(rest))
    lead_revert = bool(LEAD_REVERT.match(kind) or LEAD_REVERT.match(rest))
    mention = bool(ANY_REPAIR.search(NOISE_PATTERN.sub(" ", rest))) and not lead_repair
    return {"type": kind, "lead_repair": lead_repair, "lead_revert": lead_revert, "mention": mention}


def workflow_share(files_changed: str) -> float:
    """Share of a commit's changed files under .github/ (NaN when the list is missing or empty)."""
    try:
        files = json.loads(files_changed) if files_changed else []
    except ValueError:
        files = []
    if not files:
        return float("nan")
    return sum(str(name).startswith(WORKFLOW_DIR) for name in files) / len(files)


def final_signals(pairs: pd.DataFrame) -> pd.DataFrame:
    """pairs (after attach_commits, attach_conversations, attach_runs) with the final signal set.

    Adds commit_type (from the commit's first line, else the PR title), one boolean per SIGNALS entry,
    maintenance (msg_maintenance or a source bump), workflow_share and in_scope.
    A headline signal fires when either the commit's first line or the PR title shows it.
    Pairs without fetched data simply have no signal: has_commit / has_pr / has_runs say which.
    """
    out = pairs.copy()
    first_line = out["message"].str.split("\n").str[0].fillna("")
    commit = pd.DataFrame([parse_headline(text) for text in first_line], index=out.index)
    title = pd.DataFrame([parse_headline(text) for text in out["pr_title"]], index=out.index)

    out["commit_type"] = commit["type"].where(commit["type"].ne(""), title["type"])
    revert_branch = out["pr_head_branch"].map(lambda branch: bool(REVERT_BRANCH.search(branch)))
    out["sig_revert"] = commit["lead_revert"] | title["lead_revert"] | revert_branch
    out["sig_run_failed"] = out["own_run_failed"]
    out["sig_fix_lead"] = commit["lead_repair"] | title["lead_repair"]
    out["sig_fix_branch"] = out["branch_fix"] & ~revert_branch
    out["sig_file_comment"] = out["pr_file_comments"] > 0
    out["sig_changes_requested"] = out["pr_changes_requested"] > 0
    out["sig_fix_mention"] = (commit["mention"] | title["mention"]) & ~out["sig_fix_lead"]

    out["maintenance"] = out["msg_maintenance"] | out["event_source_bump"]
    out["workflow_share"] = out["files_changed"].map(workflow_share)
    out["in_scope"] = ~(out["workflow_share"] < SCOPE_SHARE)  # unknown share counts as in scope
    return out


def build_signals(versions: pd.DataFrame) -> pd.DataFrame:
    """Everything up to the signals in one call: version pairs, the three joins to the fetched data, final_signals."""
    return final_signals(attach_runs(attach_conversations(attach_commits(build_pairs(versions)))))


# --------------------------------------------------------------------------------------
# additional signals: measured, not part of the repair score yet
# --------------------------------------------------------------------------------------

# prohibitions and emphasis added to a prompt: what people write after the agent did something unwanted
GUARDRAIL = re.compile(
    r"\b(?:do not|don't|never|must not|mustn't|should not|shouldn't|under no circumstances|not allowed|prohibited)\b",
    re.IGNORECASE,
)
EMPHASIS = re.compile(r"\b(?:IMPORTANT|CRITICAL|WARNING|NEVER|MUST NOT|DO NOT)\b")  # upper case only
# explanations in the body of a commit message (below the first line)
BODY_CUE = re.compile(
    r"\b(?:(?:was|were|is|are|kept|keeps) failing|fail(?:s|ed)? (?:with|because|when|due)|caus(?:ed|es|ing)|due to|because|"
    r"broke|didn't work|did not work|doesn't work|does not work|no longer|root cause|regression)\b",
    re.IGNORECASE,
)
# headline wording for a reaction that is not called a fix
CORRECTIVE_LEAD = re.compile(
    r"^(?:disabl(?:e|es|ed|ing)|stop(?:s|ped|ping)?|prevent(?:s|ed|ing)?|increas(?:e|es|ed|ing)|rais(?:e|es|ed|ing)|"
    r"reduc(?:e|es|ed|ing)|lower(?:s|ed|ing)?|extend(?:s|ed|ing)?|harden(?:s|ed|ing)?|guard(?:s|ed|ing)?|"
    r"restrict(?:s|ed|ing)?|tighten(?:s|ed|ing)?|address(?:es|ed|ing)?)\b",
    re.IGNORECASE,
)
CORRECTIVE_ANY = re.compile(r"\b(?:to avoid|to prevent|avoid(?:s|ed|ing)?|prevent(?:s|ed|ing)?|instead of)\b", re.IGNORECASE)
BUG_LABEL = re.compile(r"\b(?:bug|bugfix|regression|defect|incident|hotfix)\b", re.IGNORECASE)
COMPILER_VERSION = r'(?:"compiler_version":"|GH_AW_VERSION: )v?(\d+\.\d+\.\d+)'

WAVE_REPOS = 5  # an added config line is a wave when at least this many repositories add it ...
WAVE_DAYS = 7  # ... within this many days of each other
AFTER_BUMP_DAYS = 7

ADDITIONAL_SIGNALS: dict[str, str] = {
    "add_red_to_green": "the workflow's own run failed on the previous edit and passes on this one",
    "add_failure_streak": "the workflow's own run failed on this edit and on the previous one",
    "add_run_cancelled": "a run of the workflow on this commit was cancelled",
    "add_run_retried": "a run of the workflow on this commit is a second or later attempt",
    "add_agent_job_failed": "an agentic-workflow job failed on the commit, with no failed run tied to this file",
    "add_guardrail": "the edit adds more prohibitions or upper-case warnings to the prompt than it removes",
    "add_body_cue": "the commit message body explains a problem (was failing, caused, due to, because ...)",
    "add_corrective": "the headline reacts without saying fix (disable, stop, increase, to avoid, instead of ...)",
    "add_bug_label": "the pull request has a bug / regression label",
    "add_review_problem": "a person's review comment on the workflow file uses a failure or defect word",
    "add_upstream_wave": f"an added config line was added by {WAVE_REPOS}+ repositories within {WAVE_DAYS} days",
    "add_after_compiler_bump": f"within {AFTER_BUMP_DAYS} days after the file's compiler version changed",
    "add_stale_lock": "the config changed but the compiled lock file is byte-identical to the previous version's",
}
ADDITIONAL = list(ADDITIONAL_SIGNALS)


def _wave_pairs(signals: pd.DataFrame) -> pd.Series:
    """True for pairs that add a config line which WAVE_REPOS+ repositories add within WAVE_DAYS days."""
    rows = signals[["repo_full_name", "committed_at", "fm_added_lines"]].explode("fm_added_lines").dropna()
    rows["line"] = rows["fm_added_lines"].astype(str).str.strip()
    # only "key: value" lines: bare structure (with:, env:, }, fi) and template pins say nothing about a shared change
    rows = rows[rows["line"].str.match(r"[\w.-]+:\s+\S") & ~rows["line"].str.startswith("source:")]
    rows["day"] = (rows["committed_at"] - rows["committed_at"].min()).dt.total_seconds() / 86400
    hit = pd.Series(False, index=signals.index)
    for _, group in rows.groupby("line"):
        if group["repo_full_name"].nunique() < WAVE_REPOS:
            continue
        days = group["day"].to_numpy()
        repos = group["repo_full_name"].to_numpy()
        for i, index in enumerate(group.index):
            near = abs(days - days[i]) <= WAVE_DAYS
            if len(set(repos[near])) >= WAVE_REPOS:
                hit[index] = True
    return hit


def additional_signals(signals: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """signals (from build_signals) with one boolean add_* column per ADDITIONAL_SIGNALS entry.

    These are measured next to the repair score, not inside it: none of them has a weight yet.
    Also adds compiler_version and compiler_changed (the lock file's compiler differs from the
    previous version's). "Previous" always means the previous pair of the same workflow file.
    """
    out = signals.sort_values(["source_markdown_file_history_id", "step"]).copy()
    by_file = out.groupby("source_markdown_file_history_id")

    # runs
    failed_before = by_file["own_run_failed"].shift(1).eq(True)
    out["add_red_to_green"] = failed_before & (out["own_runs"] > 0) & ~out["own_run_failed"]
    out["add_failure_streak"] = failed_before & out["own_run_failed"]
    out["add_run_cancelled"] = out["own_runs_cancelled"] > 0
    out["add_run_retried"] = out["own_runs_retried"] > 0
    out["add_agent_job_failed"] = (out["agent_jobs_failed"] > 0) & ~out["own_run_failed"]

    # text of the edit and of the commit
    def guardrails(lines: object) -> int:
        return sum(bool(GUARDRAIL.search(line) or EMPHASIS.search(line)) for line in lines)

    out["add_guardrail"] = out["body_added_lines"].map(guardrails) > out["body_removed_lines"].map(guardrails)
    body = out["message"].str.split("\n", n=1).str[1].fillna("")
    out["add_body_cue"] = body.map(lambda text: bool(BODY_CUE.search(text)))

    def corrective(text: str) -> bool:
        rest = text[HEAD_LEAD.match(text).end():]
        typed = COMMIT_TYPE.match(rest)
        rest = rest[typed.end():] if typed else rest
        return bool(CORRECTIVE_LEAD.match(rest) or CORRECTIVE_ANY.search(rest))

    first_line = out["message"].str.split("\n").str[0].fillna("")
    out["add_corrective"] = first_line.map(corrective) | out["pr_title"].map(corrective)
    out["add_bug_label"] = out["pr_labels"].map(lambda labels: bool(BUG_LABEL.search(labels)))
    out["add_review_problem"] = out["pr_file_problem_comments"] > 0

    # across repositories, and the compiled file
    out["add_upstream_wave"] = _wave_pairs(out)
    lock = tables["lock_file_snapshot"].set_index("source_markdown_file_version_id")
    version = lock["content"].str.extract(COMPILER_VERSION)[0]
    out["compiler_version"] = out["source_markdown_file_version_id"].map(version).fillna("").astype(str)
    before = out["previous_version_id"].map(version).fillna("").astype(str)
    out["compiler_changed"] = out["compiler_version"].ne(before) & out["compiler_version"].ne("") & before.ne("")
    last_bump = out["committed_at"].where(out["compiler_changed"]).groupby(out["source_markdown_file_history_id"]).ffill()
    since = (out["committed_at"] - last_bump).dt.total_seconds() / 86400
    out["add_after_compiler_bump"] = ~out["compiler_changed"] & since.le(AFTER_BUMP_DAYS)
    sha = lock["file_sha"]
    # the lock file records a hash of the config, so a config change has to change it; a prompt-only edit need not
    config_changed = (out["fm_added"] + out["fm_removed"]) > 0
    out["add_stale_lock"] = config_changed & out["source_markdown_file_version_id"].map(sha).eq(out["previous_version_id"].map(sha))
    return out.loc[signals.index]


def repair_score(
    signals: pd.DataFrame,
    weights: dict[str, float] = SIGNAL_WEIGHTS,
    scope_discount: float = SCOPE_DISCOUNT,
    maintenance_discount: float = MAINTENANCE_DISCOUNT,
    family_blend: float = FAMILY_BLEND,
) -> pd.Series:
    """Repair evidence s in [0, 1) for each pair: signals blended within a family, noisy-OR across families.

        m_f = max over the signals i of family f of (w_i * x_i)        the strongest signal
        a_f = 1 - prod over i in f of (1 - w_i * x_i)                  all signals, as if independent
        e_f = m_f + family_blend * (a_f - m_f)
        s   = (1 - prod_f (1 - e_f)) * (1 - maintenance_discount * maintenance)

    w_i is the signal's weight, multiplied by scope_discount for TEXT_SIGNALS on an out-of-scope
    commit; x_i is 1 when signal i fired. Signals of one family partly repeat one piece of evidence,
    so a second one adds only family_blend of what an independent signal would (0: nothing, the
    strongest alone; 1: in full). Signals of different families add in full. No signal gives 0.
    """
    in_scope = signals["in_scope"].to_numpy(bool)
    missed = np.ones(len(signals))
    for names in SIGNAL_FAMILIES.values():
        strongest = np.zeros(len(signals))
        none_fired = np.ones(len(signals))
        for name in names:
            effective = np.where(in_scope | (name not in TEXT_SIGNALS), weights[name], weights[name] * scope_discount)
            evidence = effective * signals[name].to_numpy(float)
            strongest = np.maximum(strongest, evidence)
            none_fired *= 1 - evidence
        missed *= 1 - (strongest + family_blend * ((1 - none_fired) - strongest))
    score = (1 - missed) * (1 - maintenance_discount * signals["maintenance"].to_numpy(float))
    return pd.Series(score, index=signals.index, name="repair_score")


def family_evidence(
    signals: pd.DataFrame,
    family: str,
    weights: dict[str, float] = SIGNAL_WEIGHTS,
    scope_discount: float = SCOPE_DISCOUNT,
    family_blend: float = FAMILY_BLEND,
) -> np.ndarray:
    """e_f of one family for each pair, as in repair_score: strongest signal + family_blend of the rest."""
    in_scope = signals["in_scope"].to_numpy(bool)
    strongest = np.zeros(len(signals))
    none_fired = np.ones(len(signals))
    for name in SIGNAL_FAMILIES[family]:
        effective = np.where(in_scope | (name not in TEXT_SIGNALS), weights[name], weights[name] * scope_discount)
        evidence = effective * signals[name].to_numpy(float)
        strongest = np.maximum(strongest, evidence)
        none_fired *= 1 - evidence
    return strongest + family_blend * ((1 - none_fired) - strongest)


def caused_score(
    signals: pd.DataFrame,
    weights: dict[str, float] = SIGNAL_WEIGHTS,
    scope_discount: float = SCOPE_DISCOUNT,
    maintenance_discount: float = MAINTENANCE_DISCOUNT,
    family_blend: float = FAMILY_BLEND,
    gamma: float = RATE_GAMMA,
    horizon: int = CAUSE_HORIZON,
) -> pd.Series:
    """Evidence c in [0, 1) that each edit caused trouble: its own outcome, plus repairs that follow it in the file.

    repair_score asks "was this edit a repair?", which is evidence about the version before it.
    caused_score points every signal at the edit that did the damage:

        own_t   = 1 - prod over f in OWN_FAMILIES of (1 - e_f(t))        its own run failed, reviewers objected
        later_j = e_stated(j) * (1 - maintenance_discount * maintenance_j)   edit j says it repairs or reverts
        c_t     = 1 - (1 - own_t) * prod over k = 1..horizon of (1 - gamma**k * later_(t+k))

    e_f is the family evidence of repair_score (family_evidence). t+k is the k-th following edit of
    the same workflow file: a repair right after t is most likely about t, one k edits later counts
    gamma**k of that. The maintenance discount applies to the later repair's wording only; an edit
    whose own run failed keeps that evidence even when it is a maintenance edit.
    A file's last edit has no following edits, so only own_t can speak for it.
    Returns the score indexed like signals; signals is not changed.
    """
    own_missed = np.ones(len(signals))
    for family in OWN_FAMILIES:
        own_missed *= 1 - family_evidence(signals, family, weights, scope_discount, family_blend)
    later = np.zeros(len(signals))
    for family in LATER_FAMILIES:
        later = 1 - (1 - later) * (1 - family_evidence(signals, family, weights, scope_discount, family_blend))
    later *= 1 - maintenance_discount * signals["maintenance"].to_numpy(float)

    position = pd.Series(np.arange(len(signals)), index=signals.index)
    missed = own_missed.copy()
    ordered = signals.sort_values(["source_markdown_file_history_id", "step"])
    for _, group in ordered.groupby("source_markdown_file_history_id", sort=False):
        rows = position.loc[group.index].to_numpy()  # this file's edits, in order
        for k in range(1, min(horizon, len(rows) - 1) + 1):
            missed[rows[:-k]] *= 1 - gamma**k * later[rows[k:]]
    return pd.Series(1 - missed, index=signals.index, name="caused_score")


def error_rate(
    pairs: pd.DataFrame,
    scale_days: float | None = None,
    prior: float = RATE_PRIOR,
    score: str = "repair_score",
    gamma: float = RATE_GAMMA,
) -> pd.DataFrame:
    """Decayed repair rate per workflow file, looking back and looking forward.

    For pair t of a file, with r0 = mean score and k the weight of an edit some steps away:
      k = gamma ** (number of edits between the two)                the default: decay per edit
      k = exp(-days between the two / scale_days)                   when scale_days is given: decay per day
      past_evidence   N_t = sum over j <= t of s_j * k
      past_edits      D_t = sum over j <= t of k
      error_rate      r_t = (N_t + prior * r0) / (D_t + prior)      repairs per recent edit
      repair_per_day  N_t / scale_days                              repairs per recent day (NaN with decay per edit)
      future_evidence F_t, future_edits G_t: the same sums over j > t
      future_rate     y_t = (F_t + prior * r0) / (G_t + prior)      the prediction target
      future_pairs    pairs of this file after t
      days_to_end     days from tau_t to the last commit in the whole table
    Computed in one forward and one backward pass per file, with k1 the weight of one step:
      N_t = s_t + N_(t-1) * k1,   F_t = k1 * (s_(t+1) + F_(t+1))
    With decay per edit, G_t depends only on how many edits follow, so future_rate is a weighted
    mean of the coming scores (weights gamma, gamma^2, ...), pulled toward r0 by the prior.
    Returns these columns indexed like pairs; pairs is not changed.
    """
    r0 = float(pairs[score].mean())
    end = pairs["committed_at"].max()
    columns = ["past_evidence", "past_edits", "future_evidence", "future_edits", "future_pairs"]
    out = pd.DataFrame(0.0, index=pairs.index, columns=columns)

    ordered = pairs.sort_values(["source_markdown_file_history_id", "step"])
    for _, group in ordered.groupby("source_markdown_file_history_id", sort=False):
        s = group[score].to_numpy(float)
        days = (group["committed_at"] - group["committed_at"].iloc[0]).dt.total_seconds().to_numpy() / 86400
        n = len(s)
        # decay[i]: from pair i to pair i + 1
        decay = np.full(n - 1, gamma) if scale_days is None else np.exp(-np.diff(days) / scale_days)
        past_n, past_d, future_f, future_g = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
        past_n[0], past_d[0] = s[0], 1.0
        for i in range(1, n):
            past_n[i] = s[i] + past_n[i - 1] * decay[i - 1]
            past_d[i] = 1.0 + past_d[i - 1] * decay[i - 1]
        for i in range(n - 2, -1, -1):
            future_f[i] = decay[i] * (s[i + 1] + future_f[i + 1])
            future_g[i] = decay[i] * (1.0 + future_g[i + 1])
        out.loc[group.index, columns] = np.column_stack([past_n, past_d, future_f, future_g, np.arange(n - 1, -1, -1)])

    out["error_rate"] = (out["past_evidence"] + prior * r0) / (out["past_edits"] + prior)
    out["repair_per_day"] = out["past_evidence"] / scale_days if scale_days is not None else np.nan
    out["future_rate"] = (out["future_evidence"] + prior * r0) / (out["future_edits"] + prior)
    out["future_pairs"] = out["future_pairs"].astype(int)
    out["days_to_end"] = (end - pairs["committed_at"]).dt.total_seconds() / 86400
    return out


# --------------------------------------------------------------------------------------
# bad state: which versions of a workflow were broken (research/error_signals_and_bad_state.md)
# --------------------------------------------------------------------------------------

# Where a failed run of a compiled agentic workflow broke, read from its first failing job.
# gh-aw compiles every workflow into the same jobs, in this order.
FAIL_STAGE_OF_JOB = {
    "pre_activation": "gate",  # role / trigger / stop-time checks before the agent is started
    "activation": "gate",
    "agent": "agent",  # the agent session itself
    "detection": "outputs",  # threat detection on what the agent produced
    "safe_outputs": "outputs",  # writing the agent's issues / comments / PRs back to GitHub
    "conclusion": "outputs",
}
FAIL_STAGE_ORDER = ["gate", "agent", "outputs", "infra", "unknown"]
# infra: a failed job outside the compiled agent pipeline (push_repo_memory, uploads, ...);
# unknown: the run failed but none of its jobs was recorded as failed.
STATE_STAGES = {"gate", "agent", "outputs", "unknown"}  # stages that count as the workflow being broken
# stated signals strong enough to say the version before them was broken (sig_fix_mention is left out:
# in a headline it is mostly a workflow's name, see report_analysis.ipynb section 6)
STATED_REPAIR = ["sig_revert", "sig_fix_lead", "sig_fix_branch"]


def run_failure_detail(pairs: pd.DataFrame) -> pd.DataFrame:
    """Per pair (after attach_runs): how much of its own workflow's runs failed, and where.

    own_fail_share  own_runs_failed / own_runs (NaN when no own run ran)
    own_fail_stage  the earliest stage (FAIL_STAGE_ORDER) at which any failed own run broke, "" when none failed
    One failure among many runs on the same commit still sets own_run_failed; the share says how typical it was.
    Returns these columns indexed like pairs.
    """
    keys = ["repo_full_name", "commit_sha"]
    runs = github_fetch.load("runs")
    out = pd.DataFrame(index=pairs.index)
    out["own_fail_share"] = (pairs["own_runs_failed"] / pairs["own_runs"].where(pairs["own_runs"] > 0)).astype(float)
    out["own_fail_stage"] = ""
    if runs.empty or not pairs["own_run_failed"].any():
        return out

    failed = runs[runs["kind"].eq("workflow_run") & runs["conclusion"].isin(FAILED)]
    failed = failed[[*keys, "workflow_path", "run_id"]].rename(columns={"workflow_path": "lock_path"})
    # a check run's url is .../actions/runs/<workflow run id>/job/<id>: that ties each failed job to its run
    jobs = runs[runs["kind"].eq("check_run") & runs["conclusion"].isin(FAILED)]
    jobs = pd.DataFrame(
        {
            "run_id": pd.to_numeric(jobs["url"].str.extract(r"/actions/runs/(\d+)/")[0], errors="coerce"),
            "stage": jobs["name"].map(FAIL_STAGE_OF_JOB).fillna("infra"),
        }
    ).dropna(subset=["run_id"])
    rank = {stage: i for i, stage in enumerate(FAIL_STAGE_ORDER)}
    jobs["rank"] = jobs["stage"].map(rank)
    run_rank = jobs.groupby("run_id")["rank"].min()
    failed = failed.assign(rank=failed["run_id"].map(run_rank).fillna(rank["unknown"]))

    target = pairs.loc[pairs["own_run_failed"], [*keys, "path"]].assign(lock_path=lambda d: d["path"].map(lock_path))
    target = target.reset_index().merge(failed, on=[*keys, "lock_path"], how="left")
    earliest = target.groupby("index")["rank"].min()
    out.loc[earliest.index, "own_fail_stage"] = earliest.map(lambda r: FAIL_STAGE_ORDER[int(r)] if r == r else "unknown")
    return out


LIVE_END = pd.Timestamp("2026-06-28", tz="UTC")  # end of the window util/workflow_runs_fetch.py covers
LIVE_FAIL_SHARE = 0.5  # bad_live: at least this share of a version's live runs failed


def live_run_table(versions: pd.DataFrame) -> pd.DataFrame:
    """Every fetched run of a GHAW-H workflow on its default branch, tied to the version live when it ran.

    Uses data/repo_github_activity/workflow_runs/ (util/workflow_runs_fetch.py). A run belongs to a version when
      - its head commit is the commit that created the version (match "sha"), else
      - the version is the file's latest one that had landed on the default branch when the run was created
        (match "time"; landed = the PR's merge time when the commit came through a PR, else the commit time).
    Runs on other branches test a proposed change, not the live version, and are dropped.
    Columns: the run's fields plus source_markdown_file_version_id, match, and ran / failed / cancelled flags.
    """
    runs = github_fetch.load("workflow_runs")
    columns = [*github_fetch.WORKFLOW_RUN_FIELDS, "source_markdown_file_version_id", "match", "ran", "failed", "cancelled"]
    if runs.empty:
        return pd.DataFrame(columns=columns)
    runs = runs[runs["head_branch"].eq(runs["default_branch"])].copy()
    runs["created"] = pd.to_datetime(runs["created_at"], utc=True)

    commits = github_fetch.load("commits")
    merged = commits.drop_duplicates(["repo_full_name", "commit_sha"]).set_index(["repo_full_name", "commit_sha"])["pr_merged_at"]
    v = versions[["source_markdown_file_version_id", "repo_full_name", "path", "commit_sha", "committed_at"]].copy()
    for column in ("repo_full_name", "path", "commit_sha"):  # Arrow strings in the GHAW-H tables, object in the CSVs
        v[column] = v[column].astype(object)
    v["workflow_path"] = v["path"].map(lock_path)
    keys = pd.MultiIndex.from_frame(v[["repo_full_name", "commit_sha"]])
    merge_time = pd.to_datetime(merged.reindex(keys).to_numpy(), utc=True)
    v["landed"] = v["committed_at"].where(~(merge_time > v["committed_at"].to_numpy()), merge_time)

    by_sha = runs.merge(
        v[["repo_full_name", "workflow_path", "commit_sha", "source_markdown_file_version_id"]],
        left_on=["repo_full_name", "workflow_path", "head_sha"], right_on=["repo_full_name", "workflow_path", "commit_sha"],
        how="left",
    ).drop(columns="commit_sha")
    exact = by_sha["source_markdown_file_version_id"].notna()

    rest = by_sha[~exact].drop(columns="source_markdown_file_version_id").sort_values("created")
    by_time = pd.merge_asof(
        rest, v[["repo_full_name", "workflow_path", "landed", "source_markdown_file_version_id"]].sort_values("landed"),
        left_on="created", right_on="landed", by=["repo_full_name", "workflow_path"], direction="backward",
    ).drop(columns="landed")
    out = pd.concat([by_sha[exact].assign(match="sha"), by_time.assign(match="time")], ignore_index=True)
    out = out.dropna(subset=["source_markdown_file_version_id"])  # runs before the file's first version landed
    out["source_markdown_file_version_id"] = out["source_markdown_file_version_id"].astype(int)
    out["failed"] = out["conclusion"].isin(FAILED)
    out["ran"] = out["failed"] | out["conclusion"].eq("success")
    out["cancelled"] = out["conclusion"].eq("cancelled")
    return out[columns]


def attach_live_runs(pairs: pd.DataFrame, live: pd.DataFrame) -> pd.DataFrame:
    """Per pair, the runs of its version while it was live (live from live_run_table).

    live_runs / live_runs_failed / live_runs_cancelled  counts (ran = success or FAILED)
    live_fail_share   live_runs_failed / live_runs (NaN when no live run ran)
    live_days         days the version was live: to the next edit, or to LIVE_END for the last version
    Returns these columns indexed like pairs.
    """
    counts = live.groupby("source_markdown_file_version_id")[["ran", "failed", "cancelled"]].sum()
    counts.columns = ["live_runs", "live_runs_failed", "live_runs_cancelled"]
    out = pairs[["source_markdown_file_version_id"]].join(counts, on="source_markdown_file_version_id").drop(
        columns="source_markdown_file_version_id"
    )
    out = out.fillna(0).astype(int)
    out["live_fail_share"] = out["live_runs_failed"] / out["live_runs"].where(out["live_runs"] > 0)
    ordered = pairs.sort_values(["source_markdown_file_history_id", "step"])
    next_commit = ordered.groupby("source_markdown_file_history_id")["committed_at"].shift(-1).fillna(LIVE_END)
    out["live_days"] = ((next_commit - ordered["committed_at"]).dt.total_seconds() / 86400).loc[pairs.index]
    return out


def bad_state_labels(signals: pd.DataFrame) -> pd.DataFrame:
    """Per pair (after final_signals): was the version this edit produced broken?

    A pair stands for the version it creates, which is live until the file's next edit. Two kinds of evidence,
    each tied to that version (and not to the edit that produced it):
      bad_observed  the version's own workflow failed when it ran on this commit, at a stage in STATE_STAGES
                    (needs run_failure_detail's own_fail_stage; infra-only failures do not count)
      bad_stated    the file's next edit is a stated repair (STATED_REPAIR) in scope: the author says this
                    version needed fixing. 34 of the 40 reverts quote the edit they undo, and it is always
                    the immediately preceding one, so this also covers reverts.
      bad_state     either of them
      observable    a label could have fired: an own run ran on the commit, or the file has a next edit.
                    The last version of a file with no run recorded is unobservable, not good.
      next_gap_days days until the next edit (NaN for the last version): how long a bad state lasted at most
    With the attach_live_runs columns present, three more, from every run while the version was live:
      bad_live            at least LIVE_FAIL_SHARE of its live runs failed (no stage: the run history has no jobs)
      bad_state_live      bad_observed, bad_stated or bad_live
      observable_live     observable, or the version had a live run
    These look at the next edit or at later runs, so they are prediction targets, never model inputs.
    The repair score is not used here: it adds the stated signals of an edit to the run outcome of the same edit,
    which describe two different versions (stated repairs follow failures; they do not coincide with them).
    """
    if "own_fail_stage" not in signals.columns:
        raise KeyError("own_fail_stage missing: join run_failure_detail(signals) before calling bad_state_labels")
    ordered = signals.sort_values(["source_markdown_file_history_id", "step"])
    by_file = ordered.groupby("source_markdown_file_history_id")
    stated = ordered[STATED_REPAIR].any(axis=1) & ordered["in_scope"]
    next_stated = stated.groupby(ordered["source_markdown_file_history_id"]).shift(-1)
    has_next = next_stated.notna()

    out = pd.DataFrame(index=ordered.index)
    out["bad_observed"] = ordered["own_run_failed"] & ordered["own_fail_stage"].isin(STATE_STAGES)
    out["bad_stated"] = next_stated.eq(True)
    out["bad_state"] = out["bad_observed"] | out["bad_stated"]
    out["observable"] = (ordered["own_runs"] > 0) | has_next
    out["next_gap_days"] = by_file["gap_days"].shift(-1)
    if "live_runs" in ordered.columns:
        out["bad_live"] = ordered["live_fail_share"].ge(LIVE_FAIL_SHARE)
        out["bad_state_live"] = out["bad_state"] | out["bad_live"]
        out["observable_live"] = out["observable"] | (ordered["live_runs"] > 0)
    return out.loc[signals.index]


def build_histories(versions: pd.DataFrame, pairs: pd.DataFrame) -> pd.DataFrame:
    """One row per workflow file: how long it is and what happened to it."""
    by_file = versions.groupby("source_markdown_file_history_id")
    histories = pd.DataFrame(
        {
            "repo_full_name": by_file["repo_full_name"].first(),
            "path": by_file["path"].last(),
            "versions": by_file.size(),
            "first_commit": by_file["committed_at"].min(),
            "last_commit": by_file["committed_at"].max(),
        }
    )
    histories["span_days"] = (histories["last_commit"] - histories["first_commit"]).dt.total_seconds() / 86400

    if len(pairs):
        lines = pairs[["body_added", "body_removed", "fm_added", "fm_removed"]].sum(axis=1)
        per_file = pairs.assign(lines=lines).groupby("source_markdown_file_history_id")
        summary = per_file.agg(
            pairs=("step", "size"),
            median_gap_days=("gap_days", "median"),
            changed_lines=("lines", "sum"),
            **{f"{event}_events": (f"event_{event}", "sum") for event in EVENTS},
            **{f"{category}_added": (f"{category}_added", "sum") for category in CATEGORIES},
        )
        histories = histories.join(summary)
    count_columns = [c for c in histories.columns if c.endswith(("_events", "_added")) or c in ("pairs", "changed_lines")]
    histories[count_columns] = histories[count_columns].fillna(0).astype(int)
    return histories.reset_index()


def table_path(name: str) -> Path:
    return PROCESSED_DIR / f"{name}.parquet"


def save_table(table: pd.DataFrame, name: str) -> Path:
    """Write data/processed/<name>.parquet in one move; returns the path."""
    path = table_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    table.to_parquet(tmp, index=False)
    tmp.replace(path)
    return path


def load_table(name: str) -> pd.DataFrame:
    path = table_path(name)
    if not path.is_file():
        raise FileNotFoundError(f"{path} not found: run notebooks/repair_score.ipynb first")
    return pd.read_parquet(path)
