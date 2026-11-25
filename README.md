# groupXX-nlbse-2027-draft

NLBSE Challenge focused on agent coding workflows over time, focused on identifying error/negative outcome tracks
https://nlbse2027.github.io/

Our approach best fits in to the [GitHub Agentic Workflows Challenge](https://pavt.github.io/GHAW-H/calls/nlbse-2027-ghaw-challenge/)

Data Repository
https://pavt.github.io/GHAW-H/

Helpful in understanding format: https://pavt.github.io/GHAW-H/assets/GHAW-H.pdf?v=420906b

Directories
- `notebooks/report_analysis.ipynb`: error keywords, what we excluded, and the error signals we use
- `notebooks/repair_score.ipynb`: repair score per edit and error rate over time
- `notebooks/`: earlier notebooks (`_ghaw_old/` = original GHAW-H repo notebooks)
- `util/`: helpers (download and loading, error tokens, GitHub fetches, preprocessing, model input features)
- `research/notes.md`: where the project stands
- `research/repair_score_notes.md`: how the repair score and error rate are defined
- `data/`: the fetched GitHub CSVs (`data/repo_github_activity/`) and the scored edits table are in git; the GHAW-H tables are not (`python -m util.download_data`)
