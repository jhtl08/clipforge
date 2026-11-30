---
description: Start a AutoClipping Tool job from a local video and prepare review
argument-hint: "<source under data/> [campaign]"
---
Load the `clip-pipeline` skill.

Run:

```bash
./scripts/autoclipping.sh run --source "$1" --campaign "${2:-config/campaigns/example.yaml}"
```

`run` stops after candidates and previews. If I named an editorial focus (for example “hot takes” or “personal story”), add `--focus "<focus>"`; otherwise leave it blank for Jev's default. Then report the job ID, candidate count, and the paths to `candidates.md` and `previews/index.html`. Ask whether I want transcript-first, preview-first, or both. Do not select or render clips.
