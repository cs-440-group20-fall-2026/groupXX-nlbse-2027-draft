# Problem Framing, Research Questions, and Negative-Outcome Tracks

> **Note:** this is our early draft from the start of the project. The final research questions are in the report (Section I): RQ1 signals vs noise, RQ2 persistence and RQ3 intervention and benefits.

## Overview
For the NLBSE 2027 GitHub Agentic Workflows challenge using **GHAW-H** (`pavtch/GHAW-H`), we examined how error, defect, repair, and marker signals appear across workflow versions over time.

## Research Questions
- **RQ1 (Boilerplate & Prompt Noise):** How much do config settings, compiler/lock boilerplate, and generic workflow prompt instructions inflate token matches compared to actual workflow issues?
- **RQ2 (Longitudinal Change):** How do error/failure/defect signals and repair signals change across consecutive versions (`source_markdown_file_version`)?
- **RQ3 (Negative-Outcome Tracks):** Which longitudinal patterns—such as recurring failures, repair churn, or unresolved error states at the end of a history—characterize negative workflow outcomes?

## Candidate Negative-Outcome Tracks (Plain English)
1. **Error Emergence & Persistence:** Failure, defect, or error signals appear in a version and persist across later versions without clear resolution.
2. **Repair Churn / Re-occurrence:** A fix or repair is introduced, followed again by failure/defect signals or another repair cycle.
3. **Unresolved / Stalled End:** A workflow history ends while error or repair signals are still active.

## Threats to Validity
- **Keyword/Instruction Ambiguity:** Regex token hits can match config flags, compiler boilerplate, or general prompt instructions rather than real failures.
- **Snapshot vs. Runtime Logs:** GHAW-H captures workflow file versions and lock snapshots rather than full execution logs for every run.
