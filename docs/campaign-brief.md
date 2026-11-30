# Campaign brief

Campaigns are YAML files in `config/campaigns/`. The full field reference is
`.pi/skills/clip-pipeline/references/campaign-brief.md`.

Minimum useful brief:

```yaml
name: example-podcast
platforms: [tiktok, reels, shorts]
min_duration: 30
max_duration: 120
target_duration: 60
required_tags: ["#example"]
required_handle: "@example"
disclosure: "Paid partnership with Example"
banned_words: ["guaranteed returns"]
music_allowed: false
```

`autoclipping` uses the duration/language fields as overrides; `posting.csv` uses tags, handle, disclosure and banned words. It never uploads.
