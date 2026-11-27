# Jev selection signals

Jev is the selection model. It scores each 30–120 s window on **hook,
emotion, stakes, clarity and energy** (0–4, normalized 0–1), chooses a moment
type, returns a keep probability and chooses a duration.

Moment types:

- **funny** — joke/punchline, hilarious action, laughter
- **motivational** — poignant, motivating or quotable message
- **cool** — cool line, reveal, one-liner or satisfying payoff
- **other** — good clip, none of the above
- **none** — not publishable standalone

There are no hard gates, tiers or context checks. The user chooses. Scores are
decision-model judgments, not guarantees; say so when recommending.

The `total` is a weighted sum of the five dimensions plus a bonus for a funny,
motivational or cool moment. `keep` is shown separately.

Calibrate from `data/feedback/selection_feedback.jsonl`: log selections and
rejections, reasons and tags; after posting, add actual views. After 20–30
decisions, review whether Jev scores track outcomes.
