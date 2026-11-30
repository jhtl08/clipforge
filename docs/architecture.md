# Architecture

```text
data/source.mp4
   │
   ├─ ingest     ffprobe → job.json, audio.wav, poster.jpg
   ├─ transcribe faster-whisper (word timestamps) → transcript.json
   ├─ analyze    sentences → 30–120 s windows → Jev scores/duration → candidates.json/.md
   ├─ preview    360×640 cuts + previews/index.html
   ├─ review     Pi presents transcript/previews; user selects → selection.json + feedback.jsonl + review.md
   ├─ render     ffmpeg cut → 9:16 crop/fit → hook overlay → ASS captions → loudnorm
   ├─ qc         ffprobe/ebur128/blackdetect/silence → qc.json + contact sheets
   └─ post       brief validation → posting.csv (human posts)
```

## Optional FableCut branch

After selection, `autoclipping fablecut prepare` builds `fablecut-data/project.json`:
one project per job, one 9:16 sequence per selected clip, source video + one
stereo audio clip + hook text clip. FableCut (host, Node 22+) finishes reframe, captions
and manual timeline edits; `autoclipping fablecut collect` maps exports back into
`output/<job>/clips/`, runs QC without baked ASS/hook checks, and regenerates
`posting.csv`.

The native ffmpeg renderer remains the fallback/headless path.

## Modules

| Module | Responsibility |
|---|---|
| `autoclipping.cli` | Typer commands and display |
| `autoclipping.config` | TOML config and paths |
| `autoclipping.jobs` | Job manifest, atomic JSON, stage status |
| `autoclipping.ffmpeg` | ffmpeg/ffprobe wrappers |
| `autoclipping.ingest` | Source validation, audio/poster extraction |
| `autoclipping.transcribe` | faster-whisper wrapper, cache, filtering |
| `autoclipping.analyze` | Sentence builder, window seeding, Jev client, candidates, frame sheet |
| `autoclipping.preview` | Low-res previews, static gallery |
| `autoclipping.render` | Cut, reframe/fit, hook, captions, compose |
| `autoclipping.qc` | Technical checks and contact sheets |
| `autoclipping.brief` | Campaign YAML and overrides |
| `autoclipping.posting` | `posting.csv` |
| `autoclipping.feedback` | Append-only selection feedback |
| `autoclipping.fablecut` | FableCut project builder + export collector |

## Paths

- Container: `/data`, `/app/jobs`, `/app/output`, `/app/config`, `/app/assets`.
- Host: `data/`, `jobs/`, `output/`, `config/`, `assets/`.
- One job per source. Intermediates stay in `jobs/<id>/`; final clips in `output/<id>/`.
- Source files are read-only. `clean --job` removes `work/` only.

## Configuration precedence

`config/default.toml` → campaign YAML (`min_duration`, `max_duration`, `target_duration`, `language`) → CLI flags. Other settings come from the default config in v1.

## Rendering notes

- Single-speaker clips: face-centered static crop (YuNet).
- Multiple stable face clusters: full-frame fit with blurred background, so no speaker is cut off.
- Manual `crop_x` override in `selection.json`.
- Captions are ported from MIT `ffmpeg-word-captions`; hook card is Pillow.
