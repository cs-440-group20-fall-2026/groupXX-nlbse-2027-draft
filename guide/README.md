# Guide: the data and the error-token analysis

Short summaries of what the data is, what we added from GitHub, and what the error-token analysis showed.
Numbers are copied from the sources named at the top of each page; nothing here is computed fresh.

| Page | Covers |
| --- | --- |
| [01_dataset.md](01_dataset.md) | GHAW-H: tables, the three texts per version, versions and edits |
| [02_github_data.md](02_github_data.md) | what we fetched from GitHub, coverage, where it is on disk |
| [03_error_tokens.md](03_error_tokens.md) | the vocabulary: 30 tokens, 6 phrases, the two exclusions |
| [04_token_presence.md](04_token_presence.md) | presence of every token in prompt, config and lock, before and after the exclusions |
| [05_token_findings.md](05_token_findings.md) | what the hits are, and why tokens are not used as error signals |

Related: `../ERROR_TOKENS.md` (every regex, by code file), `../CONTENTS.md` (where the code is).

## The numbers in one table

| | |
| --- | --- |
| Dataset | GHAW-H v0.1.2 |
| Repositories | 262 |
| Workflow files | 604 |
| Versions | 2,820 |
| Edits (consecutive versions of one file) | 2,216 in 406 files |
| Period | 2025-10-03 to 2026-06-27 |
| Commits fetched | 2,001 in 261 repositories |
| PR comments and reviews fetched | 9,618 on 1,167 PRs |
| Check runs and workflow runs fetched | 274,384 rows |
| Run history fetched | 673,814 runs of 340 workflow files |
| Error vocabulary | 30 tokens + 6 phrases, 4 categories |
| Lock files containing "error", raw | 100.0% |
| Lock files containing "error", after both exclusions | 18.4% |
| Prompts containing "fix", after exclusions | 57.4% |

## The story in five lines

- the dataset holds file versions, with no record of whether a version worked
- first try: look for error words in the files
- raw result: nearly every lock file "has an error"; that is the file format, not 2,820 broken workflows
- two exclusions remove syntax and compiler output; what is left is text *about* errors (instructions, workflow names, error handling)
- so the error signal comes from outside the file: commits, pull requests and runs fetched from GitHub
