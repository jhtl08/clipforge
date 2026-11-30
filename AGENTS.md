# AutoClipping Tool — project instructions for Pi

## What this is

A local, review-first clipping pipeline. Long video → candidate moments → transcript/preview review → **user-selected** vertical clips with hook cards, word-synced captions, QC and `posting.csv`. Nothing is uploaded.

Read `PLAN.md` for the approved design and `docs/` for setup/architecture. The research pack in `../research/` is read-only context.

## Environment

- Docker-first. Run everything through the wrappers; do not install host ffmpeg/Python.
- Container paths: source `/data/...`, jobs `/app/jobs/...`, output `/app/output/...`, config `/app/config/...`.
- Host paths: `data/`, `jobs/`, `output/`, `config/`, `assets/`.
- Wrappers: `./scripts/autoclipping.sh` (Git Bash), `.\scripts\autoclipping.ps1` (PowerShell).

## Commands

```bash
./scripts/autoclipping.sh doctor
./scripts/studio.sh          # from a folder containing a video
./scripts/autoclipping.sh ingest --source /data/sample.mp4 --campaign config/campaigns/example.yaml
./scripts/autoclipping.sh transcribe <job_id> [--model base.en]
./scripts/autoclipping.sh analyze <job_id> [--top 20] [--focus "hot takes, personal story"]
./scripts/autoclipping.sh preview <job_id> [--top 20]
./scripts/autoclipping.sh review <job_id> --mode both
./scripts/autoclipping.sh select <job_id> --ids c001,c004 --rationale "..."
./scripts/autoclipping.sh render <job_id>
./scripts/autoclipping.sh qc <job_id>
./scripts/autoclipping.sh post <job_id> --campaign config/campaigns/example.yaml
./scripts/autoclipping.sh fablecut prepare <job_id>
./scripts/autoclipping.sh fablecut collect <job_id> --campaign config/campaigns/example.yaml
./scripts/autoclipping.sh feedback report
./scripts/autoclipping.sh status <job_id>
./scripts/autoclipping.sh run --source /data/sample.mp4 --campaign config/campaigns/example.yaml
```

`run` stops after producing candidates + previews unless `--auto` is explicitly requested.

## Studio workflow (directory-first)

From a folder containing a video, run `./scripts/studio.sh` (Git Bash) or
`.\scripts\studio.ps1` (PowerShell). It creates `<video>_autoclipping/` next to the
video and walks through probe → transcribe → analyze → review → hooks → FableCut
→ collect. Selection is user-driven; there is no video preview during review.
FableCut gets one sequence per selected clip with 20 s pre/post pads, a
persistent hook and prebuilt captions.

`analyze` requires an OpenCode Go key in `.env` (`OPENCODE_API_KEY` or
`JEV_API_KEY`). It calls Jev 1.14 at
`https://opencode.ai/inference/go/systemone/v1/systemone`. It seeds
30–120 s windows (target 60 s); Jev scores hook, emotion, stakes, clarity and
energy, chooses funny/motivational/cool/other/none, a keep probability and a
duration. `--focus` adds an optional editorial focus (for example “hot takes,
personal story”); blank uses the default. There are no tiers or context checks.
See `docs/jev.md`.

## Default workflow

1. `doctor` before starting.
2. `run` (or ingest → transcribe → analyze → preview).
3. Present the candidate table and preview links. Explain Jev's scores/moment/keep; do not invent tiers.
4. **Ask the user which IDs to render.** Do not select unilaterally.
5. `select` with the user's IDs + one-line rationale; keep the selection schema minimal.
6. `render` → `qc`. Show the QC summary and contact sheets.
7. `post` to generate `posting.csv`; the human posts.

Optional FableCut finishing: after selection, `fablecut prepare` builds a FableCut project (one 9:16 sequence per clip, source-based, hook text). Finish/reframe/caption in the FableCut UI or MCP, then `fablecut collect` maps exports back, runs QC with `require_graphics=False`, and regenerates `posting.csv`. Do not overwrite manual FableCut edits; use versions/patch/locks.

## Guardrails

- **Default selection is user choice.** Never write `selection.json` without an explicit user decision. `--auto` is a baseline only and requires the user to ask for it.
- Present candidates with both transcript and preview links; state a recommendation, then ask.
- Capture the user's rationale/tags in `selection.json` and `feedback.jsonl`.
- Never modify files under `data/`; jobs read sources, never write to them.
- Never upload or post. `posting.csv` is the handoff.
- Never run `clean --all` without explicit confirmation. `clean --job` only removes `work/`.
- Read the campaign brief before rendering. Do not add unlicensed music or misleading edits.
- Never add a dependency without updating `requirements.txt`/`pyproject.toml`, rebuilding and running tests.
- Always run `doctor` before a job and `qc` after rendering. A failing QC must be reported, not hidden.
- Long jobs: use `interactive_shell` dispatch or background + log tail; report the job ID. Don't hold one bash call for >10 minutes.

## Definition of done (job)

- `job.json` stages complete (or explicitly skipped with a reason).
- **N** clips in `output/<job>/clips/` where N = the user's selection (0 is valid), each with mp4/ass/hook/thumb/json.
- `qc.json` pass (or warnings explained in `review.md`).
- `posting.csv` generated with disclosure/tags; status `needs_review`.
- `review.md` records the selection, rationale, risks and posting order.
- No source file modified; no upload executed.

## Testing

```bash
docker compose run --rm --entrypoint pytest autoclipping -q
docker compose run --rm --entrypoint ruff autoclipping check src tests
```

## Skill

Read `.pi/skills/clip-pipeline/SKILL.md` before a review or render. Use `references/viral-selection.md` for Jev's dimensions and moment types; do not invent a new selection rubric each run.

## Project map

- `src/autoclipping/` — CLI and pipeline modules
- `.pi/skills/clip-pipeline/` — review workflow, Jev signals, checks
- `.pi/prompts/` — `/clip-*` commands
- `config/` — defaults and campaign briefs
- `data/` — sources and feedback log (gitignored)
- `jobs/` — intermediates and candidate artifacts
- `output/` — final clips, QC and posting manifest
- `<video>_autoclipping/` — studio workspace (next to the video; not in this repo)
- `fablecut-data/` — generated FableCut project/media/exports (gitignored)
- `assets/` — Anton font + YuNet model (licenses included)
- `tests/` — unit and integration tests
- `docs/jev.md` — Jev setup, request shape, duration/padding
