# AI_USAGE.md

## Where AI helped

| Area | How AI was used | Verification method |
|---|---|---|
| **Scaffolding** | Generated the initial structure of `build_story.py` (argument parsing, function skeletons) | Read every line; rewrote scoring and dedup logic manually |
| **Test suite** | Suggested test class names and `make_event()` helper pattern | Verified all 29 tests pass and cover the invariants from `tests/invariants.md` |
| **Documentation** | Drafted `DECISIONS.md` trade-offs section | Reviewed for accuracy against actual code behaviour |
| **Asset-matching logic** | Suggested keyword-matching approach for photo assignment | Manually verified output against `assets/asset_descriptions.json` |

## Where I chose not to use AI

- **Scoring weights**: I read the `weights.example.json` from the scaffold and the event type list from the data, then set values manually based on football domain knowledge (goals > saves > cards).
- **Opta format parsing**: Wrote the `load_events()` auto-detection logic by hand after inspecting the actual JSON structure, AI-generated parsing code tends to be brittle on nested structures.
- **Deduplication key design**: Chose `(type, playerRef1, minute)` deliberately rather than accepting a suggested approach, because event IDs in the source data can differ for logically identical events (e.g. corrected timestamps).

## Notes on correctness

All AI-generated code was read line-by-line and tested before inclusion. The test suite (`tests/test_builder.py`) was used as the primary correctness signal, not AI confidence.
