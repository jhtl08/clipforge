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

After selection, `clipforge fablecut prepare` builds `fablecut-data/project.json`:
one project per job, one 9:16 sequence per selected clip, source video + linked
one stereo audio clip + hook text clip. FableCut (host, Node 22+) finishes reframe, captions
and manual timeline edits; `clipforge fablecut collect` maps exports back into
`output/<job>/clips/`, runs QC without baked ASS/hook checks, and regenerates
`posting.csv`.

The native ffmpeg renderer remains the fallback/headless path.

## Modules

| Module | Responsibility |
|---|---|
| `clipforge.cli` | Typer commands and display |
| `clipforge.config` | TOML config and paths |
| `clipforge.jobs` | Job manifest, atomic JSON, stage status |
| `clipforge.ffmpeg` | ffmpeg/ffprobe wrappers |
| `clipforge.ingest` | Source validation, audio/poster extraction |
| `clipforge.transcribe` | faster-whisper wrapper, cache, filtering |
| `clipforge.analyze` | Sentence builder, window seeding, Jev client, candidates, frame sheet |
| `clipforge.preview` | Low-res previews, static gallery |
| `clipforge.render` | Cut, reframe/fit, hook, captions, compose |
| `clipforge.qc` | Technical checks and contact sheets |
| `clipforge.brief` | Campaign YAML and overrides |
| `clipforge.posting` | `posting.csv` |
| `clipforge.feedback` | Append-only selection feedback |
| `clipforge.fablecut` | FableCut project builder + export collector |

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
