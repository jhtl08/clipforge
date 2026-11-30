# FableCut finishing reference

Use this when AutoClipping Tool has selected clips and the user wants better crops,
hook text, captions or manual timeline edits. FableCut is the finishing NLE;
AutoClipping Tool remains the producer and QC/posting system.

## Prerequisites

- Node 22+ on the host. This machine has Node 26.
- Chrome or Edge for the FableCut UI/export.
- FableCut 1.21.0 (verified via `npx -y fablecut -v`).
- Host ffmpeg is **not** required for preview, but Fast export needs it. Without
  ffmpeg, FableCut logs `ffmpeg: not found (real-time export only)`; use the UI's
  Realtime export or install ffmpeg for FableCut only.

## Start

```bash
./scripts/autoclipping.sh fablecut prepare <job_id>
./scripts/fablecut.sh          # http://localhost:7777
```

`fablecut-data/` contains `project.json`, `media/`, `blueprints/`, `exports/`.
`project.json` is the only timeline FableCut edits.

## Project shape

One project per job; one 9:16 sequence per selected clip (`c001`, `c004`, …).
Each sequence has:

- a 20 s pre-roll clip from `candidate.start - 20` to `candidate.start` (when available);
- the main source clip at `start:20`, `in:candidate.start`, `duration`;
- a 20 s post-roll clip from `candidate.end` to `candidate.end + 20` (when available);
- one linked stereo audio clip on `A1`;
- a persistent hook text clip on `V3` starting at `content_start`, Anton, `word-pop`;
- word-timed caption clips on `V2` over the pads and main clip, 50 px, 864 px box;
- a hook text box at 90% width with scale-to-fit, so it stays on-screen;
- `delivery: "tiktok"` by default.

The pre/post pads are separate linked clips. Trim or delete them to set the
final cut; captions and the hook stay aligned to the main clip.

`blueprints/<clip>.json` records `skip_reframe`, `caption_style` and the export
preset. Manual crop entries set `skip_reframe: true`.

## MCP workflow

1. `fablecut_status` — start/connect; confirm project + media.
2. `fablecut_get_project {compact:true}` — read sequences and clips.
3. `fablecut_versions` — before agent edits.
4. `fablecut_patch_project {op:"openSequence", id:"c001"}` — only when needed.
5. `fablecut_reframe {follow:true, smooth:0.5}` — skip if manual crop.
6. `fablecut_captions {style:"highlight"}` — after the cut is final.
7. `fablecut_frame {time}` — inspect crop, hook, caption sync.
8. `fablecut_patch_project` — targeted `updateClip` for hook/caption/crop.
9. `fablecut_export {preset:"tiktok", name:"c001"}` — export per sequence.
10. `autoclipping fablecut collect <job> --campaign ...` — QC + posting.

Use `baseRevision` on patches when the user may be editing. Never overwrite
`project.json` directly. `fablecut_set_project` is conflict-checked but still
prefer `patch_project`.

## Manual overrides

The FableCut UI is the override surface. The user can drag/scale/crop, edit text,
restyle captions and export. After sign-off:

- lock the clip/track/sequence (`locked:true`) so agents cannot change it;
- use `force:true` only when the user explicitly asks to change locked work;
- keep a version before any agent pass.

`selection.json` can pre-seed:

```json
{
  "crop": {"mode": "manual", "x": 0, "y": 0, "scale": 1.1, "cropL": 0, "cropR": 0},
  "hook": {"text": "The $40,000 mistake", "font": "Anton", "fontSize": 84, "y": -700, "animation": "word-pop"},
  "captions": {"style": "highlight"}
}
```

If the user edits in FableCut after `prepare`, do not rerun `prepare` without
`--force` (it backs up, but it replaces the timeline). Prefer patching the
existing project.

## Export and collect

- Name each export after its clip id: `fablecut_export {name:"c001", preset:"tiktok"}`.
- `collect` scans `fablecut-data/exports/*.mp4` for clip ids; use
  `--map map.json` if filenames differ.
- `collect` copies exports to `output/<job>/clips/<id>/`, runs QC with
  `require_graphics=False` (no ASS/hook check), and regenerates `posting.csv`.
- Nothing is uploaded.

## Pitfalls

- **Captions after cuts**: a cut through a caption shortens it but does not
  re-time words. Re-run captions after trimming.
- **Reframe vs manual crop**: Reframe leaves hand-moved clips alone; do not run
  it over a clip the user cropped.
- **Fast export**: needs host ffmpeg; otherwise use Realtime or install ffmpeg.
- **Project drift**: only patch, use `baseRevision`, versions and locks.
- **Transcripts**: FableCut transcribes in the browser. If its text is worse than
  AutoClipping Tool's `small.en`, correct captions in the UI or seed its transcript cache
  in a later iteration.
- **Licensing**: no unlicensed music; campaign disclosure still applies.
- **FableCut is young**: keep AutoClipping Tool manifests/source as the system of record.
