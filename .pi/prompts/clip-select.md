---
description: Record my selected clip IDs and optional rationale
argument-hint: "<job_id> <id,id,...> [rationale]"
---
Load the `clip-pipeline` skill. My selection is `$2` and my reason is `${3:-}`.

Run:

```bash
./scripts/autoclipping.sh select "$1" --ids "$2" --rationale "${3:-}"
```

Then:

- Read `jobs/$1/selection.json`.
- If I gave a reason or tags, keep them.
- The hook is the candidate's raw opening. Override `hook_text` only if I ask.
- Do not change the selected IDs.
- Show the selection and ask whether to render.
