---
description: Run QC and visually review the selected clips
argument-hint: "<job_id>"
---
Load the `clip-pipeline` skill. Run `./scripts/autoclipping.sh qc "$1"`.

Read `output/$1/qc_summary.md`, `output/$1/qc.json`, and each `contact.jpg`. Apply `references/qc-checklist.md`.

Report: pass/warn/fail per clip, any crop/caption/hook issues, and the exact next action. Do not post anything.
