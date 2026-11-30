---
name: clip-pipeline
description: Run the local AutoClipping Tool pipeline to turn a long video into review-ready vertical clips, present Jev-scored candidates for the user to choose, and optionally finish them in FableCut. Use when the user asks to clip, transcribe, select highlights, caption, reframe, QC, prepare posting metadata, or manually polish clips in FableCut.
---

# AutoClipping Tool pipeline

The CLI does deterministic work. Jev scores candidates; the user chooses clips.

## What it produces

- `jobs/<job>/candidates.json` + `candidates.md` + `candidates_sheet.jpg`
- `jobs/<job>/previews/index.html` (low-res 9:16 previews)
- `output/<job>/clips/<id>/` with mp4, ASS, hook PNG, thumbnail, JSON
- `output/<job>/qc.json`, `qc_summary.md`, `posting.csv`
- `jobs/<job>/selection.json`, `review.md`
- `data/feedback/selection_feedback.jsonl`

## Studio workflow (directory-first)

```bash
# from the folder containing the video
./scripts/studio.sh          # Git Bash
.\scripts\studio.ps1        # PowerShell
```

Creates `<video>_autoclipping/` next to the video and walks through probe →
transcribe → analyze → review → hooks → FableCut → collect. Review is
script-first (no video preview). FableCut receives one sequence per selected
clip, 20 s pre/post pads, a persistent hook and prebuilt word-timed captions.
See `docs/studio.md`.

## Quick start

```bash
./scripts/autoclipping.sh doctor
./scripts/autoclipping.sh run --source /data/<file>.mp4 --campaign config/campaigns/example.yaml
./scripts/autoclipping.sh review <job_id> --mode both
./scripts/autoclipping.sh select <job_id> --ids c001,c004 --rationale "strong claim, clear stakes"
./scripts/autoclipping.sh render <job_id>
./scripts/autoclipping.sh qc <job_id>
./scripts/autoclipping.sh post <job_id> --campaign config/campaigns/example.yaml
```

PowerShell: replace `./scripts/autoclipping.sh` with `.\scripts\autoclipping.ps1`.

## Job lifecycle

1. **Ingest** — source must be under `data/`; audio extracted; `job.json` created.
2. **Transcribe** — faster-whisper word timestamps; cached if model/language match.
3. **Analyze** — seed 30–120 s windows (target 60 s), optionally pass
   `--focus "hot takes, personal story"`, then ask Jev for hook, emotion, stakes,
   clarity, energy, moment type, keep and duration → `candidates.md/json`.
4. **Preview** — 360×640 cuts + `previews/index.html`.
5. **Review** — present Jev scores, **ask the user**.
6. **Select** — write `selection.json`; append feedback.
7. **Render** — exactly the selected IDs.
8. **QC** — specs, loudness, black frames, captions, contact sheets.
9. **Post** — `posting.csv` only; never upload.

## User review protocol

**The user chooses.** Do not write a selection without an explicit user decision unless they ask for `--auto`.

1. Ask whether they want **transcript-first**, **preview-first**, or **both**.
2. Run or point to `preview`; show `previews/index.html`.
3. Read `candidates.md` and present:

| ID | Time | Duration | Moment | Keep | First line | Preview |
|---|---|---|---:|---:|---|---|
| c003 | 0:12–0:58 | 46 s | funny | 0.82 | "I lost $40,000 in one day" | `previews/c003.mp4` |

4. Give a short reason per recommendation and state the tradeoffs. Jev scores
   are inputs, not a verdict.
5. End with: *"Which IDs should I render? You can also reject any with a reason; I'll log it."*
6. Only after the user names IDs, run `select`. Pass `--rationale`/`--tags` if given.
7. The hook is the raw opening by default; the user can override it in the
   studio or by editing `hook_text` in `selection.json`.

If the user asks for `--auto`, use it and mark `selected_by: agent`; still show what was chosen.

## Jev selection

Jev answers typed System One questions. It scores **hook, emotion, stakes,
clarity and energy** 0–4 (normalized 0–1), chooses a moment type
(`funny`, `motivational`, `cool`, `other`, `none`), a **keep** probability and a
**duration** from 30–120 s. The end is snapped to a sentence boundary.

There are no tiers, hard gates or context checks. Show the scores and say they
are decision-model judgments, not guarantees. The human decides.

Jev 1.14 is served through OpenCode Go. Put `OPENCODE_API_KEY` (or
`JEV_API_KEY`) in `.env`; the key is from OpenCode Console. Endpoint:
`https://opencode.ai/inference/go/systemone/v1/systemone`. See `docs/jev.md`.

## Selection + feedback schema

```json
{
  "job_id": "...",
  "selected_by": "user",
  "clips": [
    {
      "id": "c003",
      "user_decision": "selected",
      "recommended": true,
      "prefilter_score": 0.82,
      "rationale": "specific claim + personal stake",
      "tags": ["strong_claim", "money"],
      "hook_text": "The $40,000 mistake",
      "predicted_viral_score": 24.6
    }
  ]
}
```

Feedback is append-only JSONL:

```json
{"ts":"...","job_id":"...","clip_id":"c003","decision":"selected","reason":"...","tags":["strong_claim"],"predicted":24.6,"actual_views":null,"platform":null}
```

Log rejections too. After posting, add actual views with
`feedback add --actual-views ... --platform ...`; `feedback report` shows
predicted vs actual.

## Crop / caption / hook checks

- **Crop:** 1080×1920, 9:16. Single speaker → face-centered crop; multiple stable face clusters → full-frame blurred fit. Manual `crop_x` is available.
- **Captions:** Anton, word-level highlight, 4 words/20 chars per line, bottom margin 360, 1–2 lines, inside safe zones. Check sync at 3 points.
- **Hook:** 1–2 lines, top ~13–15%, readable immediately, not under platform UI.
- **Audio:** loudnorm −14 LUFS; no clipping; keep source voice.
- **QC:** run `qc`; read `qc_summary.md` and contact sheets. A failure is not a pass because the clip "looks fine".

## FableCut finishing

1. `autoclipping fablecut prepare <job>` builds one project, one 9:16 sequence per
   selected clip, source media with 20 s pre/post pads, audio, persistent hook,
   and prebuilt captions.
2. `./scripts/fablecut.sh` starts FableCut at `http://localhost:7777`.
3. Ask the user to trim the pads and adjust in the FableCut UI. Use
   `fablecut_patch_project` for targeted changes; never overwrite
   `project.json`; respect locks and versions.
4. Export each sequence with `fablecut_export {preset:"tiktok", name:"c001"}`.
5. `autoclipping fablecut collect <job> --campaign ...` copies exports, runs QC
   without baked ASS/hook files, and regenerates `posting.csv`.

Do **not** import already-rendered AutoClipping Tool clips into FableCut; build from the
source segment. Details: `references/fablecut.md`.

## Campaign rules

Read the campaign YAML before rendering. Check platforms, min/max duration,
required tags/handle, disclosure, banned words, music permission. `posting.csv`
is a draft; the human edits/posts. Never add music or claims the brief does not
allow.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Jev request failed` | Check `OPENCODE_API_KEY` and the endpoint in `.env`; see `docs/jev.md`. |
| `source must live under /data` | Put the file in `data/`; use `/data/<name>` inside the container. |
| `transcription produced no words` | Check audio; try `--model base.en`; ensure speech is present. |
| Transcription very slow | Use `--model base.en`; avoid >60 min sources on CPU. |
| `selection missing` | Run `select` after the user names IDs. |
| Render cuts a speaker | Inspect preview; set `crop_x` in `selection.json` or use the multi-face fit fallback. |
| QC loudness warning | Check source; loudnorm usually lands −16…−12; re-render if outside. |
| Docker mount/path issue | Use wrappers; paths are `/data`, `/app/jobs`, `/app/output` inside. |
| Disk full | `clean --job <id>` removes `work/`; keep `output/`. |

## Hard stop

Never publish/upload. Ask before `clean --all`. Flag rights/music/privacy issues
instead of guessing.

## References

- `references/viral-selection.md` — Jev dimensions, moment types, caveats
- `references/campaign-brief.md` — fields and validation
- `references/caption-style.md` — fonts, safe zones, ASS defaults
- `references/qc-checklist.md` — technical and visual checks
- `references/fablecut.md` — FableCut project/MCP/export workflow
