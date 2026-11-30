---
description: Finish the selected AutoClipping Tool clips in FableCut, with manual UI overrides
argument-hint: "<job_id>"
---
Load the `clip-pipeline` skill and read `references/fablecut.md`.

1. Build the FableCut project from the user's selection:
   ```bash
   ./scripts/autoclipping.sh fablecut prepare "$1"
   ```
   Do not overwrite an existing project unless the user explicitly approves `--force`.

2. Start FableCut if it is not running:
   ```bash
   ./scripts/fablecut.sh
   ```
   It serves `http://localhost:7777` and uses `fablecut-data/`.

3. Call `fablecut_status`, then `fablecut_get_project {compact:true}`. The project has one sequence per selected clip (`c001`, `c004`, ...).

4. For each sequence the user wants to finish:
   - `fablecut_versions` before agent edits.
   - Open it only when needed (`fablecut_patch_project {op:"openSequence", id:"c001"}`).
   - If the blueprint says `skip_reframe:false`, run `fablecut_reframe {follow:true, smooth:0.5}`.
   - Run `fablecut_captions {style:"highlight"}` after the cut is final.
   - Check a frame with `fablecut_frame {time}`; do not claim a crop/caption is good without looking.
   - The hook is already a text clip at `content_start`; the pre/post pads are separate clips. Trim or delete the pads before exporting. Adjust the hook only if the user asks.

5. **User override is the point.** Ask the user to open the timeline and adjust crop, hook and captions directly. Use `fablecut_patch_project` for targeted changes, never overwrite `project.json`; respect locked clips/tracks. Lock the sequence after sign-off.

6. Export each approved sequence with a clip id as the filename, e.g.
   `fablecut_export {preset:"tiktok", name:"c001"}`.
   If Fast export fails because host ffmpeg is missing, use the UI's Realtime export or install ffmpeg for FableCut.

7. Bring exports back:
   ```bash
   ./scripts/autoclipping.sh fablecut collect "$1" --campaign config/campaigns/example.yaml
   ```
   This maps exports by clip id, runs QC without requiring baked ASS/hook files, and regenerates `posting.csv`.

Never upload or post. Ask before destructive/overwriting actions.
