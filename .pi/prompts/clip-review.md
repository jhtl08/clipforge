---
description: Present Jev candidates and ask which clips to cut
argument-hint: "<job_id>"
---
Load the `clip-pipeline` skill.

1. Read `jobs/$1/candidates.md` and `jobs/$1/candidates.json`.
2. Open `jobs/$1/previews/index.html` (or list the preview files) and `jobs/$1/candidates_sheet.jpg` if present.
3. Present a compact table: ID, time, duration, moment, Jev keep, total score, first line, preview link.
4. Give a short reason per recommendation and state the tradeoffs. Jev scores are inputs, not a verdict. Do not invent tiers.
5. Recommend a mix of moments when the source supports it, but **do not write `selection.json`**.
6. End by asking: **Which IDs should I render?** The hook starts as the raw opening; tell me if you want to rewrite it.

If I ask for `--auto`, use it only then and mark that it was an agent baseline.
