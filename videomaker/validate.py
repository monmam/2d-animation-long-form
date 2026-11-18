"""Validate a project.json (as written by a human or by the assistant). Pure stdlib.
validate(proj, fmt) -> {"ok": bool, "errors": [...], "warnings": [...], "stats": {...}}
fmt: "short" (~2 min) | "long" (8-10 min) | None (skip length check)
"""
import re
from config import VOICES

KINDS = {"card", "scene", "insert", "map"}
BUILTIN_SETS = {"office", "sky", "flat"}
VOICE_NAMES = set(VOICES)
WPM = 150
TARGETS = {"short": (200, 380), "long": (1050, 1650)}   # words: ~1.4-2.5 min / ~7-11 min
MIN_CUSTOM_SCENE_SETS = {"short": 4, "long": 6}
VISUAL_ACTIONS = {"walk", "open", "point", "present", "inspect", "write", "hand_over", "turn", "react", "listen", "talk", "stamp"}
# Letters, digits, common punctuation incl. curly quotes and dashes. No other scripts.
OK_TEXT = re.compile(r"^[A-Za-z0-9\s.,;:!?'\"()\-‘’“”–—…$%&/+#@*=]+$")


def validate(proj, fmt=None, extra_sets=()):
    err, warn = [], []
    if not isinstance(proj, dict):
        return {"ok": False, "errors": ["project is not an object"], "warnings": [], "stats": {}}
    voices = proj.get("voices", {}) or {}
    cast = proj.get("cast", {}) or {}
    shots = proj.get("shots")
    narrator = proj.get("narrator", "narrator")
    if not isinstance(shots, list) or not shots:
        return {"ok": False, "errors": ["'shots' must be a non-empty list"], "warnings": [], "stats": {}}
    for who, v in voices.items():
        if not (isinstance(v, int) or v in VOICE_NAMES):
            err.append(f"voice '{v}' for '{who}' unknown (use {sorted(VOICE_NAMES)})")
    words = 0
    sets = BUILTIN_SETS | set(extra_sets)
    unknown_sets = set()
    custom_scene_sets = set()
    first_scene = next((i for i, sh in enumerate(shots)
                        if isinstance(sh, dict) and sh.get("kind") == "scene"), None)
    for i, sh in enumerate(shots):
        tag = f"shot {i}"
        if not isinstance(sh, dict) or sh.get("kind") not in KINDS:
            err.append(f"{tag}: kind must be 'card', 'scene', 'insert' or 'map'"); continue
        lines = sh.get("lines", [])
        if not isinstance(lines, list):
            err.append(f"{tag}: lines must be a list"); continue
        if sh["kind"] in ("scene", "insert", "map"):
            st = sh.get("set", "office")
            if st not in sets: unknown_sets.add(st)
            if sh["kind"] == "scene":
                if st not in BUILTIN_SETS: custom_scene_sets.add(st)
                if i != first_scene and not sh.get("chars"):
                    err.append(f"{tag}: narrative scene needs at least one visible character")
                action = sh.get("visual_action")
                if action is not None and action not in VISUAL_ACTIONS:
                    err.append(f"{tag}: visual_action must be one of {sorted(VISUAL_ACTIONS)}")
                actor = sh.get("action_actor")
                if actor is not None and actor not in (sh.get("chars") or []):
                    err.append(f"{tag}: action_actor must be listed in chars")
                if sh.get("chars"):
                    if action is None: err.append(f"{tag}: scene with characters needs a visual_action")
                    if actor is None: err.append(f"{tag}: scene with characters needs an action_actor")
                tod = sh.get("time_of_day")
                if tod not in ("day", "dawn", "dusk", "night"):
                    err.append(f"{tag}: time_of_day must be day, dawn, dusk or night")
                transition = sh.get("transition")
                if transition is not None and transition not in ("cut", "whip"):
                    err.append(f"{tag}: transition must be cut or whip")
            for w in sh.get("chars", []):
                if w not in cast: err.append(f"{tag}: char '{w}' not in cast")
            if not lines: warn.append(f"{tag}: scene with no lines (silent)")
        for j, ln in enumerate(lines):
            t = ln.get("text") if isinstance(ln, dict) else None
            who = ln.get("who") if isinstance(ln, dict) else None
            if not t or not who:
                err.append(f"{tag} line {j}: needs 'who' and 'text'"); continue
            if who != narrator and who not in voices and who not in VOICE_NAMES:
                err.append(f"{tag} line {j}: speaker '{who}' has no voice")
            if not OK_TEXT.match(t):
                err.append(f"{tag} line {j}: English text only (found other characters): {t[:50]!r}")
            sp = ln.get("speed", 1.0)
            if not isinstance(sp, (int, float)) or not 0.7 <= sp <= 1.3:
                err.append(f"{tag} line {j}: speed must be 0.7-1.3")
            words += len(t.split())
    for st in sorted(unknown_sets):
        err.append(f"scene set '{st}' does not exist (built-in: office, sky, flat; or approve new scene code first)")
    if fmt in MIN_CUSTOM_SCENE_SETS:
        minimum = MIN_CUSTOM_SCENE_SETS[fmt]
        if len(custom_scene_sets) < minimum:
            err.append(f"need at least {minimum} distinct custom scene backgrounds for {fmt}; found {len(custom_scene_sets)}")
    stats = {"words": words, "est_minutes": round(words / WPM, 1), "shots": len(shots),
             "custom_scene_sets": len(custom_scene_sets)}
    if fmt in TARGETS:
        lo, hi = TARGETS[fmt]
        if words < lo: err.append(f"script too short for {fmt}: {words} words (need {lo}-{hi})")
        if words > hi: err.append(f"script too long for {fmt}: {words} words (need {lo}-{hi})")
    return {"ok": not err, "errors": err, "warnings": warn, "stats": stats}
