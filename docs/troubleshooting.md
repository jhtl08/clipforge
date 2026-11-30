# Troubleshooting

| Symptom | Fix |
|---|---|
| `source must live under /data` | Put the file in `data/`; pass `/data/<name>` inside the container. |
| Docker path converts `/data/...` on Git Bash | Use `./scripts/autoclipping.sh` (sets `MSYS_NO_PATHCONV=1`) or PowerShell. |
| `open() got an unexpected keyword argument 'metadata_errors'` | PyAV too new; keep `av==15.1.0` in `requirements.txt` and rebuild. |
| Transcription very slow | `--model base.en`; shorter source; CPU-only is roughly 1.5× realtime for `small.en` on this laptop. |
| No words / bad transcript | Check audio; try `base.en`; avoid music-only sources. |
| `Jev request failed` | Check `OPENCODE_API_KEY`/`JEV_API_KEY` and `JEV_BASE_URL`; a missing key returns 401. See `docs/jev.md`. |
| Jev returns 422 | The window is too long or a question is malformed; reduce `max_duration` or inspect the response. |
| `selection.json missing` | Run `select` after the user names IDs. |
| Speaker cut off | Inspect preview; the multi-face fallback uses full-frame fit; set `crop_x` for a manual crop. |
| QC loudness warning | Inspect source; loudnorm target is −14 LUFS; re-render if outside −16…−12. |
| Disk full | `clean --job <id>` removes `work/`; output is kept. |
| Container rebuild needed | `docker compose build` after changing requirements or source. |
