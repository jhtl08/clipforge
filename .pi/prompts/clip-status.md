---
description: Show a AutoClipping Tool job's stage status and next action
argument-hint: "<job_id>"
---
Load the `clip-pipeline` skill if needed. Run `./scripts/autoclipping.sh status "$1"` and summarize:

- which stages are done/pending;
- candidate count and selection count;
- whether QC/posting exist;
- the next command to run.

Keep it short. Do not run destructive cleanup.
