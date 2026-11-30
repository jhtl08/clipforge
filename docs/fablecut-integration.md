# FableCut integration — proposal

**Status:** v0 implemented (project bridge + collect + MCP config); manual finishing workflow is the intended path.
**Date:** 2026-11-24.
**Context:** AutoClipping Tool already finds candidates and renders reviewable clips. The weak points are the final crop and the hook/caption polish. FableCut is a local browser NLE whose timeline is JSON and whose MCP tools can reframe, caption, inspect frames, version and export. It is a better finishing surface than our static ffmpeg renderer.

## 1. Recommendation

Use **AutoClipping Tool as the producer** and **FableCut as the finishing NLE**:

```text
AutoClipping Tool                         FableCut
─────────                         ────────
ingest / transcribe               import source media once
score candidates                  one 9:16 sequence per selected clip
user chooses IDs                  reframe per shot (subject follow)
campaign + overrides              captions (word-timed text clips)
QC + posting metadata             hook text clips
                                  manual UI adjustments
                                  export (TikTok/Reels/Shorts preset)
```

Keep the current ffmpeg renderer as a **fallback/headless mode**. Do not replace it until FableCut output is demonstrably better on the same clips.

The key design rule: **build FableCut projects from the original source segments, not from the already-rendered 9:16 clips.** The current clips have burned-in captions and a baked crop; editing those is fighting the output. Build the edit from the source plus the selected `start`/`end` and let FableCut do the framing, captions and hook.

## 1a. What is implemented

- `autoclipping fablecut prepare <job>` — creates `fablecut-data/project.json`, copies the source into `fablecut-data/media/`, builds one project per job with one 9:16 sequence per selected clip, one linked stereo audio clip per segment, a hook text clip, and blueprint JSON per clip. Existing projects are not overwritten without `--force` (backup kept).
- 20 s pre/post pads — `fablecut prepare` keeps source before and after the chosen moment as separate linked clips so the human can trim. Captions cover the pads and main clip; the hook and main clip start at the real content.
- `autoclipping fablecut collect <job>` — maps `fablecut-data/exports/*.mp4` by clip id (or `--map`), copies exports into `output/<job>/clips/<id>/`, runs QC with `require_graphics=False`, and regenerates `posting.csv` when a campaign is supplied.
- `.pi/mcp.json` — FableCut MCP server registered (`npx.cmd -y fablecut mcp`, deferred exposure, `fablecut_status` direct). Verified: `pi mcp list` connects, 27 tools.
- `.pi/prompts/clip-fablecut.md` and `.pi/skills/clip-pipeline/references/fablecut.md` — build → reframe/captions → frame check → manual edit → export → collect.
- `scripts/fablecut.sh` / `.ps1` — start FableCut with `FABLECUT_DATA_DIR=.../fablecut-data`.
- FableCut 1.21.0 accepted the generated project: `GET /api/project` returned 200 with `sequence: c001`, sequences c001/c004/c005, each with pre/main/post picture and audio plus a hook and captions.
- Host ffmpeg is absent; FableCut starts with "real-time export only". Fast export needs host ffmpeg; this is documented as the one operational caveat.

Not implemented yet: per-clip project mode, seeding FableCut with AutoClipping Tool's transcript, automated Reframe/Captions orchestration from Pi, and locking/approval automation. Those remain Phase 2/3.

## 1b. Studio integration

The directory-first studio (`docs/studio.md`) uses a per-video FableCut data dir at `<video>_autoclipping/fablecut/` and its `START_FABLECUT.*` launcher. The repo-level `.pi/mcp.json` points at `fablecut-data`; switch `FABLECUT_DATA_DIR` to the studio workspace when you want Pi MCP tools to drive that project.

## 2. Why the current renders are weak

| Symptom | Cause in AutoClipping Tool |
|---|---|
| Speaker cut off / awkward crop | Static median crop over the whole clip; when two face clusters exist it falls back to a full-frame blurred fit, which looks letterboxed |
| Hook too large or badly placed | Pillow PNG with fixed font size/top margin; not editable after render |
| Weak hook wording | Extracted from the first sentence, not written for the clip |
| Caption changes need a re-render | ASS is baked into the MP4; changing one word means editing ASS or the source transcript |
| No visual fine-tuning | `selection.json` has only a few overrides; no timeline UI |

FableCut directly addresses these: per-shot subject-aware reframe, editable text clips, word-timed captions, a real timeline, and export presets.

## 3. What FableCut gives us

- **MIT, local, zero npm dependencies**, Node 22+ and a Chromium browser. Runs at `http://localhost:7777`.
- **Timeline as JSON** (`project.json`), with MCP and REST control.
- **MCP tools** relevant here:
  - `fablecut_status` — start/connect, project summary.
  - `fablecut_get_project` / `fablecut_patch_project` — read and patch the timeline; patches are merge-safe and can use `baseRevision` to avoid overwriting UI edits.
  - `fablecut_import_media` — copy a local file into `media/`.
  - `fablecut_reframe` — copy the open sequence to 9:16; each full-frame shot gets `fit:"cover"` and subject-follow framing sampled at 5 fps; titles/manual clips are left alone.
  - `fablecut_captions` — four styles (`subtitle`, `karaoke`, `highlight`, `pop`), word-level `wordTimes`, text clips; can export/import SRT/VTT.
  - `fablecut_frame` — return an actual frame or contact sheet; use it to check crops/captions.
  - `fablecut_versions` — version before agent edits, compare/restore.
  - `fablecut_export` — `tiktok`, `instagram-reels`, `youtube-shorts`, etc.; Fast export needs ffmpeg on PATH, otherwise the browser Realtime engine is the fallback.
  - `fablecut_track`, `fablecut_scopes`, `fablecut_normalize_audio`, `fablecut_silence`, `fablecut_beats` — later polish.
- **Manual override is the point**: the user can drag/scale/crop, edit text, restyle captions, and export from the UI. Agents work on the same JSON through MCP.

## 4. Options considered

| Option | Assessment |
|---|---|
| A. Keep AutoClipping Tool renderer, import finished clips into FableCut | **No.** Burned captions and baked crop limit edits; you would re-do work. |
| B. Replace AutoClipping Tool selection with FableCut `highlights` | **Not yet.** It finds moments from motion/sound; our rubric + user choice is more transparent and campaign-aware. Could be an alternative candidate source later. |
| C. AutoClipping Tool selects → FableCut project → user/agent finishes | **Recommended.** Best division of labour: deterministic discovery, professional finishing, human control. |
| D. Build a custom web editor in AutoClipping Tool | **No.** FableCut already is the editor; don't rebuild a timeline UI. |

## 5. Recommended workflow

### Phase 0 — spike (no integration code)

**Checked on this machine:** Node 26.13, Chrome/Edge present, `npx -y fablecut -v` returns **1.21.0**. Host ffmpeg is absent, so FableCut Fast export would need `winget install Gyan.FFmpeg` or the browser Realtime export.

1. Run FableCut locally with an isolated data dir:
   ```bash
   FABLECUT_DATA_DIR=.../clipping/fablecut-data npx -y fablecut
   ```
   (PowerShell: `$env:FABLECUT_DATA_DIR=...; npx -y fablecut`)
2. Open `http://localhost:7777`.
3. Import `data/sample.mp4`; make a 9:16 sequence; cut one selected candidate (`start`/`duration`).
4. Run **Reframe** on the sequence; inspect with `fablecut_frame`.
5. Add **Captions** (`highlight`), inspect a few words.
6. Add a persistent **text clip** for the hook (Anton, top, word-pop, full sequence).
7. Export TikTok preset; compare against `output/20261118-104748-sample/`.
8. Go/no-go: does the reframe keep the speaker in frame across cuts? Are captions/hook better? Is the export acceptable?

This spike is deliberately manual. It tells us whether the integration is worth building before we add code.

### Phase 1 — bridge v0 (minimal code)

Add one command:

```bash
autoclipping fablecut prepare <job>
```

It reads `selection.json`, `candidates.json`, `transcript.json` and the campaign, then writes a FableCut data directory:

```text
fablecut-data/
  project.json
  media/<source>.mp4
  exports/
```

Project layout: **one project per job, one 9:16 sequence per selected clip**, sharing the media. Each sequence contains:
- a 20 s pre-roll clip from `candidate.start - 20` to `candidate.start` (when available)
- the main source clip with `in: candidate.start`, `duration`
- a 20 s post-roll clip from `candidate.end` to `candidate.end + 20` (when available)
- one linked stereo audio clip on `A1`
- a persistent hook text box on `V3`, starting at `content_start`, 90% width with scale-to-fit
- prebuilt word-timed caption clips on `V2` over the pads and main clip, 50 px with an 864 px box (108 px left/right margin)
- `delivery: "tiktok"` (or campaign platform)

Why one project per job with sequences instead of one project per clip: media is shared, the user opens one project, and each clip is a sequence to review/export. If sequence export friction is high, fall back to one project per clip; the bridge should make this a setting.

Then:

```bash
npx -y fablecut        # with FABLECUT_DATA_DIR pointing at fablecut-data
```

The user opens the UI, runs/refines Reframe and Captions, edits the hook, and exports. No MCP needed for this phase.

### Phase 2 — MCP assistance

Add `.pi/mcp.json`:

```json
{
  "mcpServers": {
    "fablecut": {
      "command": "npx",
      "args": ["-y", "fablecut", "mcp"],
      "env": {
        "FABLECUT_DATA_DIR": "C:/Users/jhtl/Desktop/clipping/fablecut-data"
      },
      "exposure": "deferred",
      "toolExposure": { "fablecut_status": "direct" },
      "description": "Local FableCut NLE: reframe, captions, timeline patches, frame checks, export"
    }
  }
}
```

Add a `/clip-fablecut` prompt and a FableCut section in the `clip-pipeline` skill. Pi then:

1. `fablecut_status` and `fablecut_get_project {compact:true}`.
2. `fablecut_reframe {aspect:"9:16"}` if the clip is not manually cropped.
3. `fablecut_captions {style:"highlight"}` after the cut.
4. `fablecut_frame {time}` to check crop/caption sync.
5. `fablecut_patch_project` for hook text / caption restyle / manual crop.
6. `fablecut_versions` before agent edits; never overwrite manual edits.
7. `fablecut_export {preset:"tiktok"}` when the user approves.

### Phase 3 — collect and QC

Add:

```bash
autoclipping fablecut collect <job> --exports fablecut-data/exports
```

It maps exported files back to clip IDs, copies them into `output/<job>/clips/<id>/`, writes a small `clip.json` with `source: "fablecut"`, runs the QC checks (resolution, fps, duration, audio, loudness, black frames; skip the ASS/hook file checks), and regenerates `posting.csv`.

Only after this should the user post. FableCut never uploads either.

## 6. Manual override model

Keep overrides in `selection.json` so the bridge has a deterministic starting point, and let FableCut be the final editor:

```json
{
  "id": "c001",
  "trim": { "start": 0.0, "end": 18.2 },
  "crop": {
    "mode": "auto",          // auto | fit | manual
    "x": 0.0, "y": 0.0, "scale": 1.0,
    "cropL": 0, "cropR": 0, "cropT": 0, "cropB": 0
  },
  "hook": {
    "text": "The $40,000 mistake",
    "font": "Anton",
    "fontSize": 84,
    "y": 240,
    "color": "#ffffff",
    "highlight": "#FFD400",
    "animation": "word-pop",
    "duration": 2.8
  },
  "captions": {
    "style": "highlight",
    "highlightColor": "#FFD400",
    "size": 1.0
  }
}
```

Padding fields in each blueprint:

```json
"pad_before": 20.0,
"pad_after": 20.0,
"content_start": 20.0,
"content_end": 50.0
```

The pre/post pads are separate linked clips so they can be trimmed or deleted
without touching the main clip.

Mapping to FableCut:
- `crop.mode=auto` → let `fablecut_reframe` decide.
- `crop.mode=fit` → `fit:"cover"` with centered x/y (or a blurred full-frame composition).
- `crop.mode=manual` → set `fit:"cover"`, `x`, `y`, `scale`, `cropL/R/T/B`; skip reframe for that clip.
- `hook` → `kind:"text"` clip with `props.text/font/fontSize/color/bold/uppercase/textShadow/textAnim/x/y/boxW/boxH/boxFit`; `start: content_start`, `duration`.
- `captions` → `fablecut_captions` args, then `updateClip` on caption IDs if needed.
- `trim` → clip `in`/`duration`.

Manual editing in the FableCut UI always wins. After the user signs off, **lock** the sequence/clip (`locked:true`) so agents cannot accidentally change it. If an agent must change it, use `fablecut_versions` first and `force:true` only on explicit request.

## 7. What was created

| File | Purpose |
|---|---|
| `src/autoclipping/fablecut.py` | **done** — `prepare`, project/sequence builder, media copy, overrides, `collect` |
| `config/default.toml` → `[fablecut]` | **done** — data dir, export preset, project mode |
| `src/autoclipping/qc.py` | **done** — `require_graphics` flag; FableCut exports skip ASS/hook checks |
| `src/autoclipping/posting.py` | **done** — accepts FableCut-exported `clip.json` (no change needed) |
| `.pi/mcp.json` | **done** — FableCut MCP server |
| `.pi/prompts/clip-fablecut.md` | **done** — build → reframe/captions → frame check → manual edit → export |
| `.pi/skills/clip-pipeline/SKILL.md` | **done** — FableCut section + manual-override rules |
| `.pi/skills/clip-pipeline/references/fablecut.md` | **done** — detailed tool map, project schema, gotchas |
| `docs/fablecut-integration.md` | this document |
| `scripts/fablecut.sh` / `.ps1` | **done** — set `FABLECUT_DATA_DIR`, start server |
| `tests/test_fablecut.py` | **done** — project schema, clip mapping, override precedence, prepare/collect helpers |
| `.gitignore` / `.dockerignore` | **done** — `fablecut-data/` |

Implemented as one bridge module + config section + prompt/skill reference + tests. FableCut runs on the host; AutoClipping Tool remains Dockerized. If Fast export is needed, install ffmpeg on the host (`winget install Gyan.FFmpeg`) or use FableCut's Realtime browser export.

## 8. Phases and acceptance

| Phase | Work | Status |
|---|---|---|
| 0. Spike | Manual FableCut project on one clip; compare Reframe/Captions/hook to current output | **next** — project is ready; run it in the UI |
| 1. Bridge v0 | `fablecut prepare` writes project/sequences/media | **done** — FableCut accepted the project (200) |
| 2. MCP | `.pi/mcp.json`, `/clip-fablecut`, skill section | **config/prompt done** — Pi can connect (27 tools); reframe/caption/export orchestration still manual |
| 3. Collect | `fablecut collect` + QC adapter | **done** — tested with simulated exports; QC pass and posting regenerated |
| 4. Polish | manual crop overrides, caption restyle presets, locked approvals | **partial** — overrides/blueprints exist; automation/locking later |

## 9. Risks and constraints

- **Host ffmpeg**: FableCut Fast export and `fablecut_highlights` need ffmpeg on PATH. Current host has none. Either install ffmpeg for FableCut, run FableCut in a Node+ffmpeg container, or accept browser Realtime export. Do not confuse this with AutoClipping Tool's containerized ffmpeg.
- **Browser dependency**: export/frames need Chrome/Edge. The machine has both.
- **FableCut is young** (v1.21, single maintainer). Treat it as a finishing tool, not the system of record; keep AutoClipping Tool manifests and source media.
- **Captions after cuts**: make captions after the final cut; a cut through a caption shortens it but does not re-time words. Re-run captions after trimming.
- **Project drift**: agents must use `fablecut_patch_project`/`baseRevision`, not overwrite `project.json`; run `fablecut_versions` before edits.
- **Transcripts**: FableCut transcribes in the browser with Whisper; it may differ from AutoClipping Tool's `small.en`. For v0, let FableCut transcribe the short clip. Later, write our transcript into FableCut's `analysis/transcripts/` cache or import SRT/VTT.
- **Manual crop vs Reframe**: Reframe leaves hand-moved clips alone; choose one. If the user manually crops, do not run Reframe over it.
- **Licensing**: FableCut MIT; Google Fonts loaded by name; do not add unlicensed music. AutoClipping Tool's campaign disclosure still applies.
- **Token cost**: FableCut has many tools; use deferred MCP exposure, `compact:true`, `frame` images only when needed, and one patch per batch.

## 10. Minimal path I recommend

1. **Spike now, manually**: one selected clip in FableCut, Reframe + Captions + hook text, TikTok export. Compare with the current clip.
2. If the spike is better, build only `fablecut prepare` and `fablecut collect` first; no MCP automation yet. This proves project generation and QC mapping.
3. Add MCP only for the parts that are painful: Reframe, Captions, frame checks, export.
4. Keep the current `render` command. It is the fallback and the baseline for comparison.
5. Do not import current rendered clips into FableCut; always start from the source segment.

## 11. Open questions

- One project per job with sequences, or one project per clip? Start with per-job sequences; fall back to per-clip if export/sequence handling is awkward.
- Use FableCut's browser Whisper or seed it with AutoClipping Tool's transcript? Start with FableCut's transcript for the selected short clip; seed the cache later if accuracy is worse.
- Fast export (host ffmpeg) or Realtime browser export for v1? Start with Realtime if ffmpeg is not installed; install ffmpeg only if export quality/speed justifies it.
- Should FableCut become the default final renderer, or stay an optional "polish" path until 5–10 clips have been compared? Keep it optional until the comparison is clear.
