# DECISIONS.md

## Heuristic: event scoring

Events are scored with a weighted sum plus an optional late-minute bonus.

### Weights (from `weights.json`)

| Event type | Base score | Rationale |
|---|---|---|
| `goal` | 5 | The defining match moment |
| `penalty goal` | 5 | Same narrative weight as an open-play goal |
| `penalty lost` | 4 | High drama even without a goal |
| `penalty won` | 3 | Turning-point potential |
| `attempt saved` | 3 | Keeper heroics are compelling |
| `post` | 2 | Near-miss tension |
| `miss` | 1 | Noteworthy but lower stakes |
| `yellow card` | 1 | Context for the match narrative |
| `attempt blocked` | 1 | Defensive highlight |
| `corner`, `offside`, `substitution`, etc. | 0 | Operational, not narrative |

### Late-minute bonus

Events at or after minute 75 receive +1. This lets a goal at 90' beat an equivalent event at 10' — matching how fans and editors weigh late drama.

### Selection and ordering

1. Score all events; discard those with score = 0.
2. Sort by **descending score**, then **ascending minute** (stable tiebreak).
3. Deduplicate by `(type, playerRef1, minute)` key, keeping the first occurrence.
4. Take the top `max_pages - 1` highlights (default 6).
5. **Re-sort selected highlights chronologically** — telling the match story in time order is more narrative than showing highest-ranked first.

## Edge cases handled

| Case | Behaviour |
|---|---|
| Empty event list | Cover + "No Highlights" info slide |
| All events score 0 | Cover + "No Highlights" info slide |
| Duplicate event IDs in source | Second occurrence silently dropped |
| Semantically identical events (same type/player/minute, different ID) | Deduplicated — keeps first |
| `minute` field is non-integer | In lenient mode: event skipped; in strict mode: exit |
| Missing `playerRef1` | Empty string used in dedup key (safe) |
| `weights.json` missing | Falls back to hard-coded defaults silently |
| `weights.json` malformed | Lenient: ignored; strict: exit |

## Trade-offs

- **Flat list vs nested Opta format**: The builder auto-detects both. The real `match_events.json` uses the nested `{matchInfo, messages[0].message}` wrapper; tests also cover flat arrays.
- **Image matching**: Keyword matching on the `comment` field against known photo descriptions. This is intentionally simple — a real system would have a media asset service with event IDs.
- **Score line**: Derived by scanning all goal comments for the highest "Celtic N" occurrence. Works for this data; would need rework for multi-team or away-team-scoring contexts.
- **`pack_id` vs `story_id`**: The schema marks `pack_id` as required and `story_id` as optional. We use `pack_id` with a fresh UUID per run. `story_id` is omitted intentionally.
- **No external dependencies**: The builder uses only the Python standard library, making it trivially installable and portable.

## What I'd do with more time

- AI-assisted captions (see stretch goal) with an eval script checking minute/player/score are all present.
- A proper asset-service lookup (event ID → photo ID mapping).
- Away-team goal detection for the score line.
- A `--watch` mode that rebuilds on file change for live preview development.
