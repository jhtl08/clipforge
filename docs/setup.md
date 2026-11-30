# Setup

## Requirements

- Docker Desktop with the Linux engine running
- ~10 GB free disk for the image, model cache and outputs
- An OpenCode Go subscription and an API key in `.env` (`OPENCODE_API_KEY`). See [`jev.md`](jev.md).

## Quick start

```bash
docker compose build
./scripts/autoclipping.sh doctor
./scripts/autoclipping.sh run --source /data/sample.mp4 --campaign config/campaigns/example.yaml
```

`run` stops after producing the candidate pool and previews. Pick IDs, then render:

```bash
./scripts/autoclipping.sh select <job_id> --ids c001,c004,c007 --rationale "..." --tags strong_claim,story
./scripts/autoclipping.sh render <job_id>
./scripts/autoclipping.sh qc <job_id>
./scripts/autoclipping.sh post <job_id> --campaign config/campaigns/example.yaml
```

## Sample fixture

`data/sample.mp4` is a local test source. Metadata is recorded here after the first probe:

```text
path: data/sample.mp4
duration: 759.53 s (12:39)
size: 40,689,395 bytes
video: h264, 854x480, 30000/1001 fps, DAR 427:240
audio: aac, 44100 Hz, 2 channels
container: mov/mp4
```

## Configuration

`config/default.toml` is the base config. Campaign YAML can override clip length; CLI flags
(`--min-duration`, `--max-duration`, `--target-duration`) override both. Defaults are 30/120/60 s.

Jev connection settings come from `.env` or the environment:

```env
OPENCODE_API_KEY=oc_sk_...
JEV_BASE_URL=https://opencode.ai/inference/go/systemone/v1
JEV_MODEL=jev-1.14
```

## Measured test (2026-11-18, Ryzen 5 7520U, CPU-only)

Source: `data/sample.mp4` (854×480, 12:39, two-person podcast with cuts).

| Stage | Time |
|---|---:|
| ingest + audio + poster | 5 s |
| transcribe (`small.en`, int8, 6 threads) | 18 min 52 s |
| analyze + frame sheet (20 candidates) | 80 s |
| preview 20 candidates (360×640) | 5 min 33 s |
| render 3 selected clips | 3 min 38 s |
| QC 3 clips (incl. contact sheets) | 1 min 45 s |

Notes:

- `small.en` runs at roughly **1.5× source duration** on this CPU. For sources over ~20 minutes, use `--model base.en` or accept a longer run.
- The sample has two speakers and hard cuts. The v1 reframer falls back to a **full-frame blurred fit** when it sees multiple stable face clusters (safer than cutting a speaker); single-speaker clips get a face-centered crop. Manual `crop_x` overrides are supported in `selection.json`.
- The first 3 clips were reviewed visually: hook card, captions and audio were correct; the multi-face fallback is functional but visually conservative. Phase 3 can add per-scene crops or split-screen.
- Output: `output/20261118-104748-sample/` with 3 clips, `qc.json`, `qc_summary.md`, `posting.csv`.

## FableCut finishing (optional)

FableCut runs on the host, not in the AutoClipping Tool container.

```bash
./scripts/autoclipping.sh fablecut prepare <job_id>
./scripts/fablecut.sh
# finish/reframe/caption in the UI or via MCP
./scripts/autoclipping.sh fablecut collect <job_id> --campaign config/campaigns/example.yaml
```

Requires Node 22+ and Chrome/Edge. FableCut Fast export needs ffmpeg on the host;
without it FableCut starts in real-time export mode. The generated project is
`fablecut-data/project.json`; media/exports are gitignored. See
`docs/fablecut-integration.md` and `.pi/skills/clip-pipeline/references/fablecut.md`.
