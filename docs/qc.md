# QC

Full checklist: `.pi/skills/clip-pipeline/references/qc-checklist.md`.

Run `./scripts/autoclipping.sh qc <job>`. It checks codecs, 1080×1920, 30 fps, duration, audio, loudness, black frames, silence, captions/hook files and size, and writes `output/<job>/qc.json`, `qc_summary.md` and per-clip `contact.jpg`. Read the contact sheets; a passing automated check does not prove the crop/hook is good.
