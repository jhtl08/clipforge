# Jev 1.14 selection

AutoClipping Tool uses **Jev 1.14** through the OpenCode Go subscription. Jev is a
System One decision model: it does not write text; it answers typed questions
with calibrated scores and choices.

## API key

Put the OpenCode Console API key in the project `.env` file:

```text
C:\Users\jhtl\Desktop\clipping\autoclipping\.env
```

```env
OPENCODE_API_KEY=oc_sk_...
```

`JEV_API_KEY` is also accepted. `.env` is gitignored; do not commit it.

The key comes from **OpenCode Console → Account → Personal API keys → Add API
key**. It must belong to a workspace with an active Go or Go Plus subscription.

## Endpoint

```env
JEV_BASE_URL=https://opencode.ai/inference/go/systemone/v1
JEV_MODEL=jev-1.14
```

AutoClipping Tool appends `/systemone`, producing:

```text
https://opencode.ai/inference/go/systemone/v1/systemone
```

Authentication is `Authorization: Bearer <OPENCODE_API_KEY>`. The request
contains `model: "jev-1.14"`, one `state`, and typed `questions`.

## What is asked

For each seeded 30–120 s window:

| Question | Type | Output |
|---|---|---|
| Hook | score 0–4 | normalized 0–1 |
| Emotion | score 0–4 | normalized 0–1 |
| Stakes | score 0–4 | normalized 0–1 |
| Clarity | score 0–4 | normalized 0–1 |
| Energy | score 0–4 | normalized 0–1 |
| Moment | choice | `funny`, `motivational`, `cool`, `other`, `none` |
| Keep | noul | probability 0–1 |
| Duration | choice | 30–120 s option |

`total` is the weighted sum of the five dimensions plus the moment bonus. There
are no tiers or context checks. The human chooses the final IDs.

## Optional focus

Add an editorial focus when running analysis:

```bash
./scripts/autoclipping.sh analyze <job_id> --focus "hot takes, personal story"
```

The studio asks for the same text at step 3. Leave it blank to use the default
Jev instructions. A non-empty focus is appended to the scoring, moment and keep
instructions, so it influences those decisions. It is
stored in `candidates.json` under `config.focus` and shown in `candidates.md`.

## Division and overlap

AutoClipping Tool does **not** send the full transcript to Jev. It builds windows of at
most `max_duration` (120 s by default) and sends one state per window. Starts
are at least `candidate_stride` seconds apart (30 s by default), so adjacent
windows overlap by about 90 s. For long sources the stride grows only as needed
to stay within `max_candidates`; windows still overlap whenever the stride is
below `max_duration`.

If a source is longer than the configured cap can cover with overlap, raise
`max_candidates` or shorten `max_duration`.

## Tuning

`config/default.toml`:

```toml
[jev]
base_url = "https://opencode.ai/inference/go/systemone/v1"
model = "jev-1.14"
api_key = ""
timeout = 180.0
max_candidates = 80
candidate_stride = 30.0
```

- `max_candidates` caps requests; the stride grows to cover long videos.
- `candidate_stride` is the minimum spacing between seeded starts.
- `top_n` is how many ranked candidates are written.

If Jev returns `401`, the key is missing or invalid. `403` means the key's
workspace does not have an active Go subscription. There is no heuristic
fallback.
