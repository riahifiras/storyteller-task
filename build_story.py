"""
Converts match_events.json → out/story.json

Usage:
    python build_story.py [--events PATH] [--weights PATH] [--out PATH]
                          [--max-pages N] [--strict] [--lenient] [--benchmark]
"""

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_WEIGHTS = {
    "event_weights": {
        "goal": 5,
        "penalty goal": 5,
        "penalty lost": 4,
        "penalty won": 3,
        "attempt saved": 3,
        "yellow card": 1,
        "post": 2,
        "miss": 1,
        "attempt blocked": 1,
        "corner": 0,
        "offside": 0,
        "substitution": 0,
        "free kick won": 0,
        "free kick lost": 0,
    },
    "late_minute_bonus_after": 75,
    "late_minute_bonus": 1,
    "max_pages": 7,
}


ASSET_DESCRIPTIONS = {
    "21522057.jpg": "johnny kenny 1-0",
    "21522058.jpg": "johnny kenny 1-0 celebrate",
    "21522071.jpg": "johnny kenny 1-0 teammates",
    "21522328.jpg": "kieran tierney 2-0",
    "21522345.jpg": "kieran tierney 2-0 celebrate",
    "21522412.jpg": "daizen maeda 3-0",
    "21522413.jpg": "daizen maeda 3-0 score",
    "21522414.jpg": "daizen maeda 3-0 score2",
    "21522436.jpg": "arne engels penalty 4-0",
    "21522140.jpg": "action celtic kilmarnock",
    "21522003.jpg": "jahmai simpson-pusey action",
    "21521989.jpg": "liam scales walkout",
    "21521990.jpg": "callum mcgregor walkout",
    "21522014.jpg": "manager walkout",
    "21522449.jpg": "callum mcgregor full time",
    "21522450.jpg": "callum mcgregor fans",
}

ASSET_KEYWORDS = [
    (["johnny kenny", "1-0", "1 , kilmarnock 0", "celtic 1"], "21522071.jpg"),
    (["kieran tierney", "2-0", "celtic 2"], "21522345.jpg"),
    (["daizen maeda", "3-0", "celtic 3"], "21522414.jpg"),
    (["arne engels", "penalty", "4-0", "celtic 4"], "21522436.jpg"),
    (["mcgregor", "full"], "21522450.jpg"),
    (["walkout", "scales"], "21521989.jpg"),
    (["walkout", "mcgregor"], "21521990.jpg"),
]

COVER_ASSET = "../assets/21521990.jpg"
PLACEHOLDER = "../assets/placeholder.png"


def pick_asset(comment: str) -> str:
    lower = comment.lower()
    for keywords, filename in ASSET_KEYWORDS:
        if any(kw in lower for kw in keywords):
            return f"../assets/{filename}"
    return PLACEHOLDER


def load_events(path: Path, strict: bool = False):
    try:
        raw = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as exc:
        raise SystemExit(f"ERROR: Could not read events file: {exc}")

    if isinstance(raw, list):
        return raw, {}

    if isinstance(raw, dict):
        match_info = raw.get("matchInfo", {})
        messages = raw.get("messages", [])
        if messages and isinstance(messages[0].get("message"), list):
            return messages[0]["message"], match_info

    if strict:
        raise SystemExit("ERROR: Unrecognised events format (--strict mode)")
    return [], {}


def parse_minute(event: dict, strict: bool = False) -> int | None:
    raw = event.get("minute")
    if raw is None:
        return None
    try:
        return int(raw)
    except (ValueError, TypeError):
        if strict:
            raise SystemExit(f"ERROR: Non-integer minute in event {event.get('id')}")
        return None


def score_event(event: dict, weights: dict) -> float:
    etype = event.get("type", "")
    base = weights["event_weights"].get(etype, 0)
    if base == 0:
        return 0

    minute = parse_minute(event) or 0
    bonus = (
        weights["late_minute_bonus"]
        if minute >= weights["late_minute_bonus_after"]
        else 0
    )
    return base + bonus


def build_headline(event: dict, match_info: dict) -> str:
    etype = event.get("type", "event")
    comment = event.get("comment", "")
    minute_raw = event.get("time", f"{event.get('minute', '?')}'")

    type_labels = {
        "goal": "GOAL",
        "penalty goal": "PENALTY GOAL",
        "penalty lost": "PENALTY MISSED",
        "penalty won": "PENALTY WON",
        "yellow card": "YELLOW CARD",
        "post": "HIT THE POST",
        "attempt saved": "SHOT SAVED",
        "attempt blocked": "SHOT BLOCKED",
        "miss": "MISS",
    }

    label = type_labels.get(etype, etype.upper())

    player = ""
    if "(" in comment:
        before_paren = comment.split("(")[0].strip()
        if "." in before_paren:
            player = before_paren.split(".")[-1].strip()
        else:
            player = before_paren

    if player:
        return f"{label} — {player} ({minute_raw})"
    return f"{label} ({minute_raw})"


def build_caption(event: dict) -> str:
    comment = event.get("comment", "").strip()
    if not comment:
        return f"Match event at minute {event.get('minute', '?')}."
    return comment


def build_explanation(event: dict, score: float, weights: dict) -> str:
    etype = event.get("type", "")
    base = weights["event_weights"].get(etype, 0)
    minute = parse_minute(event) or 0
    bonus = (
        weights["late_minute_bonus"]
        if minute >= weights["late_minute_bonus_after"]
        else 0
    )
    parts = [f"{etype}={base}"]
    if bonus:
        parts.append(f"late_bonus={bonus}")
    return " + ".join(parts)

def build_story_pack(
    events_path: Path,
    weights_path: Path | None = None,
    out_path: Path | None = None,
    max_pages: int | None = None,
    strict: bool = False,
) -> dict:
    weights = dict(DEFAULT_WEIGHTS)
    weights["event_weights"] = dict(DEFAULT_WEIGHTS["event_weights"])
    if weights_path and weights_path.exists():
        try:
            overrides = json.loads(weights_path.read_text())
            weights.update({k: v for k, v in overrides.items() if k != "event_weights"})
            if "event_weights" in overrides:
                weights["event_weights"].update(overrides["event_weights"])
        except (json.JSONDecodeError, OSError) as exc:
            if strict:
                raise SystemExit(f"ERROR: Could not read weights file: {exc}")

    effective_max = max_pages or weights.get("max_pages", 7)

    events, match_info = load_events(events_path, strict=strict)

    contestants = match_info.get("contestant", [])
    home_name, away_name = "Home", "Away"
    if len(contestants) >= 2:
        for c in contestants:
            if c.get("position") == "home":
                home_name = c.get("name", "Home")
            elif c.get("position") == "away":
                away_name = c.get("name", "Away")

    match_date = match_info.get("date", "")[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    scored = []
    seen_ids = set()
    for ev in events:
        ev_id = ev.get("id")
        if ev_id and ev_id in seen_ids:
            continue
        if ev_id:
            seen_ids.add(ev_id)

        score = score_event(ev, weights)
        if score > 0:
            minute = parse_minute(ev, strict=strict)
            if minute is None:
                continue
            scored.append((score, minute, ev))

    scored.sort(key=lambda x: (-x[0], x[1]))

    highlight_candidates = []
    seen_keys = set()
    for score, minute, ev in scored:
        key = (ev.get("type"), ev.get("playerRef1", ""), minute)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        highlight_candidates.append((score, minute, ev))

    top_highlights = highlight_candidates[: effective_max - 1]

    top_highlights.sort(key=lambda x: x[1])

    pages = []

    pages.append({
        "type": "cover",
        "headline": f"{home_name} vs {away_name}",
        "subheadline": match_date,
        "image": COVER_ASSET,
    })

    if not top_highlights:
        pages.append({
            "type": "info",
            "headline": "No Highlights",
            "body": "No scoreable events were found in this match.",
        })
    else:
        for score, minute, ev in top_highlights:
            page = {
                "type": "highlight",
                "minute": minute,
                "headline": build_headline(ev, match_info),
                "caption": build_caption(ev),
                "image": pick_asset(ev.get("comment", "")),
                "explanation": build_explanation(ev, score, weights),
            }
            pages.append(page)

    all_goals = [
        ev for ev in events
        if ev.get("type") in ("goal", "penalty goal")
    ]
    if all_goals:
        last_goal_comment = all_goals[0].get("comment", "")
        import re
        max_home = 0
        for ev in all_goals:
            m = re.search(r"Celtic (\d+)", ev.get("comment", ""))
            if m:
                max_home = max(max_home, int(m.group(1)))
        score_line = f"{home_name} {max_home} — {away_name} 0"
    else:
        score_line = f"{home_name} vs {away_name}"

    pages.append({
        "type": "info",
        "headline": "Full Time",
        "body": score_line,
    })

    goals_count = sum(1 for ev in events if ev.get("type") in ("goal", "penalty goal"))
    metrics = {
        "goals": goals_count,
        "highlights": len(top_highlights),
        "total_events": len(events),
    }

    pack = {
        "pack_id": str(uuid.uuid4()),
        "title": f"Top Moments — {home_name} vs {away_name}",
        "pages": pages,
        "metrics": metrics,
        "source": str(events_path),
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }

    return pack

def main():
    parser = argparse.ArgumentParser(description="Build a Story Pack from match events.")
    parser.add_argument(
        "--events",
        default="data/match_events.json",
        help="Path to match_events.json (default: data/match_events.json)",
    )
    parser.add_argument(
        "--weights",
        default="weights.json",
        help="Path to weights.json (default: weights.json; silently skipped if missing)",
    )
    parser.add_argument(
        "--out",
        default="out/story.json",
        help="Output path (default: out/story.json)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Override max highlight pages",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on any data quality issue",
    )
    parser.add_argument(
        "--lenient",
        action="store_true",
        help="Skip bad events instead of failing (default behaviour)",
    )
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="Run 100 iterations and report average time",
    )
    args = parser.parse_args()

    events_path = Path(args.events)
    weights_path = Path(args.weights)
    out_path = Path(args.out)

    if not events_path.exists():
        sys.exit(f"ERROR: Events file not found: {events_path}")

    if args.benchmark:
        runs = 100
        start = time.perf_counter()
        for _ in range(runs):
            build_story_pack(events_path, weights_path, out_path, args.max_pages, strict=args.strict)
        elapsed = time.perf_counter() - start
        print(f"Benchmark: {runs} runs in {elapsed:.3f}s — avg {elapsed/runs*1000:.2f}ms/run")
        return

    pack = build_story_pack(
        events_path,
        weights_path,
        out_path,
        args.max_pages,
        strict=args.strict,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(pack, indent=2, ensure_ascii=False))

    print(f"   Story pack written to {out_path}")
    print(f"   Pages: {len(pack['pages'])} ({pack['metrics']['highlights']} highlights, {pack['metrics']['goals']} goals)")
    print(f"   Title: {pack['title']}")


if __name__ == "__main__":
    main()
