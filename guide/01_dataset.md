# 1. The dataset: GHAW-H

Sources: `research/notes.md`, `notebooks/report_analysis.ipynb` (section 1), `util/ghaw_data.py`.

- GHAW-H v0.1.2 (`pavtch/GHAW-H` on Hugging Face): every version of every agentic workflow source file in 262 repositories
- early adopters of GitHub Agentic Workflows (gh-aw)
- 2025-10-03 to 2026-06-27
- not in git: `python -m util.download_data` puts the tables in `data/`

## Size

| | Count |
| --- | ---: |
| Repositories | 262 |
| Workflow files | 604 |
| Versions | 2,820 |
| Files with one version only | 198 |
| Files with two or more versions | 406 |
| Edits | 2,216 |

- check: 2,820 versions − 604 first versions = 2,216 edits; 604 − 198 = 406 files with an edit

## Tables

| Table | Holds |
| --- | --- |
| `repository` | one row per repository |
| `source_markdown_file_history` | one row per workflow file |
| `source_markdown_file_version` | one row per version of a file: commit SHA, commit time, path |
| `source_markdown_file_snapshot` | the text of a version: prompt body and frontmatter |
| `lock_file_snapshot` | the compiled lock file of a version |

## Three texts per version

| Text | Column | What it is | Written by |
| --- | --- | --- | --- |
| prompt | `body` | the Markdown instructions for the agent | a person, often from a template |
| config | `frontmatter` | YAML: triggers, tools, permissions, limits | a person |
| lock | `content` | the compiled workflow (`.lock.yml`) | the compiler |

## The unit: the edit

- an edit = two consecutive versions of one workflow file
- 65% of edits change 10 lines or fewer
- 56% of edits touch only the config
- many files start as a copy of a file in another repository, so a copy and its original must stay on the same side of any train / test split

## What is missing

- no outcome: nothing says whether a version worked
- no commit message, pull request, review or run result
- these are what [02_github_data.md](02_github_data.md) adds
