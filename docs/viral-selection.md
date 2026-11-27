# Selection

Jev is the selection model. For each 30–120 s window it scores:

- **hook** — stops a cold viewer
- **emotion** — high-arousal feeling
- **stakes** — consequence, money, risk or loss
- **clarity** — a cold viewer can follow it
- **energy** — lively delivery or material

It also chooses a **moment type** (`funny`, `motivational`, `cool`, `other`,
`none`), a **keep** probability and a **duration** from the configured range.

There are no hard gates, tiers or context checks. `candidates.md` shows the
scores, moment, keep probability and chosen duration; the user chooses the final
clips. No model guarantees virality; the scores are decision-model judgments.

Calibrate from `data/feedback/selection_feedback.jsonl`: log selections and
rejections, reasons and tags; after posting, add actual views. After 20–30
decisions, review whether the Jev scores track your outcomes.
