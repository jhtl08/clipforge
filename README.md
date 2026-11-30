# AutoClipping Tool

Local, review-first clipping pipeline: long video → **Jev-selected** candidate moments → transcript review → **user-selected** 9:16 clips with hooks, word-synced captions, QC and `posting.csv`.

Built for a CPU-only Windows laptop with Docker. Selection uses Jev 1.14 through an OpenCode Go subscription. Nothing is uploaded or posted.

## What it does

```text
data/source.mp4
  → faster-whisper transcript
  → Jev-scored 30–120 s candidate windows + frame sheet
  → YOU choose the IDs
  → native ffmpeg render, or a FableCut project for manual finishing
  → 9:16 crop / hook / word-timed captions / loudnorm
  → QC + contact sheets
  → posting.csv for human review
```

The full design is in [`PLAN.md`](PLAN.md); module details in [`docs/architecture.md`](docs/architecture.md).

## Guided studio (directory-first)

Run this from the folder containing the video:

```bash
# Git Bash
/c/Users/jhtl/Desktop/clipping/scripts/studio.sh
# PowerShell
C:/Users/jhtl/Desktop/clipping/scripts/studio.ps1
```

It auto-detects the video, creates `<video>_autoclipping/` next to it, and walks through probe → transcribe → analyze → review → hooks → FableCut. There is **no video preview during selection**; candidates are shown by script and Jev scores. FableCut gets 20 s of source before and after each moment, prebuilt word-timed captions and a persistent hook so you can trim and refine manually.

See [`docs/studio.md`](docs/studio.md) for the full workflow and workspace layout.
FableCut is the optional finishing NLE: it opens the selected source segments with
20 s pre/post pads, a hook and prebuilt 50 px captions, then exports back into the
AutoClipping Tool QC/posting flow. See [FableCut finishing](#fablecut-finishing-optional).

## Quick start

Requirements: Docker Desktop with the Linux engine running, ~10 GB free disk, and an OpenCode Go subscription with a key in `.env` (see [`docs/jev.md`](docs/jev.md)). Process only footage you have permission to clip; `data/sample.mp4` is a local test source, not a licence.

Put your OpenCode Go key in `.env` first:

```env
OPENCODE_API_KEY=oc_sk_...
```

Then:

```bash
docker compose build
./scripts/autoclipping.sh doctor
./scripts/autoclipping.sh run --source /data/sample.mp4 --campaign config/campaigns/example.yaml
```

`run` stops after producing candidates and previews. It does **not** pick clips for you. Review:

```bash
./scripts/autoclipping.sh review <job_id> --mode both
```

Then choose IDs and render exactly those:

```bash
./scripts/autoclipping.sh select <job_id> --ids c001,c004,c007 --rationale "strong claim, clear stakes"
./scripts/autoclipping.sh render <job_id>
./scripts/autoclipping.sh qc <job_id>
./scripts/autoclipping.sh post <job_id> --campaign config/campaigns/example.yaml
```

PowerShell: replace `./scripts/autoclipping.sh` with `.\scripts\autoclipping.ps1`.

## Pi workflow

- `AGENTS.md` — project rules and guardrails.
- `.pi/skills/clip-pipeline/SKILL.md` — review protocol, Jev signals, crop/caption checks, troubleshooting.
- `.pi/skills/clip-pipeline/references/viral-selection.md` — Jev dimensions, moment types and caveats.
- `.pi/prompts/` — `/clip-new`, `/clip-preview`, `/clip-review`, `/clip-select`, `/clip-render`, `/clip-qc`, `/clip-status`.

Typical session:

```text
/clip-new data/sample.mp4 config/campaigns/example.yaml
/clip-preview <job>
/clip-review <job>          # presents options, recommends, asks which IDs
/clip-select <job> c001,c004 --rationale "why"
/clip-render <job>
/clip-qc <job>
```

The default is **user choice**. `--auto` exists as a baseline only and is never used unless you ask for it. Every decision/reason can be logged to `data/feedback/selection_feedback.jsonl` for calibrating future recommendations.

## Jev selection and padding

`analyze` seeds 30–120 s windows (target 60 s) and sends each one to Jev. Jev scores **hook, emotion, stakes, clarity and energy**, picks a moment type (**funny, motivational, cool, other, none**), returns a keep probability and chooses the clip duration from 30–120 s. Duration is snapped to a sentence boundary; there is no heuristic score or tier.

You can give Jev an optional editorial focus:

```bash
./scripts/autoclipping.sh analyze <job_id> --focus "hot takes, personal story"
```

Leave `--focus` out for the default behavior. The studio asks for it when you choose Analyze.

When a clip is built for FableCut, AutoClipping Tool keeps **20 s of source before and after** the chosen moment as separate linked clips. Captions cover the pads and the main clip; the hook and main clip start at the real content, so the pads are easy to trim or delete. The native renderer does not add pads.

Jev 1.14 runs through OpenCode Go. The key goes in `.env` as `OPENCODE_API_KEY` (or `JEV_API_KEY`); see [`docs/jev.md`](docs/jev.md).

## Commands

| Command                       | Purpose                                                         |
| ----------------------------- | --------------------------------------------------------------- |
| `doctor`                      | Check ffmpeg, Python, dependencies, assets, dirs, disk, filters |
| `ingest --source /data/x.mp4` | Probe, extract audio/poster, create job                         |
| `transcribe <job>`            | faster-whisper word timestamps (cache-aware)                    |
| `analyze <job> [--focus ...]` | Jev-scored candidate windows + frame sheet                      |
| `preview <job>`               | 360×640 previews + static gallery                               |
| `review <job>`                | Print candidate table + review paths                            |
| `select <job> --ids ...`      | Record the user's choice + rationale + feedback                 |
| `render <job>`                | Render exactly the selected IDs                                 |
| `qc <job>`                    | Technical checks + contact sheets                               |
| `post <job> --campaign ...`   | Generate `posting.csv`; no upload                               |
| `fablecut prepare <job>`      | Build a FableCut project from selected source segments          |
| `fablecut collect <job> ...`  | Import FableCut exports, run QC, regenerate `posting.csv`       |
| `feedback report`             | Aggregate decisions/tags; predicted vs actual when available    |
| `studio`                      | Guided directory-first workflow with hooks and FableCut         |
| `run --source ...`            | Ingest→transcribe→analyze→preview, then stop                    |
| `clean --job <job>`           | Remove `work/` intermediates, keep output                       |
| `batch --manifest ...`        | Sequential batch runner (optional)                              |

## Output layout

```text
jobs/<job>/
  job.json, audio.wav, transcript.json
  candidates.json, candidates.md, candidates_sheet.jpg
  previews/index.html
  selection.json, review.md
  logs/, work/

output/<job>/
  clips/<id>/<id>.mp4/.ass/_hook.png/_thumb.jpg/.json
  qc.json, qc_summary.md, posting.csv

<video>_autoclipping/fablecut/       # studio FableCut data
  project.json, media/, blueprints/, exports/
  START_FABLECUT.ps1 / START_FABLECUT.sh
```

## Measured test (2026-11-18)

Source: `data/sample.mp4` (854×480, 12:39, two-person podcast with cuts), CPU-only Ryzen 5 7520U.

| Stage                                                    |        Time |
| -------------------------------------------------------- | ----------: |
| ingest                                                   |         5 s |
| transcribe `small.en` int8, 6 threads                    | 18 min 52 s |
| analyze + frame sheet (20 candidates, pre-Jev heuristic) |        80 s |
| preview 20 candidates                                    |  5 min 33 s |
| render 3 selected clips                                  |  3 min 38 s |
| QC 3 clips                                               |  1 min 45 s |

`small.en` runs at roughly 1.5× source duration on this CPU. Use `--model base.en` for long sources. The first 3 clips were visually reviewed: hooks, captions and audio were correct; the multi-face fallback is conservative but does not cut a speaker.

## Known limitations (v1)

- CPU-only; long sources are slow. `base.en` trades accuracy for speed.
- Static crop per clip. Multiple stable face clusters fall back to a full-frame blurred fit; manual `crop_x` is available. Per-scene crops/split-screen are Phase 3.
- No speaker diarization, music removal, or auto-posting.
- Jev scores are decision-model judgments, not guarantees of virality.
- Clip candidates are 30–120 s; human review is still required.
- Only local files under `data/`; URL ingest is later.

## FableCut finishing (optional)

FableCut is the manual finishing option for better per-shot framing, editable
hook text, word-timed captions and timeline overrides. The native ffmpeg
renderer remains the fallback/headless path.

### What `fablecut prepare` creates

- One project per job, with one 9:16 sequence per selected clip.
- Source-based pre/main/post clips, not the already-rendered 9:16 clips.
- **20 s of source before and after** the chosen moment as separate linked clips.
- One linked **stereo audio clip on A1** per segment (no duplicate channel mixes).
- A persistent hook text box at 90% canvas width with scale-to-fit.
- **50 px** word-timed captions over the pads and main clip, inside an 864 px
  text box (108 px left/right padding at 1080 wide).
- A blueprint per clip with crop/caption/hook/pad metadata.

### Workflow

From the CLI:

```bash
./scripts/autoclipping.sh fablecut prepare <job_id>
./scripts/fablecut.sh                 # http://localhost:7777
# trim pads, reframe/caption/adjust in the UI
# export each sequence as c001, c004, ...
./scripts/autoclipping.sh fablecut collect <job_id> --campaign config/campaigns/example.yaml
```

From the studio:

1. Select clips in step 4 and choose hooks in step 5.
2. Build the project in step 6.
3. Open `fablecut/START_FABLECUT.ps1` or `START_FABLECUT.sh`.
4. Trim/delete the 20 s pads, reframe, adjust captions and hook, then export each
   sequence using its clip ID as the filename.
5. Return to the studio and choose step 7 to collect.

`collect` maps exports by clip ID, copies them into `clips/<id>/`, runs QC
without requiring baked ASS/hook files, and regenerates `posting.csv`.

### Requirements

- Node 22+ on the host.
- Chrome or Edge for the FableCut UI.
- Host ffmpeg for Fast export. Without it, FableCut uses Realtime export.
- Rebuilding an existing project with `fablecut prepare --force` replaces the
  timeline (a timestamped backup is kept). Prefer FableCut patches/versions if
  the user has already edited it.

Full workflow, project schema, MCP tools and pitfalls:
[`docs/fablecut-integration.md`](docs/fablecut-integration.md) and
`.pi/skills/clip-pipeline/references/fablecut.md`.

## Deferred (optional Phase 3/4)

- Per-scene dynamic crops and two-speaker split-screen in the native ffmpeg renderer. The FableCut path is the recommended quality path for those.
- A AutoClipping Tool MCP server / Pi extension. FableCut MCP is wired; AutoClipping Tool itself stays CLI + skill.
- Official API upload, scheduling and analytics ingestion. These are Phase 4 and are not in v1; `posting.csv` is the handoff.
- Additional decision models or a hosted judge. Jev is the only selection model in this version.

## Configuration

`config/default.toml` sets defaults. Campaign YAML can override clip length and language; CLI flags override both. See [`docs/setup.md`](docs/setup.md) and [`docs/campaign-brief.md`](docs/campaign-brief.md).

## Testing

```bash
docker compose run --rm --entrypoint pytest autoclipping -q
docker compose run --rm --entrypoint ruff autoclipping check src tests
```

## License / assets

- Anton font: SIL OFL 1.1 (`assets/fonts/OFL-Anton.txt`).
- YuNet face model: MIT (`assets/models/LICENSE-yunet`); WIDER FACE training-data caveat noted in `PLAN.md`.
- ASS caption logic ported from `CosLynxAI/ffmpeg-word-captions` (MIT); attribution kept in `src/autoclipping/render/captions.py`.
- ffmpeg is the Debian package; check GPL implications if you distribute the image.
