# Studio — guided, directory-first workflow

Use this when you want to work **next to the video** and keep every step in one
workspace. It is intentionally human-in-the-loop: no automatic clip choice and
no video preview during selection; FableCut is the preview/editing surface.

## Start

From the folder that contains the video:

```bash
# Git Bash
/c/Users/jhtl/Desktop/clipping/clipforge/scripts/studio.sh

# PowerShell
C:\Users\jhtl\Desktop\clipping\clipforge\scripts\studio.ps1
```

If the folder has one video, it is detected automatically. With several videos
the studio shows a numbered list. You can also pass a file or folder:

```bash
/c/.../clipforge/scripts/studio.sh interview.mp4
```

The wrapper mounts the current folder at `/studio` inside the container and
creates:

```text
<video_stem>_clipforge/
  README.md
  project.json
  audio.wav
  transcript.json
  transcript.md
  candidates.json
  candidates.md
  candidates_sheet.jpg
  clips/
    c001/
      candidate.md/json
      hook.md/json
  fablecut/
    project.json
    media/
    exports/
    START_FABLECUT.ps1 / .sh
  posting.csv
  qc.json / qc_summary.md
```

## Steps

1. **Ingest/probe** — probe the source, extract `audio.wav`, write metadata.
2. **Transcribe** — faster-whisper word timestamps → `transcript.json` +
   readable `transcript.md`.
3. **Analyze** — seed 30–120 s windows and ask for an optional Jev focus
   (for example “hot takes, personal story”; blank = default). Jev scores hook,
   emotion, stakes, clarity and energy, chooses the moment type and duration,
   then writes ranked candidates → `candidates.md/json`.
4. **Review** — no video preview; show scripts and Jev scores. For each
   candidate:
   - `s` select it
   - `d` discard it
   - `n` next / `q` quit
5. **Hooks** — start from the raw opening or type your own. Hooks are saved to
   `clips/<id>/hook.md/json` and persist for the whole clip.
6. **FableCut** — build a project with one sequence per selected clip, source
   media, 20 s pre/post pads, persistent hook and word-timed captions. Open it
   with `fablecut/START_FABLECUT.*`, trim the pads, reframe/caption/adjust, and
   export each sequence named `c001`, `c004`, etc.
7. **Collect** — reads `fablecut/exports/*.mp4`, copies them into
   `clips/<id>/`, runs QC without baked ASS/hook checks, and writes
   `posting.csv`.

Nothing is uploaded.

## Requirements / caveats

- An OpenCode Go subscription and an API key in `.env` (`OPENCODE_API_KEY`). See [`jev.md`](jev.md).
- Node 22+ and Chrome/Edge for FableCut (host, not the ClipForge container).
- FableCut Fast export needs host ffmpeg; without it FableCut uses real-time
  export.
- The 20 s pre/post pads are separate linked clips. Trim or delete them in
  FableCut; captions and the hook start at the real content.
- The hook is persistent; adjust its size/position in FableCut if it covers a
  face.
