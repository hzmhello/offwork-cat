"""Persona, phrase and pose customization engine for OffWork Cat.

Pure-stdlib module (no PIL / Win32) so it can be unit-tested independently.
The main application passes its built-in defaults in, and this module merges
``custom/personas/<id>/`` on top of them, validates the result and exposes
compiled phrase / pose runtime objects.
"""

import copy
import json
import os
import random
import re
import shutil
import string
import unicodedata
from collections import deque
from datetime import datetime
from pathlib import Path


SCHEMA_VERSION = 1
PERSONA_FORMAT = "offwork-cat-persona"

PLACEHOLDERS = frozenset({
    "cat", "user", "partner", "pronoun", "time", "date", "weekday", "greeting",
    "remain", "remain_min", "overtime", "min", "break_min", "fish_count",
    "rounds", "round", "level", "affection", "status", "delta",
})

PROMPT_ONLY_VARS = frozenset({"remain", "remain_min"})

WHEN_KEYS = frozenset({
    "time_range", "weekday", "phase", "min_affection", "max_affection",
    "min_level", "max_level", "pose", "partner", "fed_count_min",
    "fed_count_max", "workday", "idle_min",
})

PHASES = frozenset({
    "before_work", "working_early", "working_mid", "working_soon",
    "off_work", "pomo", "overtime", "rest_day",
})

PALETTE_KEYS = ("accent", "bubble_bg", "bubble_border", "bubble_fg", "card_accent")
GENDERS = ("female", "male", "neutral")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}\Z")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}\Z")
FIELD_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def display_width(text):
    """Approximate terminal/card width: CJK & fullwidth = 2, halfwidth = 1."""
    total = 0
    for ch in str(text):
        if unicodedata.combining(ch):
            continue
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            total += 2
        elif ch in ("\n", "\r", "\t"):
            continue
        else:
            total += 1
    return total


def truncate_display(text, max_units, ellipsis="…"):
    """Truncate text so its display width fits max_units."""
    if max_units <= 0:
        return ""
    if display_width(text) <= max_units:
        return text
    limit = max(1, max_units - display_width(ellipsis))
    out = []
    used = 0
    for ch in str(text):
        w = display_width(ch)
        if used + w > limit:
            break
        out.append(ch)
        used += w
    return "".join(out).rstrip() + ellipsis


def wrap_display(text, max_units, max_lines=2):
    """Wrap text by display width, preferring punctuation/space break points."""
    text = str(text)
    if max_units <= 0:
        return [""]
    if " | " in text:
        parts = [p.strip() for p in text.split(" | ", 1)]
        lines = [truncate_display(p, max_units) for p in parts]
        return lines[:max_lines] if max_lines > 0 else lines
    if display_width(text) <= max_units:
        return [text]

    lines = []
    remaining = text
    while remaining and (max_lines <= 0 or len(lines) < max_lines - 1):
        used = 0
        cut = 0
        last_break = 0
        for idx, ch in enumerate(remaining):
            w = display_width(ch)
            if used + w > max_units:
                break
            used += w
            cut = idx + 1
            if ch in "，。！？；、,.!?; ":
                last_break = idx + 1
        if cut == 0:
            cut = 1
        if cut >= len(remaining):
            lines.append(remaining)
            return lines
        if last_break >= max(2, cut // 3):
            cut = last_break
        lines.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()

    if remaining:
        if max_lines <= 0:
            lines.append(remaining)
        else:
            # Last allowed line: truncate with ellipsis if still too wide.
            lines.append(truncate_display(remaining, max_units))
    return lines or [""]


def safe_format(template, values):
    """Format only whitelisted, simple ``{name}`` fields; never raise or eval."""
    if not isinstance(template, str):
        return str(template)
    out = []
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError:
        return template
    for literal, field, spec, conv in parsed:
        out.append(literal)
        if field is None:
            continue
        if field == "":
            out.append("{}")
            continue
        if not FIELD_RE.match(field) or field not in values:
            out.append("{" + field + "}")
            continue
        val = values[field]
        try:
            if spec and "{" not in spec:
                out.append(format(val, spec))
            else:
                out.append(str(val))
        except (ValueError, TypeError):
            out.append(str(val))
    return "".join(out)


def parse_hhmm(value):
    parts = str(value).strip().split(":")
    if len(parts) != 2:
        raise ValueError("bad time: %r" % (value,))
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("time out of range: %r" % (value,))
    return hour, minute


def hhmm_to_min(value):
    h, m = parse_hhmm(value)
    return h * 60 + m


def in_time_range(now_hhmm, start_hhmm, end_hhmm):
    """Check HH:MM against a range; start > end means overnight."""
    try:
        t = hhmm_to_min(now_hhmm)
        a = hhmm_to_min(start_hhmm)
        b = hhmm_to_min(end_hhmm)
    except (ValueError, TypeError):
        return False
    if a <= b:
        return a <= t <= b
    return t >= a or t <= b


def greeting_for(hour):
    if 5 <= hour < 9:
        return "早上好"
    if 9 <= hour < 12:
        return "上午好"
    if 12 <= hour < 18:
        return "下午好"
    if 18 <= hour < 23:
        return "晚上好"
    return "夜深了"


def deep_merge(base, override):
    """Recursively merge dicts; arrays and scalars in override replace base."""
    if not isinstance(base, dict) or not isinstance(override, dict):
        return copy.deepcopy(override)
    merged = copy.deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], val)
        else:
            merged[key] = copy.deepcopy(val)
    return merged


# ---------------------------------------------------------------------------
# Built-in defaults (persona / poses / bindings / idle pools)
# ---------------------------------------------------------------------------


DEFAULT_PERSONA = {
    "schema_version": SCHEMA_VERSION,
    "id": "default",
    "name": "小猫",
    "user_name": "铲屎官",
    "breed": "",
    "gender": "neutral",
    "pronoun": "TA",
    "age": "",
    "backstory": "",
    "personality": {
        "traits": [],
        "energy": 0.6,
        "clinginess": 0.6,
        "foodie": 0.5,
        "vocal": 0.5,
        "laziness": 0.4,
    },
    "voice": {
        "tone": "治愈",
        "self_ref": "我",
        "particles": ["喵"],
        "emoji": False,
        "max_chars": 18,
        "dialect": "none",
    },
    "routine": {
        "sleep_hours": ["23:00", "07:00"],
        "active_hours": ["07:00", "23:00"],
        "nap_chance": 0.3,
        "greet_on_return": True,
    },
    "likes": [],
    "dislikes": [],
    "portrait": {
        "sprites_dir": "sprites",
        "scale": 1.0,
        "anchor": [0.5, 1.0],
        "flip_x": False,
        "palette": {},
    },
    "partner": {
        "enabled": False,
        "persona_id": "default-partner",
        "name": "暖橘",
        "offset_x": 58,
    },
    "levels": [],
}


_DEFAULT_ZONES = {
    "head": [0.18, 0.0, 0.82, 0.45],
    "body": [0.10, 0.42, 0.90, 0.84],
    "paw": [0.22, 0.78, 0.78, 1.0],
    "tail": [0.70, 0.60, 1.0, 0.98],
}


def _pose_def(key, sprite=None, breath=None, zones=None):
    return {
        "sprite": sprite or ("builtin:" + key),
        "frames": [],
        "fps": 0,
        "frame_durations": [],
        "scale": 1.0,
        "anchor": [0.5, 1.0],
        "flip_x": False,
        "breath": breath or {"amplitude": 0.012, "speed": 1.35},
        "hit_zones": copy.deepcopy(zones or _DEFAULT_ZONES),
        "particles": {"idle": "", "rate": 0.02},
        "next": "",
        "loop": True,
    }


BUILTIN_POSES = {
    "peek": _pose_def("peek", breath={"amplitude": 0.008, "speed": 1.0}),
    "sleep": _pose_def("sleep", breath={"amplitude": 0.006, "speed": 0.6}),
    "loaf": _pose_def("loaf", breath={"amplitude": 0.010, "speed": 1.1}),
    "fishing": _pose_def("fishing", breath={"amplitude": 0.012, "speed": 1.3}),
    "lie": _pose_def("lie", breath={"amplitude": 0.008, "speed": 0.8}),
    "play": _pose_def("play", breath={"amplitude": 0.018, "speed": 1.9}),
    "sit": _pose_def("sit", breath={"amplitude": 0.012, "speed": 1.35}),
    "stretch": _pose_def("stretch", breath={"amplitude": 0.016, "speed": 1.2}),
    "groom": _pose_def("groom", breath={"amplitude": 0.010, "speed": 1.2}),
    "curious": _pose_def("curious", breath={"amplitude": 0.012, "speed": 1.5}),
    "litter": _pose_def("litter", breath={"amplitude": 0.010, "speed": 1.2}),
    "eat": _pose_def("eat", breath={"amplitude": 0.012, "speed": 1.4}),
    "knead": _pose_def("knead", breath={"amplitude": 0.014, "speed": 1.6}),
}
BUILTIN_POSES["sleep"]["particles"] = {"idle": "zzz_bubble", "rate": 0.018}
# Litter pose alternates: frame 1 squatting in the litter box, frame 2 burying it.
BUILTIN_POSES["litter"]["frames"] = ["builtin:litter1", "builtin:litter2"]
BUILTIN_POSES["litter"]["fps"] = 1
# Natural frame pacing (seconds per frame) for multi-frame breed sprites (<pose>_f1..f4.png).
BUILTIN_POSES["sit"]["frame_durations"] = [2.6, 0.08, 0.14, 0.09]
BUILTIN_POSES["loaf"]["frame_durations"] = [2.8, 0.9, 0.28, 0.85]
BUILTIN_POSES["sleep"]["frame_durations"] = [1.05, 0.95, 0.75, 1.0]
BUILTIN_POSES["play"]["frame_durations"] = [0.18, 0.15, 0.18, 0.16]
BUILTIN_POSES["eat"]["frame_durations"] = [0.24, 0.22, 0.24, 0.28]


BUILTIN_IDLE_POOLS = {
    "docked": ["peek", "loaf", "curious", "groom", "knead"],
    "free": ["sit", "loaf", "sleep", "lie", "play", "fishing", "stretch", "groom", "curious",
             "litter", "eat", "knead"],
    "night": ["sleep", "loaf"],
    "before_work": ["loaf", "sit", "stretch", "groom", "eat"],
    "working_soon": ["play", "sit", "curious", "knead"],
    "off_work": ["play", "fishing", "lie", "stretch", "eat", "knead"],
    "rest_day": ["sleep", "loaf", "lie", "stretch", "knead", "litter"],
}


_PET_ZONE_DEFAULTS = {
    "head": {
        "pose": [{"pose": "sit", "sec": 0.8}, {"pose": "knead", "sec": 2.0}],
        "duration": 2.8, "particles": ["heart", "music"],
        "phrase": "pet_head", "fallback_phrase": "single_click",
        "affection": 1, "cooldown_sec": 0.8, "daily_limit": 20,
    },
    "body": {
        "pose": [{"pose": "loaf", "sec": 1.1}, {"pose": "stretch", "sec": 1.7}],
        "duration": 2.8, "particles": ["heart"],
        "phrase": "pet_body", "fallback_phrase": "single_click",
        "affection": 1, "cooldown_sec": 0.8, "daily_limit": 20,
    },
    "tail": {
        "pose": [{"pose": "curious", "sec": 1.1}, {"pose": "play", "sec": 1.2}],
        "duration": 2.3, "particles": ["star"],
        "phrase": "pet_tail", "fallback_phrase": "single_click",
        "affection": 0, "cooldown_sec": 1.2, "daily_limit": 20,
    },
    "paw": {
        "pose": [{"pose": "curious", "sec": 0.9}, {"pose": "sit", "sec": 1.4}],
        "duration": 2.3, "particles": ["paw"],
        "phrase": "pet_paw", "fallback_phrase": "single_click",
        "affection": 1, "cooldown_sec": 0.8, "daily_limit": 20,
    },
}


BUILTIN_BINDINGS = {
    "pet": {
        "by_zone": copy.deepcopy(_PET_ZONE_DEFAULTS),
        "default": {
            "pose": "sit", "duration": 1.0, "particles": ["heart"],
            "phrase": "single_click", "affection": 1,
            "cooldown_sec": 0.8, "daily_limit": 20,
        },
    },
    "fast_click": {
        "pose": "lie", "duration": 7.0, "particles": ["heart"],
        "phrase": "fast_click", "affection": 0, "cooldown_sec": 3.0,
    },
    "feed": {
        "pose": [{"pose": "eat", "sec": 3.8}, {"pose": "groom", "sec": 2.2}],
        "duration": 6.0, "particles": ["fish", "heart"],
        "phrase": "feed_fish", "affection": 3, "cooldown_sec": 2.0, "daily_limit": 5,
    },
    "feed_full": {
        "pose": "sit", "duration": 2.5, "particles": [],
        "phrase": "feed_full", "affection": 0, "cooldown_sec": 2.0,
    },
    "play": {
        "pose": "play", "duration": 10.0, "particles": ["star"],
        "phrase": "play_toy", "affection": 2, "cooldown_sec": 3.0, "daily_limit": 10,
    },
    "clock_out": {
        "pose": "play", "duration": 7.0, "particles": ["confetti", "heart", "star"], "affection": 5,
    },
    "pomo_done": {
        "pose": "play", "duration": 8.0, "particles": ["confetti", "heart", "star"], "phrase": "pomo_done",
    },
    "pomo_break_done": {
        "pose": "sit", "duration": 2.0, "particles": ["star"], "phrase": "pomo_break_done",
    },
    "level_up": {
        "pose": "sit", "duration": 3.0, "particles": ["confetti", "heart", "star"], "phrase": "level_up",
    },
    "overtime_nudge": {
        "pose": "sit", "duration": 2.0, "particles": ["coffee_steam"], "phrase": "overtime_nudge",
    },
    "milestone": {
        "pose": "play", "duration": 8.0, "particles": ["heart", "star"],
        "phrase": "offwork_milestone",
    },
    "health_reminder": {
        "pose": "sit", "duration": 1.2, "particles": [], "phrase": "water_reminder",
    },
    "idle_nudge": {
        "pose": "sit", "duration": 1.2, "particles": [], "phrase": "idle_nudge",
    },
    "hungry_nudge": {
        "pose": [{"pose": "curious", "sec": 2.0}, {"pose": "sit", "sec": 1.8}],
        "duration": 3.8, "particles": ["fish"],
        "phrase": "hungry_nudge", "fallback_phrase": "idle_nudge",
        "affection": 0, "cooldown_sec": 30.0,
    },
    "sleepy_yawn": {
        "pose": [{"pose": "stretch", "sec": 2.0}, {"pose": "loaf", "sec": 2.8}, {"pose": "sleep", "sec": 4.0}],
        "duration": 8.8, "particles": ["zzz_bubble"],
        "phrase": "sleepy_yawn", "fallback_phrase": "idle_nudge",
        "affection": 0, "cooldown_sec": 60.0,
    },
    "work_soon_hype": {
        "pose": [{"pose": "curious", "sec": 1.0}, {"pose": "play", "sec": 4.5}],
        "duration": 5.5, "particles": ["star", "sparkle"],
        "phrase": "working_soon", "fallback_phrase": "offwork_milestone",
        "affection": 0, "cooldown_sec": 30.0,
    },
    "overtime_coffee": {
        "pose": [{"pose": "curious", "sec": 1.6}, {"pose": "loaf", "sec": 4.0}],
        "duration": 5.6, "particles": ["coffee_steam"],
        "phrase": "overtime_care", "fallback_phrase": "overtime_nudge",
        "affection": 0, "cooldown_sec": 60.0,
    },
    "after_meal_groom": {
        "pose": [{"pose": "groom", "sec": 2.6}, {"pose": "loaf", "sec": 3.0}],
        "duration": 5.6, "particles": ["heart"],
        "phrase": "feed_fish", "affection": 0, "cooldown_sec": 10.0,
    },
    "wake_up": {
        "pose": [{"pose": "curious", "sec": 1.2}, {"pose": "stretch", "sec": 2.2}],
        "duration": 3.4, "particles": ["star"],
        "phrase": "wake_up", "fallback_phrase": "single_click",
        "affection": 0, "cooldown_sec": 1.5,
    },
    "return_greet": {
        "pose": [{"pose": "curious", "sec": 1.0}, {"pose": "knead", "sec": 1.8}],
        "duration": 2.8, "particles": ["heart"],
        "phrase": "return_greet", "fallback_phrase": "single_click",
        "affection": 0, "cooldown_sec": 5.0,
    },
    "partner_join": {
        "pose": "sit", "duration": 1.5, "particles": ["heart"], "phrase": "partner_join",
    },
    "partner_leave": {
        "pose": "sit", "duration": 1.0, "particles": [], "phrase": "partner_leave",
    },
    "dnd_on": {
        "pose": "sleep", "duration": 2.0, "particles": ["zzz_bubble"], "phrase": "dnd_on",
    },
    "dnd_off": {
        "pose": "sit", "duration": 1.5, "particles": ["heart"], "phrase": "dnd_off",
    },
    "catnip": {
        "pose": "play", "duration": 7.0, "particles": ["confetti", "star"], "phrase": "play_toy",
    },
    "laser": {
        "pose": "play", "duration": 1.8, "particles": ["star"], "phrase": "play_toy",
    },
    "treasure": {
        "pose": [{"pose": "curious", "sec": 1.0}, {"pose": "play", "sec": 2.6}],
        "duration": 3.6, "particles": ["confetti", "heart"], "phrase": "single_click",
    },
    "quest_done": {
        "pose": "knead", "duration": 3.0, "particles": ["confetti", "star"], "phrase": "level_up",
    },
    "feather": {
        "pose": "play", "duration": 2.0, "particles": ["star"], "phrase": "play_toy",
    },
    "talent": {
        "pose": [{"pose": "curious", "sec": 0.9}, {"pose": "play", "sec": 2.8}, {"pose": "knead", "sec": 1.8}],
        "duration": 5.5, "particles": ["confetti", "star", "heart"], "phrase": "play_toy",
    },
}

BINDING_DEFAULTS = {
    "pose": "sit", "duration": 6.0, "particles": [], "phrase": None,
    "fallback_phrase": None, "affection": 0, "cooldown_sec": 0.0,
    "daily_limit": None, "priority": 50, "sound": "",
}


# ---------------------------------------------------------------------------
# Phrase engine
# ---------------------------------------------------------------------------


def _entry(text, entry_id, when=None, weight=1.0, enabled=True, tags=None):
    return {
        "text": str(text),
        "id": entry_id,
        "when": dict(when or {}),
        "weight": float(weight),
        "enabled": bool(enabled),
        "tags": list(tags or []),
    }


def _normalize_item(item, key, index):
    if isinstance(item, str):
        return _entry(item, "%s#u%02d" % (key, index))
    if not isinstance(item, dict):
        return None
    text = item.get("text")
    if not isinstance(text, str):
        return None
    return _entry(
        text,
        str(item.get("id") or ("%s#u%02d" % (key, index))),
        item.get("when") or {},
        item.get("weight", 1.0),
        item.get("enabled", True),
        item.get("tags") or [],
    )


def merge_phrase_buckets(default_buckets, phrases_data, no_repeat_window=2):
    """Merge built-in phrase lists with a phrases.json document.

    Bucket spec in phrases.json may be:
      - a list -> append to defaults
      - {"mode": "append"|"replace"|"disable", "items": [...], "exclude": [...]}
    """
    buckets = {}
    for key, items in (default_buckets or {}).items():
        entries = []
        if isinstance(items, str):
            raw_list = [items]
        elif isinstance(items, (list, tuple)):
            raw_list = list(items)
        else:
            raw_list = []
        for idx, text in enumerate(raw_list):
            if isinstance(text, str) and text:
                entries.append(_entry(text, "%s#%02d" % (key, idx + 1)))
        buckets[key] = entries

    data = phrases_data or {}
    window = data.get("no_repeat_window", no_repeat_window)
    try:
        window = max(0, min(10, int(window)))
    except (TypeError, ValueError):
        window = no_repeat_window

    for key, spec in (data.get("buckets") or {}).items():
        if isinstance(spec, str):
            mode, items, exclude = "append", [spec], []
        elif isinstance(spec, list):
            mode, items, exclude = "append", spec, []
        elif isinstance(spec, dict):
            mode = str(spec.get("mode", "append")).lower()
            raw_items = spec.get("items") or []
            items = [raw_items] if isinstance(raw_items, str) else raw_items
            exclude = spec.get("exclude") or []
        else:
            continue
        base = list(buckets.get(key, []))
        if exclude:
            excluded_texts = set(str(x) for x in exclude)
            base = [e for e in base if e["text"] not in excluded_texts and e["id"] not in excluded_texts]
        if mode == "disable":
            buckets[key] = []
            continue
        new_entries = []
        for idx, item in enumerate(items, 1):
            ent = _normalize_item(item, key, idx)
            if ent is not None:
                new_entries.append(ent)
        if mode == "replace":
            buckets[key] = new_entries
        else:
            buckets[key] = base + new_entries
    return buckets, window


class PhraseEngine:
    """Selects phrases by key with conditions, weights and full-cycle shuffle-bag."""

    def __init__(self, buckets, no_repeat_window=2):
        self.buckets = buckets or {}
        self.no_repeat_window = max(0, int(no_repeat_window or 0))
        self._history = {}
        self._cycle_seen = {}
        self._last_id = {}

    def has_key(self, key):
        return bool(self.buckets.get(key))

    def pick(self, key, ctx, fallback_keys=None, fallback_text=""):
        keys = [key]
        for fk in (fallback_keys or []):
            if fk and fk not in keys:
                keys.append(fk)
        for candidate_key in keys:
            text = self._pick_from(candidate_key, ctx)
            if text:
                return text
        return safe_format(fallback_text, ctx) if fallback_text else ""

    def _pick_from(self, key, ctx):
        entries = self.buckets.get(key) or []
        if not entries:
            return ""
        enabled = [e for e in entries if e.get("enabled", True)]
        if not enabled:
            return ""
        candidates = [e for e in enabled if self._match(e.get("when") or {}, ctx)]
        if not candidates:
            candidates = enabled
        if not candidates:
            return ""
        # Exhaustive shuffle-bag: exhaust all distinct candidates in a bucket before repeating.
        seen = self._cycle_seen.setdefault(key, set())
        unseen = [e for e in candidates if e["id"] not in seen]
        if not unseen:
            seen.clear()
            last_id = self._last_id.get(key)
            unseen = [e for e in candidates if e["id"] != last_id] if len(candidates) > 1 else list(candidates)
        pool = unseen or candidates
        total = sum(max(0.1, float(e.get("weight", 1.0))) for e in pool)
        pick = random.uniform(0.0, total)
        acc = 0.0
        chosen = pool[-1]
        for ent in pool:
            acc += max(0.1, float(ent.get("weight", 1.0)))
            if pick <= acc:
                chosen = ent
                break
        text = safe_format(chosen.get("text", ""), ctx)
        if not text:
            return ""
        seen.add(chosen["id"])
        self._last_id[key] = chosen["id"]
        if self.no_repeat_window > 0:
            hist = self._history.get(key)
            if hist is None:
                hist = deque(maxlen=self.no_repeat_window)
                self._history[key] = hist
            hist.append(chosen["id"])
        return text

    @staticmethod
    def _match(when, ctx):
        if not when:
            return True
        now = ctx.get("now") or datetime.now()
        for key, val in when.items():
            if key == "time_range":
                try:
                    if not in_time_range(now.strftime("%H:%M"), val[0], val[1]):
                        return False
                except (TypeError, IndexError, ValueError):
                    return False
            elif key == "weekday":
                if now.weekday() not in (val or []):
                    return False
            elif key == "phase":
                if ctx.get("phase") not in (val or []):
                    return False
            elif key == "min_affection":
                if int(ctx.get("affection", 0)) < int(val):
                    return False
            elif key == "max_affection":
                if int(ctx.get("affection", 0)) > int(val):
                    return False
            elif key == "min_level":
                if int(ctx.get("level_index", 0)) + 1 < int(val):
                    return False
            elif key == "max_level":
                if int(ctx.get("level_index", 0)) + 1 > int(val):
                    return False
            elif key == "pose":
                if ctx.get("pose") not in (val or []):
                    return False
            elif key == "partner":
                if bool(ctx.get("partner_enabled", False)) != bool(val):
                    return False
            elif key == "fed_count_min":
                if int(ctx.get("fed_count", ctx.get("fish_count", 0))) < int(val):
                    return False
            elif key == "fed_count_max":
                if int(ctx.get("fed_count", ctx.get("fish_count", 0))) > int(val):
                    return False
            elif key == "workday":
                if bool(ctx.get("workday", True)) != bool(val):
                    return False
            elif key == "idle_min":
                if float(ctx.get("idle_min", 0)) < float(val):
                    return False
            else:
                return False
        return True


# ---------------------------------------------------------------------------
# Pose book
# ---------------------------------------------------------------------------


def _normalize_pool(pool):
    out = []
    for item in pool or []:
        if isinstance(item, str):
            out.append({"pose": item, "weight": 1.0})
        elif isinstance(item, dict) and item.get("pose"):
            try:
                weight = max(0.1, float(item.get("weight", 1.0)))
            except (TypeError, ValueError):
                weight = 1.0
            out.append({"pose": str(item["pose"]), "weight": weight})
    return out


def merge_poses(poses_data, default_poses=None, default_bindings=None, default_pools=None):
    poses = copy.deepcopy(default_poses or BUILTIN_POSES)
    bindings = copy.deepcopy(default_bindings or BUILTIN_BINDINGS)
    pools = copy.deepcopy(default_pools or BUILTIN_IDLE_POOLS)
    switch_sec = [28.0, 48.0]
    data = poses_data or {}
    if not isinstance(data, dict):
        return poses, bindings, pools, switch_sec

    for key, override in (data.get("poses") or {}).items():
        if not isinstance(override, dict):
            continue
        base = poses.get(key) or _pose_def(key)
        poses[key] = deep_merge(base, override)

    for key, override in (data.get("bindings") or {}).items():
        if not isinstance(override, dict):
            continue
        base = bindings.get(key) or copy.deepcopy(BINDING_DEFAULTS)
        if key == "pet":
            merged = deep_merge(base, override)
            merged.setdefault("by_zone", {})
            merged.setdefault("default", copy.deepcopy(_PET_ZONE_DEFAULTS["head"]))
            bindings[key] = merged
        else:
            merged = deep_merge(base, override)
            for k, v in BINDING_DEFAULTS.items():
                merged.setdefault(k, copy.deepcopy(v))
            bindings[key] = merged

    for key, pool in (data.get("idle_pools") or {}).items():
        if isinstance(pool, list):
            pools[key] = _normalize_pool(pool)

    sw = data.get("idle_switch_sec")
    if isinstance(sw, list) and len(sw) == 2:
        try:
            lo, hi = float(sw[0]), float(sw[1])
            if 3.0 <= lo <= hi <= 600.0:
                switch_sec = [lo, hi]
        except (TypeError, ValueError):
            pass
    return poses, bindings, pools, switch_sec


class PoseBook:
    """Compiled pose definitions, action bindings and idle pools."""

    def __init__(self, poses, bindings, idle_pools, switch_sec, persona_dir=None):
        self.poses = poses
        self.bindings = bindings
        self.idle_pools = idle_pools
        self.switch_sec = switch_sec
        self.persona_dir = Path(persona_dir) if persona_dir else None

    def pose(self, key):
        if key in self.poses:
            return self.poses[key]
        return self.poses.get("sit") or _pose_def("sit")

    def has_pose(self, key):
        return key in self.poses

    def binding(self, name):
        raw = self.bindings.get(name)
        if raw is None:
            raw = {"pose": "sit", "duration": 2.0, "particles": [], "phrase": None}
        out = copy.deepcopy(raw)
        for k, v in BINDING_DEFAULTS.items():
            out.setdefault(k, copy.deepcopy(v))
        return out

    def pet_binding(self, zone):
        pet = self.binding("pet")
        by_zone = pet.get("by_zone") or {}
        if zone and zone in by_zone:
            return by_zone[zone]
        return pet.get("default") or by_zone.get("head") or self.binding("pet")

    def pool(self, context, fallback="free"):
        raw = self.idle_pools.get(context)
        if not raw:
            raw = self.idle_pools.get(fallback) or self.idle_pools.get("free") or ["sit"]
        entries = _normalize_pool(raw)
        return entries or [{"pose": "sit", "weight": 1.0}]

    def sprite_spec(self, pose_key):
        """Return ("builtin", pose_key) or ("file", absolute Path)."""
        pose = self.pose(pose_key)
        sprite = str(pose.get("sprite") or "builtin:sit")
        if sprite.startswith("builtin:"):
            return ("builtin", sprite.split(":", 1)[1] or "sit")
        path = Path(sprite)
        if not path.is_absolute() and self.persona_dir is not None:
            path = (self.persona_dir / path).resolve()
        return ("file", path)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _err(file_name, path, code, message, hint="", level="error"):
    return {
        "file": file_name, "path": path, "code": code, "level": level,
        "message": message, "hint": hint,
    }


def _check_type(value, types, file_name, path, errors):
    if not isinstance(value, types):
        errors.append(_err(file_name, path, "BAD_TYPE", "类型不正确，期望 %s" % (types,), "请检查该字段"))
        return False
    return True


def _check_range(value, lo, hi, file_name, path, errors):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not (lo <= value <= hi):
        errors.append(_err(file_name, path, "OUT_OF_RANGE", "数值需在 %s–%s 之间" % (lo, hi)))
        return False
    return True


def _check_time_pair(value, file_name, path, errors):
    if not (isinstance(value, list) and len(value) == 2):
        errors.append(_err(file_name, path, "BAD_TIME_RANGE", "需要 [HH:MM, HH:MM]"))
        return False
    try:
        parse_hhmm(value[0])
        parse_hhmm(value[1])
    except (ValueError, TypeError):
        errors.append(_err(file_name, path, "BAD_TIME", "时间格式应为 HH:MM", "示例：[\"22:00\", \"02:00\"]"))
        return False
    return True


def validate_persona(data):
    errors = []
    f = "persona.json"
    if not isinstance(data, dict):
        errors.append(_err(f, "$", "BAD_ROOT", "根节点必须是 JSON 对象"))
        return errors
    allowed = set(DEFAULT_PERSONA.keys()) | {"_note"}
    for key in data:
        if key not in allowed and not key.startswith("_"):
            errors.append(_err(f, key, "UNKNOWN_KEY", "未知字段（已忽略）", "", "warning"))
    if "schema_version" in data and data["schema_version"] != SCHEMA_VERSION:
        errors.append(_err(f, "schema_version", "BAD_VERSION", "不支持的 schema_version：%r" % (data["schema_version"],)))
    if "id" in data and (not isinstance(data["id"], str) or not ID_RE.match(data["id"])):
        errors.append(_err(f, "id", "BAD_ID", "id 只能包含字母/数字/-/_，长度 1–32"))
    for key in ("name", "user_name", "breed", "pronoun", "age", "backstory"):
        if key in data:
            if _check_type(data[key], str, f, key, errors) and display_width(data[key]) > (200 if key == "backstory" else 24):
                errors.append(_err(f, key, "TOO_LONG", "文本过长", "", "warning"))
    if "gender" in data and data["gender"] not in GENDERS:
        errors.append(_err(f, "gender", "BAD_ENUM", "gender 需为 female/male/neutral"))
    personality = data.get("personality")
    if personality is not None:
        if _check_type(personality, dict, f, "personality", errors):
            for key in ("energy", "clinginess", "foodie", "vocal", "laziness"):
                if key in personality:
                    _check_range(personality[key], 0.0, 1.0, f, "personality." + key, errors)
            if "traits" in personality and not isinstance(personality["traits"], list):
                errors.append(_err(f, "personality.traits", "BAD_TYPE", "traits 应为字符串数组"))
    voice = data.get("voice")
    if voice is not None and _check_type(voice, dict, f, "voice", errors):
        if "max_chars" in voice:
            _check_range(voice["max_chars"], 8, 40, f, "voice.max_chars", errors)
        if "emoji" in voice and not isinstance(voice["emoji"], bool):
            errors.append(_err(f, "voice.emoji", "BAD_TYPE", "emoji 应为 true/false"))
        if "particles" in voice and not isinstance(voice["particles"], list):
            errors.append(_err(f, "voice.particles", "BAD_TYPE", "particles 应为字符串数组"))
    routine = data.get("routine")
    if routine is not None and _check_type(routine, dict, f, "routine", errors):
        for key in ("sleep_hours", "active_hours"):
            if key in routine:
                _check_time_pair(routine[key], f, "routine." + key, errors)
        if "nap_chance" in routine:
            _check_range(routine["nap_chance"], 0.0, 1.0, f, "routine.nap_chance", errors)
        if "greet_on_return" in routine and not isinstance(routine["greet_on_return"], bool):
            errors.append(_err(f, "routine.greet_on_return", "BAD_TYPE", "greet_on_return 应为 true/false"))
    for key in ("likes", "dislikes"):
        if key in data and not isinstance(data[key], list):
            errors.append(_err(f, key, "BAD_TYPE", "%s 应为字符串数组" % key))
    portrait = data.get("portrait")
    if portrait is not None and _check_type(portrait, dict, f, "portrait", errors):
        if "scale" in portrait:
            _check_range(portrait["scale"], 0.5, 2.0, f, "portrait.scale", errors)
        if "anchor" in portrait and not (isinstance(portrait["anchor"], list) and len(portrait["anchor"]) == 2):
            errors.append(_err(f, "portrait.anchor", "BAD_TYPE", "anchor 应为 [x, y]"))
        palette = portrait.get("palette")
        if palette is not None:
            if _check_type(palette, dict, f, "portrait.palette", errors):
                for pk, pv in palette.items():
                    if pk not in PALETTE_KEYS:
                        errors.append(_err(f, "portrait.palette." + pk, "UNKNOWN_KEY", "未知配色键", "", "warning"))
                    elif not isinstance(pv, str) or not HEX_RE.match(pv):
                        errors.append(_err(f, "portrait.palette." + pk, "BAD_COLOR", "颜色需为 #RRGGBB"))
    partner = data.get("partner")
    if partner is not None and _check_type(partner, dict, f, "partner", errors):
        if "offset_x" in partner:
            _check_range(partner["offset_x"], 20, 120, f, "partner.offset_x", errors)
    levels = data.get("levels")
    if levels is not None:
        if not isinstance(levels, list) or (levels and len(levels) != 6):
            errors.append(_err(f, "levels", "BAD_LEVELS", "levels 需为 6 个字符串，或留空使用内置"))
    return errors


def _validate_phrase_item(item, file_name, path, errors, prompt_key):
    if isinstance(item, str):
        text = item
        when = {}
        weight = 1.0
    elif isinstance(item, dict):
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            errors.append(_err(file_name, path + ".text", "MISSING_TEXT", "语句缺少 text"))
            return
        when = item.get("when") or {}
        weight = item.get("weight", 1.0)
    else:
        errors.append(_err(file_name, path, "BAD_ITEM", "语句条目应为字符串或对象"))
        return
    if display_width(text) > 400:
        errors.append(_err(file_name, path, "TOO_LONG", "语句过长（硬上限 200 汉字）"))
    for var in re.findall(r"\{([^{}]+)\}", text):
        if not FIELD_RE.match(var):
            errors.append(_err(file_name, path, "BAD_PLACEHOLDER", "占位符格式错误：{%s}" % var))
        elif var not in PLACEHOLDERS:
            errors.append(_err(file_name, path, "UNKNOWN_PLACEHOLDER", "未知变量 {%s}" % var,
                               "可用变量：" + ", ".join(sorted(PLACEHOLDERS))))
        elif var in PROMPT_ONLY_VARS and not prompt_key:
            errors.append(_err(file_name, path, "VAR_NOT_APPLICABLE", "变量 {%s} 仅适用于卡片提示" % var, "", "warning"))
    if not isinstance(when, dict):
        errors.append(_err(file_name, path + ".when", "BAD_TYPE", "when 应为对象"))
        return
    for key, val in when.items():
        if key not in WHEN_KEYS:
            errors.append(_err(file_name, path + ".when." + key, "UNKNOWN_CONDITION", "未知条件键：%s" % key))
            continue
        if key == "time_range":
            _check_time_pair(val, file_name, path + ".when.time_range", errors)
        elif key == "weekday":
            if not isinstance(val, list) or any((not isinstance(x, int) or isinstance(x, bool) or x < 0 or x > 6) for x in val):
                errors.append(_err(file_name, path + ".when.weekday", "BAD_WEEKDAY", "weekday 需为 0–6 的整数数组"))
        elif key == "phase":
            if not isinstance(val, list) or any(x not in PHASES for x in val):
                errors.append(_err(file_name, path + ".when.phase", "BAD_PHASE", "phase 含未知阶段"))
        elif key in ("min_affection", "max_affection", "fed_count_min", "fed_count_max", "min_level", "max_level", "idle_min"):
            if not isinstance(val, int) or isinstance(val, bool) or val < 0:
                errors.append(_err(file_name, path + ".when." + key, "BAD_TYPE", "应为非负整数"))
        elif key == "partner" or key == "workday":
            if not isinstance(val, bool):
                errors.append(_err(file_name, path + ".when." + key, "BAD_TYPE", "应为 true/false"))
        elif key == "pose":
            if not isinstance(val, list) or any(not isinstance(x, str) for x in val):
                errors.append(_err(file_name, path + ".when.pose", "BAD_TYPE", "pose 应为字符串数组"))
    if not isinstance(weight, (int, float)) or isinstance(weight, bool) or not (0.1 <= weight <= 10):
        errors.append(_err(file_name, path + ".weight", "OUT_OF_RANGE", "weight 需在 0.1–10 之间"))


def validate_phrases(data, prompt_keys, max_prompt_units=36, max_bubble_units=72):
    errors = []
    f = "phrases.json"
    if not isinstance(data, dict):
        errors.append(_err(f, "$", "BAD_ROOT", "根节点必须是 JSON 对象"))
        return errors
    allowed = {"schema_version", "no_repeat_window", "buckets", "_note"}
    for key in data:
        if key not in allowed and not key.startswith("_"):
            errors.append(_err(f, key, "UNKNOWN_KEY", "未知字段（已忽略）", "", "warning"))
    if "schema_version" in data and data["schema_version"] != SCHEMA_VERSION:
        errors.append(_err(f, "schema_version", "BAD_VERSION", "不支持的 schema_version"))
    if "no_repeat_window" in data:
        _check_range(data["no_repeat_window"], 0, 10, f, "no_repeat_window", errors)
    buckets = data.get("buckets")
    if buckets is None:
        return errors
    if not isinstance(buckets, dict):
        errors.append(_err(f, "buckets", "BAD_TYPE", "buckets 应为对象"))
        return errors
    total = 0
    for key, spec in buckets.items():
        path = "buckets." + key
        if isinstance(spec, list):
            items = spec
        elif isinstance(spec, dict):
            mode = spec.get("mode", "append")
            if mode not in ("append", "replace", "disable"):
                errors.append(_err(f, path + ".mode", "BAD_ENUM", "mode 需为 append/replace/disable"))
            items = spec.get("items") or []
            if not isinstance(items, list):
                errors.append(_err(f, path + ".items", "BAD_TYPE", "items 应为数组"))
                continue
            exclude = spec.get("exclude")
            if exclude is not None and not isinstance(exclude, list):
                errors.append(_err(f, path + ".exclude", "BAD_TYPE", "exclude 应为字符串数组"))
        else:
            errors.append(_err(f, path, "BAD_TYPE", "语句桶应为数组或对象"))
            continue
        if len(items) > 200:
            errors.append(_err(f, path, "TOO_MANY", "单桶最多 200 条"))
        total += len(items)
        prompt_key = key in prompt_keys
        for idx, item in enumerate(items):
            ipath = "%s.items[%d]" % (path, idx)
            _validate_phrase_item(item, f, ipath, errors, prompt_key)
            text = item if isinstance(item, str) else (item.get("text") if isinstance(item, dict) else "")
            if isinstance(text, str):
                limit = max_prompt_units if prompt_key else max_bubble_units
                if display_width(text) > limit:
                    errors.append(_err(f, ipath, "TOO_WIDE", "显示宽度 %d 超过建议上限 %d，运行时将自动缩放/省略" % (display_width(text), limit), "", "warning"))
    if total > 5000:
        errors.append(_err(f, "buckets", "TOO_MANY", "语句总数超过 5000 条"))
    return errors


def _validate_sprite(sprite, file_name, path, persona_dir, errors):
    if not isinstance(sprite, str) or not sprite:
        errors.append(_err(file_name, path, "BAD_SPRITE", "sprite 应为 builtin:<pose> 或相对 PNG 路径"))
        return
    if sprite.startswith("builtin:"):
        if not sprite.split(":", 1)[1]:
            errors.append(_err(file_name, path, "BAD_SPRITE", "builtin 后缺少姿态名"))
        return
    p = Path(sprite)
    if p.is_absolute() or ".." in p.parts:
        errors.append(_err(file_name, path, "BAD_PATH", "图片路径不能是绝对路径或包含 .."))
        return
    if persona_dir is None:
        errors.append(_err(file_name, path, "BAD_PATH", "没有可用的自定义目录"))
        return
    target = (Path(persona_dir) / p).resolve()
    root = Path(persona_dir).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        errors.append(_err(file_name, path, "BAD_PATH", "图片路径越出人格目录"))
        return
    if not target.exists():
        errors.append(_err(file_name, path, "MISSING_SPRITE", "找不到图片：%s" % sprite, "把 PNG 放到该路径，或先用 builtin:sit 占位"))
        return
    if target.suffix.lower() != ".png":
        errors.append(_err(file_name, path, "BAD_SPRITE", "仅支持 PNG"))
        return
    try:
        size = target.stat().st_size
        if size > 512 * 1024:
            errors.append(_err(file_name, path, "SPRITE_TOO_LARGE", "图片超过 512KB", "", "warning"))
        with target.open("rb") as fh:
            head = fh.read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            errors.append(_err(file_name, path, "BAD_SPRITE", "文件不是有效 PNG"))
    except OSError:
        errors.append(_err(file_name, path, "BAD_SPRITE", "图片无法读取"))


def validate_poses(data, persona_dir=None):
    errors = []
    f = "poses.json"
    if not isinstance(data, dict):
        errors.append(_err(f, "$", "BAD_ROOT", "根节点必须是 JSON 对象"))
        return errors
    allowed = {"schema_version", "idle_pools", "idle_switch_sec", "poses", "bindings", "_note"}
    for key in data:
        if key not in allowed and not key.startswith("_"):
            errors.append(_err(f, key, "UNKNOWN_KEY", "未知字段（已忽略）", "", "warning"))
    if "schema_version" in data and data["schema_version"] != SCHEMA_VERSION:
        errors.append(_err(f, "schema_version", "BAD_VERSION", "不支持的 schema_version"))
    poses = data.get("poses") or {}
    if not isinstance(poses, dict):
        errors.append(_err(f, "poses", "BAD_TYPE", "poses 应为对象"))
        poses = {}
    for key, pose in poses.items():
        path = "poses." + key
        if not isinstance(pose, dict):
            errors.append(_err(f, path, "BAD_TYPE", "姿态定义应为对象"))
            continue
        if "sprite" in pose:
            _validate_sprite(pose["sprite"], f, path + ".sprite", persona_dir, errors)
        if "frames" in pose:
            if not isinstance(pose["frames"], list) or len(pose["frames"]) > 12:
                errors.append(_err(f, path + ".frames", "BAD_TYPE", "frames 应为最多 12 个路径的数组"))
            else:
                for idx, fr in enumerate(pose["frames"]):
                    _validate_sprite(fr, f, "%s.frames[%d]" % (path, idx), persona_dir, errors)
        if "fps" in pose:
            _check_range(pose["fps"], 0, 24, f, path + ".fps", errors)
        if "frame_durations" in pose:
            fd = pose["frame_durations"]
            if not isinstance(fd, list) or len(fd) > 12 or any(
                not isinstance(v, (int, float)) or isinstance(v, bool) or not (0.02 <= float(v) <= 10.0)
                for v in fd
            ):
                errors.append(_err(f, path + ".frame_durations", "BAD_TYPE", "frame_durations must be <=12 floats in 0.02-10.0"))
        if "scale" in pose:
            _check_range(pose["scale"], 0.5, 2.0, f, path + ".scale", errors)
        if "breath" in pose:
            if not isinstance(pose["breath"], dict):
                errors.append(_err(f, path + ".breath", "BAD_TYPE", "breath 应为对象"))
            else:
                if "amplitude" in pose["breath"]:
                    _check_range(pose["breath"]["amplitude"], 0.0, 0.05, f, path + ".breath.amplitude", errors)
                if "speed" in pose["breath"]:
                    _check_range(pose["breath"]["speed"], 0.2, 4.0, f, path + ".breath.speed", errors)
        if "particles" in pose and not isinstance(pose["particles"], dict):
            errors.append(_err(f, path + ".particles", "BAD_TYPE", "particles 应为对象"))
        zones = pose.get("hit_zones")
        if zones is not None:
            if not isinstance(zones, dict):
                errors.append(_err(f, path + ".hit_zones", "BAD_TYPE", "hit_zones 应为对象"))
            else:
                for zname, rect in zones.items():
                    if not (
                        isinstance(rect, list)
                        and len(rect) == 4
                        and all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in rect)
                        and rect[0] <= rect[2]
                        and rect[1] <= rect[3]
                    ):
                        errors.append(_err(f, path + ".hit_zones." + zname, "BAD_RECT", "命中区需为 [x1,y1,x2,y2]，取值 0–1 且 x1<=x2, y1<=y2"))
    bindings = data.get("bindings") or {}
    if not isinstance(bindings, dict):
        errors.append(_err(f, "bindings", "BAD_TYPE", "bindings 应为对象"))
        bindings = {}
    known_poses = set(BUILTIN_POSES.keys()) | set(poses.keys())
    for key, binding in bindings.items():
        path = "bindings." + key
        if not isinstance(binding, dict):
            errors.append(_err(f, path, "BAD_TYPE", "绑定应为对象"))
            continue
        targets = []
        if key == "pet":
            by_zone = binding.get("by_zone")
            if by_zone is not None and not isinstance(by_zone, dict):
                errors.append(_err(f, path + ".by_zone", "BAD_TYPE", "by_zone 应为对象"))
            elif isinstance(by_zone, dict):
                for zname, zone in by_zone.items():
                    if isinstance(zone, dict):
                        targets.append((path + ".by_zone." + zname, zone))
            if isinstance(binding.get("default"), dict):
                targets.append((path + ".default", binding["default"]))
        else:
            targets.append((path, binding))
        for tpath, target in targets:
            pose_val = target.get("pose")
            steps = []
            if isinstance(pose_val, str):
                steps = [pose_val]
            elif isinstance(pose_val, list):
                for sidx, step in enumerate(pose_val):
                    if isinstance(step, dict) and isinstance(step.get("pose"), str):
                        steps.append(step["pose"])
                        if "sec" in step:
                            _check_range(step["sec"], 0.1, 300.0, f, "%s.pose[%d].sec" % (tpath, sidx), errors)
            for pkey in steps:
                if pkey not in known_poses:
                    errors.append(_err(f, tpath + ".pose", "UNKNOWN_POSE", "引用了未定义的姿态：%s" % pkey))
            if "duration" in target:
                _check_range(target["duration"], 0.1, 120, f, tpath + ".duration", errors)
            if "affection" in target and (not isinstance(target["affection"], int) or isinstance(target["affection"], bool)):
                errors.append(_err(f, tpath + ".affection", "BAD_TYPE", "affection 应为整数"))
            if "cooldown_sec" in target:
                _check_range(target["cooldown_sec"], 0, 3600, f, tpath + ".cooldown_sec", errors)
    pools = data.get("idle_pools") or {}
    if not isinstance(pools, dict):
        errors.append(_err(f, "idle_pools", "BAD_TYPE", "idle_pools 应为对象"))
    else:
        for ctx, pool in pools.items():
            if not isinstance(pool, list):
                errors.append(_err(f, "idle_pools." + ctx, "BAD_TYPE", "待机池应为数组"))
                continue
            for idx, item in enumerate(pool):
                pkey = item if isinstance(item, str) else (item.get("pose") if isinstance(item, dict) else None)
                if pkey not in known_poses:
                    errors.append(_err(f, "idle_pools.%s[%d]" % (ctx, idx), "UNKNOWN_POSE", "待机池引用了未定义的姿态：%r" % (pkey,)))
    if "idle_switch_sec" in data:
        sw = data["idle_switch_sec"]
        if not (isinstance(sw, list) and len(sw) == 2):
            errors.append(_err(f, "idle_switch_sec", "BAD_TYPE", "应为 [最小秒, 最大秒]"))
    return errors


# ---------------------------------------------------------------------------
# Loading & runtime
# ---------------------------------------------------------------------------


def _read_json(path):
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, _err(path.name, "$", "READ_FAILED", "无法读取文件：%s" % exc)
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as exc:
        return None, _err(path.name, "$", "BAD_JSON", "JSON 语法错误：第 %d 行第 %d 列，%s" % (exc.lineno, exc.colno, exc.msg),
                           "检查逗号/引号/括号是否配对")
    except ValueError as exc:
        return None, _err(path.name, "$", "BAD_JSON", "JSON 解析失败：%s" % exc)


def _file_signature(paths):
    parts = []
    for p in paths:
        try:
            st = p.stat()
            parts.append((str(p), int(st.st_mtime), st.st_size))
        except OSError:
            parts.append((str(p), 0, 0))
    return tuple(parts)


class PersonaRuntime:
    def __init__(self, persona_id, persona, phrases, poses, persona_dir=None,
                 errors=None, warnings=None, revision=0):
        self.id = persona_id
        self.persona = persona
        self.phrases = phrases
        self.poses = poses
        self.dir = Path(persona_dir) if persona_dir else None
        self.errors = errors or []
        self.warnings = warnings or []
        self.revision = revision

    @property
    def name(self):
        return str(self.persona.get("name") or "小猫")

    @property
    def user_name(self):
        return str(self.persona.get("user_name") or "铲屎官")

    @property
    def partner_name(self):
        return str((self.persona.get("partner") or {}).get("name") or "暖橘")

    def personality(self, key, default=0.5):
        try:
            return float((self.persona.get("personality") or {}).get(key, default))
        except (TypeError, ValueError):
            return default

    def palette(self):
        p = (self.persona.get("portrait") or {}).get("palette") or {}
        return {k: v for k, v in p.items() if isinstance(v, str) and HEX_RE.match(v)}


def build_default_runtime(default_buckets, no_repeat_window=2, max_prompt_units=36, max_bubble_units=72):
    persona = copy.deepcopy(DEFAULT_PERSONA)
    buckets, window = merge_phrase_buckets(default_buckets, None, no_repeat_window)
    poses, bindings, pools, switch_sec = merge_poses(None)
    book = PoseBook(poses, bindings, pools, switch_sec, None)
    engine = PhraseEngine(buckets, window)
    return PersonaRuntime("default", persona, engine, book, None, [], [], 0)


def load_persona_runtime(base_dir, persona_id, default_buckets, prompt_keys,
                         max_prompt_units=36, max_bubble_units=72,
                         no_repeat_window=2, strict=False):
    """Load ``custom/personas/<persona_id>/`` and merge over built-ins.

    Returns a PersonaRuntime. On any error-level validation failure, falls back
    to the built-in persona while keeping the error list for the UI.
    """
    default_rt = build_default_runtime(default_buckets, no_repeat_window, max_prompt_units, max_bubble_units)
    if not persona_id or persona_id == "default":
        return default_rt
    if not isinstance(persona_id, str) or not ID_RE.match(persona_id):
        err = _err("persona.json", "$", "BAD_ID", "人格包 id 不合法：%r" % (persona_id,), "只能包含字母/数字/-/_，长度 1–32")
        return PersonaRuntime("default", default_rt.persona, default_rt.phrases, default_rt.poses,
                              None, [err], [], 0)

    base = Path(base_dir)
    pdir = base / "custom" / "personas" / persona_id
    if not pdir.is_dir():
        err = _err("persona.json", "$", "MISSING_PERSONA", "找不到人格包目录：%s" % pdir, "检查 customization.active_persona 或把人格包放到 custom/personas/ 下")
        return PersonaRuntime("default", default_rt.persona, default_rt.phrases, default_rt.poses,
                              None, [err], [], 0)

    errors = []
    warnings = []
    persona_doc, err = _read_json(pdir / "persona.json")
    if err:
        errors.append(err)
    elif persona_doc is None:
        persona_doc = {}
    else:
        errors.extend([e for e in validate_persona(persona_doc) if e["level"] == "error"])
        warnings.extend([e for e in validate_persona(persona_doc) if e["level"] != "error"])

    phrases_doc, err = _read_json(pdir / "phrases.json")
    if err:
        errors.append(err)
    elif phrases_doc is None:
        phrases_doc = {}
    else:
        errors.extend([e for e in validate_phrases(phrases_doc, prompt_keys, max_prompt_units, max_bubble_units) if e["level"] == "error"])
        warnings.extend([e for e in validate_phrases(phrases_doc, prompt_keys, max_prompt_units, max_bubble_units) if e["level"] != "error"])

    poses_doc, err = _read_json(pdir / "poses.json")
    if err:
        errors.append(err)
    elif poses_doc is None:
        poses_doc = {}
    else:
        errors.extend([e for e in validate_poses(poses_doc, pdir) if e["level"] == "error"])
        warnings.extend([e for e in validate_poses(poses_doc, pdir) if e["level"] != "error"])

    if errors or (strict and warnings):
        all_errors = errors + (warnings if strict else [])
        return PersonaRuntime("default", default_rt.persona, default_rt.phrases, default_rt.poses,
                              None, all_errors, warnings, _file_signature([pdir / "persona.json", pdir / "phrases.json", pdir / "poses.json"]))

    persona = deep_merge(DEFAULT_PERSONA, persona_doc if isinstance(persona_doc, dict) else {})
    persona["id"] = persona_id
    if persona.get("gender") == "female" and "pronoun" not in (persona_doc or {}):
        persona["pronoun"] = "她"
    elif persona.get("gender") == "male" and "pronoun" not in (persona_doc or {}):
        persona["pronoun"] = "他"
    buckets, window = merge_phrase_buckets(default_buckets, phrases_doc, no_repeat_window)
    poses, bindings, pools, switch_sec = merge_poses(poses_doc)
    book = PoseBook(poses, bindings, pools, switch_sec, pdir)
    engine = PhraseEngine(buckets, window)
    sig = _file_signature([pdir / "persona.json", pdir / "phrases.json", pdir / "poses.json"])
    return PersonaRuntime(persona_id, persona, engine, book, pdir, [], warnings, sig)


def write_last_error(base_dir, errors):
    path = Path(base_dir) / "custom" / "last_error.json"
    try:
        if not errors:
            # Healthy reload: clear the stale error file so the health check stays truthful.
            if path.exists():
                path.unlink()
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Legacy config migration
# ---------------------------------------------------------------------------


def apply_legacy_text_fixes(cfg_data, fixes):
    """Replace exact old built-in strings with new template strings in-place."""
    changed = 0
    if not fixes:
        return 0
    ui = cfg_data.get("ui_text")
    if isinstance(ui, dict):
        for key, val in list(ui.items()):
            if isinstance(val, str) and val in fixes:
                ui[key] = fixes[val]
                changed += 1
    for section in ("prompts", "interactions"):
        sec = cfg_data.get(section)
        if not isinstance(sec, dict):
            continue
        for key, val in list(sec.items()):
            if isinstance(val, str) and val in fixes:
                sec[key] = fixes[val]
                changed += 1
            elif isinstance(val, list):
                new_val = [fixes.get(v, v) if isinstance(v, str) else v for v in val]
                if new_val != val:
                    sec[key] = new_val
                    changed += 1
    return changed


def migrate_legacy_config(cfg_data, base_dir, default_prompts, default_interactions, backup_path=None):
    """One-time export of hand-edited legacy prompts/interactions into a persona.

    Returns (persona_id or None, changed_bool). Does not write config itself.
    """
    custom = cfg_data.setdefault("customization", {})
    if custom.get("migrated"):
        return None, False

    diffs = {}
    for section, defaults in (("prompts", default_prompts), ("interactions", default_interactions)):
        cur = cfg_data.get(section)
        if not isinstance(cur, dict):
            continue
        for key, default_list in (defaults or {}).items():
            cur_val = cur.get(key)
            if cur_val is None:
                continue
            if cur_val != default_list:
                diffs[key] = cur_val

    if not diffs:
        custom["migrated"] = True
        return None, True

    base = Path(base_dir)
    target_id = "my-cat"
    pdir = base / "custom" / "personas" / target_id
    if pdir.exists():
        idx = 1
        while (base / "custom" / "personas" / f"my-cat-migrated-{idx}").exists():
            idx += 1
        target_id = f"my-cat-migrated-{idx}"
        pdir = base / "custom" / "personas" / target_id
    try:
        pdir.mkdir(parents=True, exist_ok=True)
        persona_doc = {
            "_note": "由旧版 offwork_cat_config.json 自动迁移生成，可自由修改。",
            "schema_version": SCHEMA_VERSION,
            "id": target_id,
            "name": "小猫",
            "user_name": "铲屎官",
        }
        (pdir / "persona.json").write_text(json.dumps(persona_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        buckets = {}
        for key, val in diffs.items():
            if isinstance(val, list):
                clean_list = [str(s).strip() for s in val if isinstance(s, str) and s.strip()]
                if clean_list:
                    buckets[key] = {"mode": "replace", "items": clean_list}
            elif isinstance(val, str) and val.strip():
                buckets[key] = {"mode": "replace", "items": [val.strip()]}
        (pdir / "phrases.json").write_text(
            json.dumps({"schema_version": SCHEMA_VERSION, "buckets": buckets}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if backup_path and Path(backup_path).exists():
            try:
                shutil.copy2(str(backup_path), str(Path(backup_path).with_name(Path(backup_path).name + ".bak_persona")))
            except OSError:
                pass
    except OSError:
        return None, False

    custom["active_persona"] = target_id
    custom["migrated"] = True
    return target_id, True