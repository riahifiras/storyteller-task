# Storyteller Story Pack Builder

Converts `data/match_events.json` → `out/story.json` — a JSON bundle of slides (Pages) ready for the preview viewer.

## Quick start

```bash
# Python 3.10+ required, no external packages needed
python build_story.py

# Open the preview
open preview/index.html   # then File Picker → select out/story.json
```

## CLI options

| Flag | Default | Description |
|---|---|---|
| `--events PATH` | `data/match_events.json` | Input events file |
| `--weights PATH` | `weights.json` | Ranking weights (skipped if missing) |
| `--out PATH` | `out/story.json` | Output pack path |
| `--max-pages N` | from `weights.json` | Override max highlight slides |
| `--strict` | off | Fail loudly on any data quality issue |
| `--lenient` | on | Skip bad events, always produce output |
| `--benchmark` | off | Run 100 iterations, print avg ms/run |

## Running tests

```bash
pip install pytest
python -m pytest tests/ -v
```

29 tests covering all 7 invariants from `tests/invariants.md`.

## Repository layout

```
build_story.py          ← main CLI script
weights.json            ← tunable ranking weights
data/                   ← match events + squad files
assets/                 ← match photos + placeholder.png
out/                    ← generated story.json lives here
preview/index.html      ← browser-based slide viewer
schema/                 ← JSON Schema for output pack
tests/test_builder.py   ← 29 pytest tests
DECISIONS.md            ← heuristic rationale + trade-offs
AI_USAGE.md             ← how AI was used
```

## Output format

1. **Cover page** — match title + walkout photo
2. **Highlight pages** — top events (goals, penalties, saves) in chronological order, each with an `explanation` field showing its score
3. **Full Time info page** — final score
4. *(fallback only)* **No Highlights info page** — when no events pass the threshold
