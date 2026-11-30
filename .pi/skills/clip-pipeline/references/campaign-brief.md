# Campaign brief reference

Campaigns live in `config/campaigns/*.yaml` and are loaded by `autoclipping.brief`.

## Fields

| Field | Required | Notes |
|---|---|---|
| `name` | yes | Used for display/logs |
| `platforms` | no | `tiktok`, `reels`, `shorts`, `x`; default TikTok/Reels/Shorts |
| `rate_cpm` | no | Advertised pay per 1,000 views; informational |
| `threshold` | no | Minimum views before a clip earns; informational for v1 |
| `cap` | no | Max payout per clip; informational for v1 |
| `min_duration` | no | Overrides `config/default.toml` analyze min |
| `max_duration` | no | Overrides analyze max |
| `target_duration` | no | Scoring preference |
| `aspect` | no | `9:16` in v1 |
| `language` | no | Overrides transcription language |
| `required_tags` | no | Appended to `posting.csv` captions |
| `required_handle` | no | Appended to captions |
| `disclosure` | no | Required paid-partnership text |
| `banned_words` | no | Flagged in `posting.csv` notes |
| `music_allowed` | no | If false, do not add music |
| `notes` | no | Human-readable constraints |

## Example

```yaml
name: example-podcast
platforms: [tiktok, reels, shorts]
min_duration: 30
max_duration: 120
target_duration: 60
required_tags: ["#example"]
required_handle: "@example"
disclosure: "Paid partnership with Example"
banned_words: ["guaranteed returns", "get rich"]
music_allowed: false
```

## Validation checklist

- `min_duration < max_duration`; `target_duration` inside the range.
- `threshold`/`cap` match the campaign page if you are using one.
- `disclosure` is present if the post is paid; use the platform's disclosure tool too.
- `banned_words` includes claims the brand/campaign forbids.
- `music_allowed` is true only if the campaign supplies licensed music.
- If the brief is vague or has no written rules, treat it as higher risk and ask the user.
