# QC checklist

Run `./scripts/autoclipping.sh qc <job>` after rendering. Read `output/<job>/qc_summary.md` and the per-clip `contact.jpg`.

## Automated checks

| Check | Pass |
|---|---|
| Container/codecs | MP4, H.264 video, AAC audio |
| Resolution | 1080×1920, SAR 1:1 |
| Duration | within campaign/config min–max |
| Frame rate | 30 fps |
| Audio | at least one audio stream |
| Loudness | −16 to −12 LUFS (target −14) |
| Black frames | none >0.2 s |
| Silence | fewer than 3 long silences |
| Captions | `.ass` exists, >100 bytes |
| Hook | `_hook.png` exists, >100 bytes |
| File size | <200 MB |
| Contact sheet | generated |

## Visual review (agent/human)

- [ ] Hook is readable in the first 2 s and not under platform UI.
- [ ] Face(s) not cropped at the forehead/chin; speaker not cut off.
- [ ] Multi-speaker clips use the full-frame fit fallback or a manual crop that keeps the speaker in frame.
- [ ] Captions are in sync at the start, middle and end.
- [ ] Captions do not cover the mouth or key visual.
- [ ] No black/empty frames; no accidental private information.
- [ ] Audio is clear, not clipped, no music the campaign did not license.
- [ ] Clip starts on the hook, ends on the payoff; no trailing filler.
- [ ] Disclosure is present in `posting.csv` and will be set in the platform tool.
- [ ] Campaign tags/handle and duration are correct.

## Failure policy

- Technical fail: do not post; fix and re-render.
- Warning: inspect; explain in `review.md` if acceptable.
- Never mark a failing clip as pass because it "looks fine" on a phone.
