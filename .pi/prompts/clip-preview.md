---
description: Render low-res previews and show the review gallery
argument-hint: "<job_id>"
---
Load the `clip-pipeline` skill. Run:

```bash
./scripts/autoclipping.sh preview "$1" --top 20
```

Then give me the host path to `jobs/$1/previews/index.html` and a compact candidate table (ID, time, duration, score, first line, preview file). Do not select anything.
