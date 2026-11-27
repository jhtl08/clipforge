# Caption and hook style

## Captions

- Format: burned-in ASS, 1080×1920, 30 fps.
- Font: Anton (SIL OFL 1.1) at `assets/fonts/Anton-Regular.ttf`.
- Style: `highlight` (current word yellow `#FFD400`, 112%; rest white; black outline).
- Line: max 4 words / 20 chars; 1–2 lines; no more than two lines on screen.
- Position: bottom, `MarginV=360` at 1080×1920 (above TikTok/Reels UI).
- Uppercase: on; strip braces/backslashes.
- Timing: word-level from faster-whisper; clip-relative. Keep lines alive until the next line starts, with a 0.4 s linger.
- Safe zones: avoid top 10–15%, bottom 20–25%, right 10–15% on TikTok/Reels.
- Readability: high contrast, no thin fonts, no long words split mid-line.
- Spot-check three points: first line, middle, last line. If captions lag, the source timestamps or trim are wrong.

## Hook card

- 1–2 lines, 78–92 px Anton; white with 6 px black stroke; key word yellow.
- Top margin ~13–15% (below platform top UI); native job renderer shows 0–2.8 s with a fade; the studio/FableCut path persists it for the whole clip.
- Keep under ~42 characters; do not fabricate a claim the clip does not pay off.
- If the automatic hook is weak, override `hook_text` in `selection.json`.

## Caption styles available

`karaoke` (sweep), `highlight` (default), `reveal` (word-by-word), `pop` (one big word). Config: `config/default.toml` → `[caption]`. Per-clip override: `caption_style` in `selection.json`.

## Common problems

- **Captions cover the face:** move the face crop up or lower the caption block; do not shrink below ~64 px.
- **Line breaks mid-phrase:** the ported chunker keeps function words with the next line; if it still reads badly, edit the ASS or override `max_words`.
- **Too much text:** split the clip or cut the setup; captions are not a transcript.
- **Text under UI:** reduce `margin_v` only if you have checked the target platform; keep the block above the bottom 20%.
