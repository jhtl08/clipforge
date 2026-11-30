---
description: Render exactly the selected clips and run QC
argument-hint: "<job_id>"
---
Load the `clip-pipeline` skill. Confirm that `jobs/$1/selection.json` exists and contains my chosen IDs. Do not add or remove IDs.

Run:

```bash
./scripts/autoclipping.sh render "$1"
./scripts/autoclipping.sh qc "$1"
```

Then show the QC summary, the output folder, and the contact sheets. If QC fails, list the failures and the fix; do not claim success.
