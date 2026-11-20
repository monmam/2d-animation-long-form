#!/usr/bin/env python3
"""videomaker - turn a small JSON script into a 2D ink-style animated explainer (MP4).
Made for the "2d-animation-long-form-aivxer" skill.

Usage (run from the videomaker folder, with the venv python):
  python make.py init  myvideo            create myvideo/project.json (editable sample)
  python make.py check                    check dependencies, fonts and voice models
  python make.py tts    myvideo           voice every line (Kokoro) -> myvideo/audio/*.wav
  python make.py stills myvideo           PNG contact sheet of the busiest frames (look before rendering!)
  python make.py pilot  myvideo           render the opening 20 seconds for style review
  python make.py render myvideo           render all shots in parallel -> myvideo/shots/*.mp4 + video.mp4
  python make.py audio  myvideo           mix voice + music, loudnorm -14 LUFS, mux -> myvideo/final.mp4
  python make.py all    myvideo           tts + render + audio

If voice models are missing, `tts` falls back to silence timed by word count, so you can still preview.
"""
import sys, os, json, math, subprocess, shutil, re
from multiprocessing import Pool
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from config import W, H, FPS, SR, KOKORO, FFMPEG, speaker_id, render_workers, say  # noqa: E402

GAP, LEAD, TAIL, CARD_SILENT = 0.26, 0.30, 0.45, 1.5

SAMPLE = {
    "title": "My First Story",
    "narrator": "narrator",
    "voices": {"narrator": "narrator", "boss": "george", "clerk": "puck"},
    "cast": {
        "boss": {"look": "LUSTIG", "x": 1000, "face": -0.5},
        "clerk": {"look": "BUYER", "x": 560, "face": 0.5},
    },
    "shots": [
        {"kind": "scene", "set": "sky", "tag": "Paris, 1925", "push": 0.07,
         "lines": [{"who": "narrator", "text": "Paris. Nineteen twenty-five."},
                   {"who": "narrator", "text": "A man in a very good suit is selling the Eiffel Tower."}]},
        {"kind": "scene", "set": "office", "chars": ["clerk", "boss"], "tag": "The Hotel",
         "lines": [{"who": "clerk", "text": "How much?"},
                   {"who": "boss", "text": "For you, monsieur? A bargain."}]},
        {"kind": "card", "lines": [{"who": "narrator", "text": "There is just one problem."}]},
        {"kind": "scene", "set": "office", "chars": ["boss"], "stamp": "SOLD",
         "lines": [{"who": "narrator", "text": "It was never his to sell."}]},
    ],
}


# ------------------------------------------------------------------ project / timeline
def pdir(name): return os.path.abspath(name)


def output_size(proj):
    return (1080, 1920) if proj.get("aspect") == "portrait" else (W, H)


def reusable_shot(path, dimensions):
    if not os.path.exists(path):
        return False
    try:
        with open(path + ".size.json", encoding="utf-8") as metadata:
            return json.load(metadata) == list(dimensions)
    except FileNotFoundError:
        return dimensions == (W, H)  # legacy renders were landscape
    except (OSError, ValueError):
        return False


def load(name):
    with open(os.path.join(pdir(name), "project.json"), encoding="utf-8") as f:
        proj = json.load(f)
    fill_flat(name, proj)
    annotate(name, proj)
    return proj


def fill_flat(name, proj):
    """A scene shot on the empty 'flat' set (just words on blank navy) borrows the nearest real location of the story."""
    try: mine = [k for k in custom_scenes(name)]
    except Exception: mine = []
    if not mine: return
    sh = proj["shots"]
    real = lambda x: x.get("kind") != "card" and x.get("set") in mine
    for i, x in enumerate(sh):
        if x.get("kind") == "card" or x.get("set", "office") != "flat": continue
        prev = next((sh[j]["set"] for j in range(i - 1, -1, -1) if real(sh[j])), None)
        nxt = next((sh[j]["set"] for j in range(i + 1, len(sh)) if real(sh[j])), None)
        if prev or nxt: x["set"] = prev or nxt


def lines_of(proj):
    out = []
    for si, sh in enumerate(proj["shots"]):
        for li, ln in enumerate(sh.get("lines", [])):
            out.append((f"s{si:02d}_{li}", ln))
    return out


def est_dur(text): return max(0.8, len(text.split()) / 2.6)


def durations(name, proj):
    p = os.path.join(pdir(name), "audio", "lines.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def timeline(name, proj):
    """-> list of shot dicts with absolute s0,s1 and cues [(key, who, text, t0, t1)]"""
    D = durations(name, proj); t = 0.0; out = []
    for si, sh in enumerate(proj["shots"]):
        s0 = t; cues = []; cur = s0 + LEAD
        for li, ln in enumerate(sh.get("lines", [])):
            key = f"s{si:02d}_{li}"; d = D.get(key, {}).get("dur") or est_dur(ln["text"])
            cues.append((key, ln["who"], ln["text"], cur, cur + d)); cur += d + GAP
        end = (cur + TAIL - GAP) if cues else s0 + sh.get("secs", CARD_SILENT)
        end = max(end, s0 + sh.get("min", 1.5)); out.append(dict(i=si, spec=sh, s0=s0, s1=end, cues=cues)); t = end
    return out


# ------------------------------------------------------------------ TTS
def cmd_tts(name):
    proj = load(name); A = os.path.join(pdir(name), "audio"); os.makedirs(A, exist_ok=True)
    out = {}
    tts = None
    try:
        import sherpa_onnx, soundfile as sf
        M = KOKORO
        lex = os.path.join(pdir(name), "lexicon.txt")
        if not os.path.exists(lex): open(lex, "w").write("")
        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(model=f"{M}/model.onnx", voices=f"{M}/voices.bin", tokens=f"{M}/tokens.txt",
                data_dir=f"{M}/espeak-ng-data", dict_dir=f"{M}/dict", lexicon=f"{lex},{M}/lexicon-us-en.txt,{M}/lexicon-gb-en.txt", lang="en-us"), num_threads=4))
        tts = sherpa_onnx.OfflineTts(cfg)
    except Exception as e:
        say("!! voice model unavailable (%s). Falling back to SILENT timing. Run `python make.py check`." % str(e)[:80])
    import soundfile as sf
    for key, ln in lines_of(proj):
        who = ln["who"]
        sid = speaker_id(proj, who)
        speed = ln.get("speed", 1.0)
        if tts:
            a = tts.generate(ln["text"], sid=sid, speed=speed); s = np.array(a.samples, dtype=np.float32); sr = a.sample_rate
            idx = np.where(np.abs(s) > 0.012 * np.abs(s).max())[0]; s = s[max(idx[0] - 300, 0): idx[-1] + 1500]
        else:
            sr = 24000; s = np.zeros(int(est_dur(ln["text"]) * sr), dtype=np.float32)
        sf.write(os.path.join(A, key + ".wav"), s, sr)
        out[key] = {"who": who, "text": ln["text"], "dur": round(len(s) / sr, 3), "sr": sr}
        say(key, out[key]["dur"], ln["text"])
    json.dump(out, open(os.path.join(A, "lines.json"), "w"), indent=1, ensure_ascii=False)
    say("total voice seconds:", round(sum(v["dur"] for v in out.values()), 1))


# ------------------------------------------------------------------ drawing
def _imports():
    global skia, kit, sc
    import skia  # noqa
    import kit  # noqa
    import shots.scenery as sc  # noqa


def look_of(proj, who):
    c = proj.get("cast", {}).get(who, {})
    look = c.get("look", "POPPY")
    base = dict(getattr(kit, look)) if isinstance(look, str) else dict(look)
    base.update(c.get("override", {})); return base


_mouth_cache = {}


def mouth_at(name, key, t_rel):
    if key not in _mouth_cache:
        p = os.path.join(pdir(name), "audio", key + ".wav")
        try: _mouth_cache[key] = kit.mouth_track(p) if os.path.exists(p) else None
        except Exception: _mouth_cache[key] = None
    tr = _mouth_cache[key]
    if tr is None:
        return "open" if int(t_rel * 7) % 2 == 0 else "mid"
    return tr[min(int(t_rel * FPS), len(tr) - 1)]


_custom = {}
_aware = set()


def custom_scenes(name):
    """Scenes live one per file in <project>/scenes/*.py, each defining SCENES = {"set_name": fn(c, t, gt, sc, kit, skia, spec)}.
    A broken file is reported and skipped; the others still load."""
    if name not in _custom:
        d = {}; sd = os.path.join(pdir(name), "scenes")
        files = [(f, os.path.join(sd, f)) for f in (sorted(os.listdir(sd)) if os.path.isdir(sd) else []) if f.endswith(".py")]
        old = os.path.join(pdir(name), "scenes.py")        # legacy merged file from older versions
        if os.path.exists(old): files.insert(0, ("scenes.py", old))
        for f, path in files:
            g = {}
            try:
                txt = open(path, encoding="utf-8").read()
                exec(compile(txt, f, "exec"), g)
                d.update(g.get("SCENES", {}))
                if re.search(r"\bpal\b", txt): _aware.update((name, k) for k in g.get("SCENES", {}))
            except Exception as e: say("!! scene file", f, "failed:", e)
        _custom[name] = d
    return _custom[name]


def preflight(name, proj):
    """Stop early (and loudly) if a shot names a background that cannot be drawn."""
    have = set(custom_scenes(name)) | {"office", "sky", "flat"}
    bad = sorted({s["set"] for s in proj["shots"] if s.get("kind") != "card" and s.get("set", "office") not in have})
    if bad:
        say("!! missing/broken scene code for:", ", ".join(bad)); sys.exit(2)


PALS = {
    "sunrise": dict(sky=(255, 214, 170), wall=(255, 236, 200), ground=(226, 150, 110), accent=(240, 96, 84), dark=(92, 52, 70), light=(255, 252, 238), ink=(92, 52, 70), mood="day"),
    "lagoon": dict(sky=(150, 206, 240), wall=(214, 236, 250), ground=(70, 130, 190), accent=(255, 120, 100), dark=(30, 56, 110), light=(250, 254, 255), ink=(30, 56, 110), mood="day"),
    "mint": dict(sky=(190, 236, 222), wall=(226, 248, 238), ground=(110, 176, 150), accent=(250, 170, 60), dark=(40, 86, 84), light=(250, 255, 250), ink=(40, 86, 84), mood="day"),
    "lemon": dict(sky=(255, 236, 140), wall=(255, 248, 206), ground=(214, 170, 70), accent=(70, 120, 220), dark=(96, 70, 30), light=(255, 253, 232), ink=(96, 70, 30), mood="day"),
    "orchid": dict(sky=(222, 190, 240), wall=(244, 226, 250), ground=(150, 106, 190), accent=(255, 196, 70), dark=(66, 40, 100), light=(255, 248, 255), ink=(66, 40, 100), mood="day"),
    "dusk": dict(sky=(35, 49, 78), wall=(72, 82, 102), ground=(50, 58, 76), accent=(246, 158, 78), dark=(21, 28, 46), light=(255, 220, 160), ink=(255, 244, 220), mood="night"),
}
PAL_ORDER = ["sunrise", "lagoon", "mint", "lemon", "orchid", "dusk"]
# camera set-ups: base zoom, focal x, focal y (fractions), pan across the shot, zoom change during the shot
CAMS = [(1.00, .5, .5, 0, .07), (1.30, .30, .55, .16, 0), (1.18, .70, .52, -.16, .04), (1.42, .5, .6, 0, -.05),
        (1.12, .5, .5, .06, .12), (1.26, .64, .55, -.12, 0)]
GESTS = [("gesture", "down"), ("present", "hip"), ("chin", "down"), ("push", "hold"), ("hip", "gesture"), ("down", "present")]


def whip_transition(TL, i):
    """Use a whip on selected story transitions, not on every edit."""
    if i <= 0 or i >= len(TL): return False
    spec = TL[i]["spec"]
    choice = str(spec.get("transition", "")).lower()
    if choice: return choice == "whip"
    if spec.get("kind") in ("insert", "map"): return True
    prev = TL[i - 1]["spec"]
    return spec.get("kind") == "scene" and spec.get("set") != prev.get("set")


def annotate(name, proj):
    """Keep staging stable within a location and vary the camera by shot."""
    order, k, visits = [], 0, {}
    active_set, active_variant = None, 0
    cast = proj.get("cast") or {}
    scene_descriptions = {str(s.get("name", "")): str(s.get("description", ""))
                          for s in proj.get("needs_scenes", []) if isinstance(s, dict)}
    scene_seen = False
    for i, x in enumerate(proj["shots"]):
        x["_portrait"] = proj.get("aspect") == "portrait"
        if x.get("kind") == "scene":
            chars = x.get("chars")
            if chars:
                scene_seen = True
            elif scene_seen and cast:
                # The storyboard model sometimes forgets `chars`; render a
                # relevant cast member instead of several empty talking scenes.
                context = " ".join([str(x.get("set", "")), str(x.get("tag", ""))]
                                   + [str(line.get("text", "")) for line in x.get("lines", [])]).lower()
                keys = list(cast)
                if any(term in context for term in ("washington", "policy", "license", "official", "security")):
                    preferred = [key for key in keys if any(term in key.lower() for term in ("official", "regulator", "government"))]
                else:
                    preferred = [key for key in keys if any(term in key.lower() for term in ("buyer", "customer", "trader", "merchant"))]
                x["chars"] = [preferred[0] if preferred else keys[0]]
                scene_seen = True
            else:
                # Allow one opening establishing frame with no character.
                scene_seen = True
        if x.get("kind") == "card":
            pn = PAL_ORDER[(k * 2) % 5]; k += 1; x["variant"] = 0; active_set = None
        else:
            st = x.get("set", "office")
            if st not in order: order.append(st)
            # Keep a consistent low-key ink palette across story locations.
            # The built-in Paris sets retain their established treatment.
            if x.get("kind") in ("insert", "map"):
                pn = "dusk"
            elif st not in ("office", "sky", "flat"):
                # New storyboards should state time_of_day explicitly. Older
                # approved scene art was composed for the dusk palette, so keep
                # that fallback until the artwork has been regenerated; applying
                # a bright daylight palette to its night-lighting branch creates
                # oversized, flat light blobs.
                tod = str(x.get("time_of_day", "")).lower()
                context = " ".join([st, str(x.get("tag", "")), scene_descriptions.get(st, "")]
                                   + [str(line.get("text", "")) for line in x.get("lines", [])]).lower()
                if tod in ("day", "dawn", "dusk", "night"):
                    is_night = tod in ("dusk", "night")
                    is_dawn = tod == "dawn"
                else:
                    is_night = any(cue in context for cue in (
                        "at night", "nighttime", "after dark", "midnight", "late-night", "late night", "at dusk", "sunset"))
                    is_dawn = any(cue in context for cue in ("at dawn", "sunrise", "morning"))
                    if not is_night and not is_dawn:
                        is_night = True
                if is_night:
                    pn = "dusk"
                elif is_dawn:
                    pn = "sunrise"
                elif any(cue in st for cue in ("office", "room", "lab", "boardroom")):
                    pn = "mint"
                else:
                    pn = "lagoon"
            else:
                pn = PAL_ORDER[(order.index(st) * 5 + 1) % len(PAL_ORDER)]
            if x.get("kind") == "scene":
                if st != active_set:
                    active_variant = visits.get(st, 0)
                    visits[st] = active_variant + 1
                x["variant"] = active_variant
                active_set = st
            else:
                x["variant"] = 0; active_set = None
        x["palname"] = pn; x["pal"] = dict(PALS[pn])
        x["_cam"] = CAMS[(i * 5 + x["variant"] * 2) % len(CAMS)]
    n = 0; first = True; prev_card = False
    for i, x in enumerate(proj["shots"]):
        card = x.get("kind") == "card"
        x["_after_card"] = prev_card and not card; prev_card = card
        if card: continue
        x["_xs"] = char_xs(x, x["variant"]); nc = len(x.get("chars", []))
        if first: x["_mode"] = "establish"; first = False
        elif x.get("stamp"): x["_mode"] = "stamp"
        elif nc == 1: x["_mode"] = ["portrait", "dolly", "snap", "dolly"][n % 4]
        elif nc >= 2: x["_mode"] = ["follow", "follow", "snap"][n % 3]
        else: x["_mode"] = ["dolly", "snap", "dolly"][n % 3]
        if x.get("cam") in CAM_MODES: x["_mode"] = x["cam"]
        if x.get("kind") in ("insert", "map"): x["_mode"] = "insert"  # the storyteller (Claude) chose this shot's camera
        n += 1


def char_xs(spec, v):
    """Standing x of each character in a shot (shared by the layout and the camera)."""
    chars = spec.get("chars", []); xs = {}
    if spec.get("_portrait"):
        names = sorted(chars)
        return {who: 960 if len(names) == 1 else 800 + 320 * i / (len(names) - 1)
                for i, who in enumerate(names)}
    if len(chars) == 1: xs[chars[0]] = [960, 640, 1280, 800, 1130][v % 5]
    elif len(chars) > 1:
        names = sorted(chars)
        for k, w_ in enumerate(names): xs[w_] = int(560 + k * (800 / (len(names) - 1)))
    return xs


CAM_MODES = ("establish", "portrait", "follow", "snap", "dolly", "stamp", "reveal", "tension", "closeup")
FX_MODES = ("flash", "shake")


def cam_state(sh, gt, e):
    """Per-frame camera: (zoom, focus x, focus y) in pixels, plus shake offset and a white-flash amount."""
    spec = sh["spec"]; mode = spec.get("_mode", "dolly"); xs = spec.get("_xs", {})
    zb, fx, fy, pan, dz = spec.get("_cam", (1, .5, .5, 0, .06))
    z = zb + dz * e; cx = (fx + pan * (e - .5)) * W; cy = fy * H
    sx = sy = 0.0; flash = 0.0; ob = kit.ease_out
    if mode == "establish":
        k = ob(min(gt / 3.2, 1)); z = 1.75 - .75 * k; cx = W / 2; cy = H * (.62 - .12 * k)
    elif mode == "portrait" and xs:
        x0 = list(xs.values())[0]; z = 1.55 + .5 * ob(min(gt / 2.5, 1)); cx = x0; cy = 540
    elif mode == "follow" and xs:
        spk = None
        for cu in sh["cues"]:
            if cu[3] <= sh["s0"] + gt: spk = cu[1]
        if spk is None and sh["cues"]: spk = sh["cues"][0][1]
        tx = xs.get(spk, W / 2); prev = getattr(cam_state, "_p", {}).get(sh["i"], tx)
        cx = tx; z = 1.3 + .12 * e; cy = 560
        for cu in sh["cues"]:  # glide between speakers over 0.4 s
            if cu[1] in xs and sh["s0"] + gt >= cu[3]:
                k = min((sh["s0"] + gt - cu[3]) / .4, 1); k = k * k * (3 - 2 * k)
                pw = [q for q in sh["cues"] if q[4] <= cu[3] and q[1] in xs]
                px = xs[pw[-1][1]] if pw else xs[cu[1]]; cx = px + (xs[cu[1]] - px) * k
    elif mode == "closeup":  # big face over a soft set: slow push, tiny drift
        z = 1.0 + .08 * e; cx = W / 2; cy = H / 2
    elif mode == "insert":
        z = 1.0 + .07 * e; cx = W / 2; cy = H / 2
    elif mode == "reveal":  # start tight on a detail, pull back slowly to show the whole scene
        z = 1.7 - .7 * ob(min(gt / 3.0, 1)); cx = fx * W; cy = fy * H
    elif mode == "tension":  # slow push toward the middle of the action
        z = 1.0 + .45 * e; cx = (.5 + (fx - .5) * .4) * W; cy = 540
    elif mode == "snap":
        z = 1.1 + .06 * e + .34 * (1 - ob(min(gt / .45, 1))); cx = fx * W; cy = fy * H
    elif mode == "stamp":
        z = 1.0 + .1 * e + (.18 * (1 - ob(min((gt - .6) / .3, 1))) if gt > .6 else 0)
        if .6 < gt < 1.2:
            a = (1.2 - gt) / .6; sx = 14 * a * math.sin(gt * 70); sy = 11 * a * math.cos(gt * 83)
            flash = max(0, .55 * (1 - (gt - .6) / .18)) if gt < .78 else 0
    fx_ = spec.get("fx") or []
    if isinstance(fx_, str): fx_ = [fx_]
    if "flash" in fx_ and gt < .25: flash = max(flash, .8 * (1 - gt / .25))
    if "shake" in fx_ and gt < .6:
        a = (.6 - gt) / .6; sx += 14 * a * math.sin(gt * 70); sy += 11 * a * math.cos(gt * 83)
    if spec.get("visual_action") == "stamp" and .28 < gt < .62:
        a = (.62 - gt) / .34; sx += 10 * a * math.sin(gt * 82); sy += 8 * a * math.cos(gt * 71)
    if spec.get("_after_card") and gt < .25: flash = max(flash, .95 * (1 - gt / .25))
    camera = spec.get("camera_path")
    if camera:
        progress = max(0.0, min(1.0, (gt - camera.get("start", 0)) / camera["duration"]))
        progress = progress * progress * (3 - 2 * progress)
        cx, cy, z = [a + (b - a) * progress for a, b in zip(camera["from"], camera["to"])]
    if spec.get("kind") != "card" and not camera:  # gentle hand-held drift
        t = sh["s0"] + gt; sx += 7 * math.sin(t * .9) + 3 * math.sin(t * 2.3); sy += 5 * math.sin(t * 1.1 + 1)
    return z, cx, cy, sx, sy, flash


def grade_cf(pal, strength=.85):
    """Gradient-map (dark -> ground -> wall -> light) so older navy scenes take on the shot's palette."""
    stops = [(0, pal["dark"]), (.42, pal["ground"]), (.72, pal["wall"]), (1, pal["light"])]
    def tab(ch):
        out = [0] * 256
        for v in range(256):
            u = v / 255; k = 0
            while k < len(stops) - 2 and u > stops[k + 1][0]: k += 1
            (u0, c0), (u1, c1) = stops[k], stops[k + 1]; f = min(max((u - u0) / (u1 - u0), 0), 1)
            out[v] = int(c0[ch] + (c1[ch] - c0[ch]) * f)
        return out
    lum = skia.ColorFilters.Matrix([1.1, 2.0, .4, 0, .04, 1.1, 2.0, .4, 0, .04, 1.1, 2.0, .4, 0, .04, 0, 0, 0, 1, 0])
    tri = skia.ColorFilters.Compose(skia.TableColorFilter.MakeARGB(None, tab(0), tab(1), tab(2)), lum)
    ident = skia.ColorFilters.Matrix([1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0])
    return skia.ColorFilters.Lerp(strength, ident, tri)


def paper(c, pal):
    """Plain wall and floor for the legacy flat set."""
    c.drawRect(skia.Rect(-900, -900, W + 900, H + 900), kit.fp(pal["wall"]))
    c.drawRect(skia.Rect(-900, 760, W + 900, H + 900), kit.fp(pal["ground"]))
    c.drawLine(-900, 760, W + 900, 760, kit.ink(6, pal["dark"]))


def _wrap(text, size, maxw, font):
    rows, row = [], ""
    for w_ in text.split():
        if row and kit.text_w(row + " " + w_, size, font) > maxw: rows.append(row); row = w_
        else: row = (row + " " + w_).strip()
    if row: rows.append(row)
    return rows[:3]


RED = (214, 40, 40)


def draw_prop(c, spec, gt, pal, variation=0):
    """Close-up insert: a prop (newspaper, document, cash, price tag) filling the frame, with a headline and a marker circle that draws itself."""
    prop = spec.get("prop", "newspaper"); head = spec.get("headline", ""); dk = pal["dark"]
    K_ = kit.K if hasattr(kit, 'K') else sc.K; pin = kit.back(K_(gt, 0, .45)); c.save(); c.translate(960, 600 + (1 - pin) * 500); c.rotate(math.radians(-3 + 2 * (1 - pin))); c.scale(.6 + .4 * pin, .6 + .4 * pin)
    c.drawRect(skia.Rect(-560, -330, 580, 360), kit.fp((0, 0, 0), 90, blur=26))  # drop shadow
    ring = None  # (cx, cy, rx, ry) of the text the marker circles
    if prop == "newspaper":
        kit.rect(c, -540, -350, 540, 350, (244, 236, 214), 7, 6, dk)
        kit.label(c, "THE DAILY NEWS", 0, -265, 86, (40, 36, 40), kit.FONT_HAND, align="center", skew=0)
        c.drawLine(-500, -230, 500, -230, kit.ink(5, dk)); c.drawLine(-500, -218, 500, -218, kit.ink(2, dk))
        rows = _wrap(head, 112, 1000, kit.FONT_LABEL) or [""]
        for k, r in enumerate(rows): kit.label(c, r, 0, -120 + k * 118, 112, (30, 28, 32), kit.FONT_LABEL, align="center", skew=0)
        ring = (0, -120 + (len(rows) - 1) * 59 - 38 + 14, max(kit.text_w(r, 112, kit.FONT_LABEL) for r in rows) / 2 + 40, 59 * len(rows) + 28)
        yb = -120 + len(rows) * 118 - 40
        kit.rect(c, -500, yb, -170, 300, (200, 190, 168), 5, 4, dk)  # photo box with a little sun
        c.drawCircle(-420, yb + 70, 36, kit.fp((236, 196, 60))); c.drawRect(skia.Rect(-495, 240, -175, 295), kit.fp((120, 140, 110)))
        for k in range(7): c.drawLine(-130, yb + 14 + k * 38, 500, yb + 14 + k * 38, kit.ink(9, (150, 142, 128)))
    elif prop == "document":
        # Hands holding the insert echo the reference's tactile paper cutaways.
        sleeve = (42, 58, 96) if variation % 2 == 0 else (54, 74, 86)
        skin = (190, 128, 92)
        kit.poly(c, [(-590, 390), (-545, 225), (-430, 215), (-390, 430)], sleeve, 7, dk)
        kit.poly(c, [(590, 390), (545, 225), (430, 215), (390, 430)], sleeve, 7, dk)
        kit.circ(c, -420, 205, 44, skin, 6, dk); kit.circ(c, 420, 205, 44, skin, 6, dk)
        headline = head.lower()
        tech = any(k in headline for k in ("chip", "ai", "gpu")) and variation % 2 == 0
        page = (225, 238, 238) if tech else (244, 238, 220)
        kit.rect(c, -430, -350, 430, 350, page, 7, 6, dk)
        if tech:
            for gx in range(-360, 361, 48): c.drawLine(gx, -300, gx, 290, kit.ink(2, (150, 176, 178)))
            for gy in range(-300, 291, 48): c.drawLine(-360, gy, 360, gy, kit.ink(2, (150, 176, 178)))
            kit.rect(c, -105, 28, 105, 238, (72, 105, 118), 6, 5, dk)
            for pin in range(-80, 81, 40):
                kit.line(c, pin, 0, pin, -26, 4, dk); kit.line(c, pin, 238, pin, 265, 4, dk)
                kit.line(c, -132, pin + 133, -105, pin + 133, 4, dk); kit.line(c, 105, pin + 133, 132, pin + 133, 4, dk)
        else:
            # A letterhead and sparse ruled fields, rather than a repeated blank sheet.
            c.drawLine(-355, -180, 355, -180, kit.ink(5, dk))
            for k in range(5):
                y = -70 + k * 53
                c.drawLine(-345, y, 345 - (k % 2) * 92, y, kit.ink(7, (154, 157, 158)))
            c.drawLine(-70, 225, 350, 225, kit.ink(5, (154, 157, 158)))
        rows = _wrap(head, 100, 760, kit.FONT_LABEL) or [""]
        for k, r in enumerate(rows): kit.label(c, r, 0, -230 + k * 108, 100, (40, 44, 80), kit.FONT_LABEL, align="center", skew=0)
        ring = (0, -230 + (len(rows) - 1) * 54 - 34, max(kit.text_w(r, 100, kit.FONT_LABEL) for r in rows) / 2 + 40, 54 * len(rows) + 46)
        c.drawCircle(280, 270, 62, kit.fp(pal["accent"])); c.drawCircle(280, 270, 62, kit.ink(6, dk)); c.drawCircle(280, 270, 40, kit.ink(4, dk))
    elif prop == "cash":
        for k, (dx, dy, rot) in enumerate(((-120, 40, -9), (80, 10, 4), (0, -50, -1))):
            c.save(); c.translate(dx, dy); c.rotate(math.radians(rot))
            kit.rect(c, -330, -170, 330, 170, (150, 200, 150), 7, 10, dk)
            kit.rect(c, -290, -130, 290, 130, (186, 224, 180), 4, 6, dk); c.drawCircle(0, 0, 80, kit.fp((150, 200, 150))); c.drawCircle(0, 0, 80, kit.ink(5, dk))
            kit.label(c, "$", 0, 40, 120, dk, kit.FONT_LABEL, align="center", skew=0); c.restore()
        ring = (0, -40, 380, 240)
        if head: kit.label(c, head, 0, 310, 120, (255, 255, 255), kit.FONT_LABEL, align="center", skew=0, stroke=14, stroke_col=dk)
    else:  # price tag
        poly = [(-300, -200), (300, -200), (460, 0), (300, 200), (-300, 200)]
        kit.poly(c, poly, (246, 226, 150), 8, dk); c.drawCircle(-320, 0, 34, kit.fp(pal["wall"])); c.drawCircle(-320, 0, 34, kit.ink(6, dk))
        kit.label(c, head or "SALE", 30, 40, 140, (40, 30, 30), kit.FONT_LABEL, align="center", skew=0)
        ring = (30, -10, kit.text_w(head or "SALE", 140, kit.FONT_LABEL) / 2 + 50, 150)
    if ring and spec.get("mark", True):  # red marker circle draws itself
        k = K_(gt, 1.0, .55)
        if k > 0:
            cx, cy, rx, ry = ring; pth = skia.Path(); pth.addArc(skia.Rect(cx - rx, cy - ry, cx + rx, cy + ry), -100, 352.0 * kit.ease(k))
            c.drawPath(pth, kit.ink(16, RED))
    c.restore()


def draw_map(c, spec, gt, pal):
    """Map shot: navy grid, landmasses, glowing city dots and a dotted route that draws itself with a marker riding it."""
    K_ = sc.K; names = [str(n)[:18] for n in (spec.get("route") or ["Start", "End"])][:4]
    if len(names) < 2: names = names + ["End"]
    c.drawRect(skia.Rect(-900, -900, W + 900, H + 900), kit.fp((22, 34, 62)))
    for gx in range(-80, W + 160, 120): c.drawLine(gx, -100, gx, H + 100, kit.ink(2, (46, 66, 108)))
    for gy in range(-80, H + 160, 120): c.drawLine(-100, gy, W + 100, gy, kit.ink(2, (46, 66, 108)))
    seed = sum(map(ord, "".join(names))) % 7
    for k in range(5):  # landmasses
        cx = 260 + k * 380 + ((seed * 53 + k * 91) % 120) - 60; cy = 300 + ((k * 211 + seed * 37) % 480)
        p = skia.Path()
        for a in range(0, 360, 30):
            r = 150 + ((a * 7 + k * 31 + seed * 17) % 90); x = cx + r * 1.35 * math.cos(math.radians(a)); y = cy + r * .8 * math.sin(math.radians(a))
            (p.moveTo if a == 0 else p.lineTo)(x, y)
        p.close(); c.drawPath(p, kit.fp((58, 92, 92))); c.drawPath(p, kit.ink(6, (14, 20, 36)))
    n = len(names); pts = [(300 + i * (1320 / (n - 1)), 640 + (-1) ** i * (130 + 40 * ((seed + i) % 3))) for i in range(n)]
    if spec.get("_portrait"):
        pts = [(960, 220 + i * 600 / (n - 1)) for i in range(n)]
    total = K_(gt, .5, 2.6); seg = total * (n - 1); riding = pts[0]
    for i in range(n - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]; f = min(max(seg - i, 0), 1)
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / 34))
        for d in range(steps + 1):
            u = d / steps
            if u > f: break
            bx = x0 + (x1 - x0) * u; by = y0 + (y1 - y0) * u - 120 * math.sin(math.pi * u)
            c.drawCircle(bx, by, 8, kit.fp((255, 244, 214))); riding = (bx, by)
    for i, (x, y) in enumerate(pts):
        on = K_(gt, .2, .3) if i == 0 else (1 if seg >= i - .02 else 0)
        pu = kit.pop(on) if on else 0
        if pu <= 0: continue
        c.drawCircle(x, y, 46 * pu, kit.fp((255, 196, 80), 90, blur=14)); c.drawCircle(x, y, 22 * pu, kit.fp((255, 196, 80))); c.drawCircle(x, y, 22 * pu, kit.ink(5, (14, 20, 36)))
        size = min(60, 60 * 480 / max(1, kit.text_w(names[i].upper(), 60, kit.FONT_LABEL))) if spec.get("_portrait") else 60
        kit.label(c, names[i].upper(), x, y + 88, size, (255, 244, 214), kit.FONT_LABEL, align="center", stroke=10, skew=0)
    if seg < n - 1:
        c.drawCircle(riding[0], riding[1], 17, kit.fp((236, 70, 60))); c.drawCircle(riding[0], riding[1], 17, kit.ink(5, (14, 20, 36)))


def draw_shot(name, proj, sh, c, t):
    K, ease, pop, back = kit.K if hasattr(kit, "K") else sc.K, kit.ease, kit.pop, kit.back
    spec = sh["spec"]; kind = spec["kind"]; gt = t - sh["s0"]
    pal = spec.get("pal") or PALS["sunrise"]; v = spec.get("variant", 0)
    if kind == "card":
        c.drawRect(skia.Rect(0, 0, W, H), kit.fp((0, 0, 0)))
        text = " ".join(l["text"] for l in spec.get("lines", [])) or spec.get("text", "")
        text = spec.get("text", text)
        if sh["cues"]:
            c0, c1 = sh["cues"][0][3], sh["cues"][-1][4]; frac = sc.K(t, c0, max(c1 - c0, .5))
        else: frac = sc.K(gt, .2, .8)
        words = text.split(); n = max(1, math.ceil(frac * len(words))) if frac > 0 else 0
        shown = words[:n]; rows = []; row = ""
        for w_ in shown:
            if kit.text_w((row + " " + w_).strip(), 130, kit.FONT_HAND) > W - 360 and row: rows.append(row); row = w_
            else: row = (row + " " + w_).strip()
        rows.append(row); y0 = H / 2 - (len(rows) - 1) * 80 + 40
        for i, r in enumerate(rows):
            kit.label(c, r, W / 2, y0 + i * 160, 130, (255, 255, 255), kit.FONT_HAND, align="center", skew=0)
        return
    if kind == "map":
        draw_map(c, spec, gt, spec.get("pal") or PALS["sunrise"]); return
    if kind == "insert":
        # Inserts are object close-ups. Do not inherit the default Paris office
        # (or any story location) when the storyboard intentionally has no set.
        c.drawRect(skia.Rect(-900, -900, W + 900, H + 900), kit.fp(pal["dark"]))
        c.drawOval(skia.Rect(150, 80, 1770, 1120), kit.fp(pal["wall"], 60, blur=110))
        c.save()
        if spec.get("_portrait"):
            c.translate(960, 540)
            c.scale(.46, .46)
            c.translate(-960, -540)
        draw_prop(c, spec, gt, pal, sh["i"])
        c.restore()
        return
    st = spec.get("set", "office")
    chars = [(w, proj["cast"][w]) for w in spec.get("chars", [])]
    spk = next((cu for cu in sh["cues"] if cu[3] <= t < cu[4] + .05), None)
    closeup = spec.get("_mode") == "closeup" and bool(chars)
    if closeup: kit.blur_begin(c, 12)  # the set goes soft behind a big face
    if st == "office":
        sc.office_bg(c, t, gt, plant=spec.get("plant", False))
    elif st == "sky":  # exterior night with landmark
        sc.sky(c); sc.stars(c, t); sc.moon(c, 300, 200, 55); sc.cloud(c, 1300 + gt * 6, 260, 1.2)
        c.save(); c.translate(0, 120); sc.far_city(c, 800, 5); c.restore()
        sc.tower(c, W / 2 + 200, 960, 760, t=t)
    elif st in custom_scenes(name):  # assistant-written scene
        fn = custom_scenes(name)[st]
        # Return to a location with a slightly different background crop so
        # repeated coverage does not look like a frozen repeated plate.
        coverage = int(v) % 3
        scale = (1.0, 1.08, 1.16)[coverage]
        shift_x = (0, -42, 42)[coverage]
        c.save(); c.translate(W / 2 + shift_x, H / 2); c.scale(scale, scale); c.translate(-W / 2, -H / 2)
        if (name, st) in _aware: fn(c, t, gt, sc, kit, skia, spec)
        else:  # older scene code with a fixed navy palette: recolour it into this shot's palette
            lp = skia.Paint(); lp.setColorFilter(grade_cf(pal)); c.saveLayer(None, lp)
            fn(c, t, gt, sc, kit, skia, spec); c.restore()
        c.restore()
    else:
        paper(c, pal)
    if closeup: c.restore()
    xs = char_xs(spec, v)
    if closeup:  # one big face (whoever is talking), turned a little toward the other person
        who_ = spec.get("action_actor") if spec.get("action_actor") in dict(chars) else (spk[1] if spk and spk[1] in dict(chars) else chars[0][0])
        others = [w for w, _ in chars if w != who_]
        chars = [(w, cd) for w, cd in chars if w == who_]
        xs = {who_: W / 2 + (-90 if others and who_ < others[0] else 90 if others else 0)}
    for (who, cd) in chars:
        sq = max(0.0, 1 - (gt - .02) / .25) * .12 if gt < .27 else 0
        talking = spk is not None and spk[1] == who
        m = "smile"
        if talking:
            mt = mouth_at(name, spk[0], t - spk[3]); m = {"closed": "flat", "mid": "mid", "open": "open"}[mt]
        bx = xs.get(who, cd.get("x", 960)); yb = cd.get("y", 985)
        sl = kit.ease_out(sc.K(gt, 0, .5)); slx = (1 - sl) * (-420 if bx < 960 else 420)
        fc = (-.45 if bx > 960 else .45) if len(chars) == 1 else (.45 if bx < 960 else -.45)
        csz = cd.get("s", 1.0)
        if closeup:
            csz, yb, slx = 2.15, 1390, 0; fc = -.72 if bx > 960 else .72 if bx < 960 else .5
        gi = GESTS[(sh["i"] + len(who)) % len(GESTS)]
        arms = tuple(cd.get("arms", gi if talking else ("down", "down")))
        visual_action = spec.get("visual_action")
        action_actor = spec.get("action_actor") or (spk[1] if spk else (chars[0][0] if chars else None))
        is_actor = who == action_actor
        is_handover = visual_action == "hand_over"
        action_k = kit.ease_out(sc.K(gt, .04, .28))
        arm_to = lambda start, end: (start, end, action_k)
        eyes = "closed" if kit.blink(t, 2.3, bx % 1.1) else cd.get("eyes", "dot")
        brow = cd.get("brow", 0.0); brow_tilt = cd.get("brow_tilt", 0.0)
        tilt = cd.get("tilt", 0.0); sweat = -1.0; legs = None; pupil = cd.get("pupil", 0.0)
        if is_actor and visual_action in ("point", "present"):
            arms = ("down", arm_to("down", "gesture" if visual_action == "point" else "present")) if bx < 960 else (arm_to("down", "present" if visual_action == "present" else "gesture"), "down")
        elif is_actor and visual_action == "open":
            arms = (arm_to("down", "present"), arm_to("down", "present"))
        elif is_actor and visual_action == "inspect":
            arms = (arm_to("down", "chin"), "down"); tilt = -5.0; pupil = -.25
        elif is_actor and visual_action == "write":
            arms = ("down", arm_to("down", "push")); tilt = 3.0
        elif is_actor and visual_action == "turn":
            fc = fc * (1 - action_k) - fc * action_k; tilt = -3.0 * action_k
        elif is_actor and visual_action == "react":
            react = max(0.0, 1.0 - gt / .9)
            eyes = "wide" if react > .12 else eyes; brow += .9 * react
            sweat = gt * 2.2 if .08 < gt < .95 else -1.0
            sq = max(sq, .1 * math.exp(-gt * 7))
            arms = (arm_to("down", "gesture"), arm_to("down", "chin"))
        elif is_actor and visual_action == "listen":
            arms = (arm_to("down", "chin"), "down"); tilt = 2.0 * math.sin(gt * 1.8)
        elif is_actor and visual_action == "stamp":
            arms = (arm_to("down", "push"), arm_to("down", "push")); sq = max(sq, .08 * math.exp(-max(gt - .35, 0) * 12))
        elif is_actor and visual_action == "walk":
            walk = max(0.0, 1.0 - sc.K(gt, .9, .65)); direction = 1 if bx < 960 else -1
            bx += direction * 62 * min(gt / .9, 1.0)
            legs = kit.walk_legs(gt * 7.0, stride=34 * walk, lift=17 * walk)
            arms = ("gesture", "down"); tilt = 2.0 * math.sin(gt * 7.0) * walk
        elif is_handover and not is_actor:
            arms = (arm_to("down", "hold"), arm_to("down", "present")); tilt = 2.0 * math.sin(gt * 2.0)
        elif is_actor and is_handover:
            arms = (arm_to("down", "present"), arm_to("down", "hold"))
        bob = 3 * math.sin(t * 2.6 + bx) + (10 * abs(math.sin(gt * 16)) if sl < 1 else 0)
        if visual_action == "walk" and is_actor:
            bob += 4 * abs(math.sin(gt * 7.0)) * walk
        kit.draw_char3(c, bx + slx, yb, csz, look_of(proj, who), face=cd.get("face", fc), mouth=m,
                       eyes=eyes, bob=bob, squash=sq, hat=cd.get("hat", False),
                       arms=arms, brow=brow, brow_tilt=brow_tilt, tilt=tilt, sweat=sweat, legs=legs, pupil=pupil,
                       rim=cd.get("rim") or ((255, 220, 160) if pal.get("mood") == "night" else (238, 246, 255)))
    if st == "office": sc.office_night(c)
    elif st == "sky": kit.night(c, [("pool", W / 2 + 200, 560, 900, .8)], "#6A78B8")


def emphasis_time(sh, fallback):
    spec = sh["spec"]
    line = spec.get("emphasis_line", 1)
    fraction = spec.get("emphasis_fraction", 0)
    if type(line) is int and 1 <= line <= len(sh["cues"]) and type(fraction) in (int, float) and 0 <= fraction <= 1:
        _, _, _, start, end = sh["cues"][line - 1]
        return start - sh["s0"] + (end - start) * fraction
    return fallback


def draw_overlay(sh, c, t, frame_w=W, frame_h=H):
    """Tag, lower-third, stamp and pop text sit on the screen, never cropped by the camera."""
    spec = sh["spec"]; gt = t - sh["s0"]; pal = spec.get("pal") or PALS["sunrise"]; pop = kit.pop
    portrait = frame_h > frame_w
    if spec.get("tag"):
        c.save()
        scale = min(1, (frame_w - 100) / max(1, kit.text_w(spec["tag"], 44) + 64))
        c.scale(scale, scale)
        sc.tag(c, spec["tag"], sc.K(gt, .1, .4), 50 / scale, (160 if portrait else H - 86) / scale)
        c.restore()
    if spec.get("name"):
        c.save()
        scale = min(1, (frame_w - 100) / max(464, kit.text_w(spec["name"], 76) + 84, kit.text_w(spec.get("sub", ""), 40) + 84))
        c.scale(scale, scale)
        sc.lower_third(c, spec["name"], spec.get("sub", ""), sc.K(gt, .3, .4), 50 / scale, frame_h * .7 / scale)
        c.restore()
    stamp_at = emphasis_time(sh, .6)
    pop_at = emphasis_time(sh, .3)
    if spec.get("stamp") and gt > stamp_at:
        size = min(150, 150 * frame_w * .7 / max(1, kit.text_w(spec["stamp"], 150, sc.MARKER) + 100))
        sc.stamp(c, spec["stamp"], frame_w / 2, frame_h * .48, sc.K(gt, stamp_at, .2), size=size)
    if spec.get("pop") and gt > pop_at:
        pu = pop(sc.K(gt, pop_at, .3)); c.save(); c.translate(frame_w / 2, frame_h * .22); c.rotate(math.radians(-4)); c.scale(pu, pu)
        size = 130 * min(1, frame_w * .8 / max(1, kit.text_w(spec["pop"], 130, kit.FONT_HAND)))
        kit.label(c, spec["pop"], 0, 0, size, pal["accent"] if pal["mood"] == "day" else (184, 240, 74), kit.FONT_HAND, align="center", stroke=15); c.restore()
    if spec.get("captions"):
        from captions import caption_at
        text = caption_at(sh["cues"], spec.get("lines", []), t)
        if text:
            size = 56
            size *= min(1, (frame_w * .8) / max(1, kit.text_w(text, size, kit.FONT_CAPTION)))
            kit.label(c, text, frame_w / 2, frame_h * .78, size, (255, 255, 255),
                      kit.FONT_CAPTION, align="center", stroke=8, skew=0)


def polaroid(c, img, k, head, spec, frame_w=W, frame_h=H):
    """Camera flash freezes the last frame into a tilted polaroid; a red marker circles the hero and a payoff line is written."""
    W, H = frame_w, frame_h
    c.clear(kit.C((12, 12, 22))); u = kit.ease_out(min(k / .32, 1))
    c.save(); c.translate(W / 2, H / 2 - 56 * u); c.rotate(math.radians(-4.0 * u)); s_ = 1 - .33 * u; c.scale(s_, s_)
    c.drawRect(skia.Rect(-W / 2 - 30, -H / 2 - 30, W / 2 + 70, H / 2 + 200), kit.fp((0, 0, 0), 120, blur=30))
    c.drawRect(skia.Rect(-W / 2 - 44, -H / 2 - 44, W / 2 + 44, H / 2 + 170), kit.fp((247, 242, 230)))
    c.drawImageRect(img, skia.Rect(-W / 2, -H / 2, W / 2, H / 2), skia.SamplingOptions(skia.FilterMode.kLinear))
    c.drawRect(skia.Rect(-W / 2, -H / 2, W / 2, H / 2), kit.ink(4, (24, 22, 27), 160))
    if k > .3:
        cu = min((k - .3) / .4, 1); hx, hy = head[0] - W / 2, head[1] - H / 2; ring = skia.Path()
        ring.addArc(skia.Rect(hx - 185, hy - 190, hx + 195, hy + 175), -110, 352.0 * kit.ease(cu)); c.drawPath(ring, kit.ink(18, RED))
    if k > .68:
        text = spec.get("payoff", "THE END")
        size = min(118, 118 * (W - 80) / max(1, kit.text_w(text, 118, kit.FONT_HAND)))
        kit.label(c, text, -W / 2 + 40, H / 2 + 128, size, RED, kit.FONT_HAND, skew=0, alpha=min((k - .68) / .12, 1))
    c.restore()
    fl = max(0, 1 - k / .22)
    if fl > 0: c.drawRect(skia.Rect(0, 0, W, H), kit.fp((255, 255, 255), 255 * fl))


def draw_portrait_card(c, sh, t, width, height):
    spec = sh["spec"]
    text = spec.get("text") or " ".join(line["text"] for line in spec.get("lines", []))
    cues = sh["cues"]
    progress = sc.K(t, cues[0][3], max(.5, cues[-1][4] - cues[0][3])) if cues else sc.K(t - sh["s0"], .2, .8)
    words = text.split()
    shown = " ".join(words[:math.ceil(progress * len(words))])
    size = 88
    rows, row = [], ""
    for word in shown.split():
        if row and kit.text_w(row + " " + word, size, kit.FONT_HAND) > width * .8:
            rows.append(row)
            row = word
        else:
            row = (row + " " + word).strip()
    if row:
        rows.append(row)
    y = height / 2 - (len(rows) - 1) * 60
    for index, row in enumerate(rows):
        fit = min(size, size * width * .8 / max(1, kit.text_w(row, size, kit.FONT_HAND)))
        kit.label(c, row, width / 2, y + index * 120, fit, (255, 255, 255),
                  kit.FONT_HAND, align="center", skew=0)


def render_one(args):
    name, i, stills = args
    _imports(); proj = load(name); TL = timeline(name, proj); sh = TL[i]
    n0, n1 = round(sh["s0"] * FPS), round(sh["s1"] * FPS)
    frame_w, frame_h = output_size(proj)
    portrait = frame_h > frame_w
    viewport_scale = frame_h / H
    viewport_width = frame_w / viewport_scale
    surf = skia.Surface(frame_w, frame_h); c = surf.getCanvas()
    push = sh["spec"].get("push", .06); card = sh["spec"]["kind"] == "card"
    frames = range(n0, n1)
    out = os.path.join(pdir(name), "shots"); os.makedirs(out, exist_ok=True)
    if stills:  # one busy frame: 70% through the shot
        frames = [n0 + int((n1 - n0) * .7)]
    else:
        p = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{frame_w}x{frame_h}", "-r", str(FPS), "-i", "-",
                              "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-threads", "2",
                              "-pix_fmt", "yuv420p", f"{out}/shot_{i:02d}.tmp.mp4"], stdin=subprocess.PIPE)
    polar = sh["spec"].get("ending") == "polaroid" and not card
    flash_t = max(.6, (n1 - n0) / FPS - 2.6); frozen = None; head = (W / 2, 600)
    for f in frames:
        if not stills and (f - n0) % FPS == 0:
            say(f"ช็อต {i + 1} · วาดแล้ว {f - n0}/{n1 - n0} เฟรม")
        t = f / FPS; e = kit.ease((f - n0) / max(n1 - n0 - 1, 1)); wx = sig = 0
        if i > 0 and f - n0 < 4 and whip_transition(TL, i):
            wx = (4 - (f - n0)) ** 2 * 52; sig = (4 - (f - n0)) * 18
        if i < len(TL) - 1 and n1 - f <= 5 and not card and whip_transition(TL, i + 1):
            wx = -((6 - (n1 - f)) ** 2) * 34; sig = (6 - (n1 - f)) * 16
        c.clear(kit.C((0, 0, 0))); c.save()
        if card: z, cx_, cy_, sx_, sy_, fl = 1 + .04 * e, W / 2, H / 2, 0, 0, 0
        else:
            z, cx_, cy_, sx_, sy_, fl = cam_state(sh, t - sh["s0"], e)
            hx_, hy_ = viewport_width / (2 * z), H / (2 * z)
            cx_ = min(max(cx_, hx_), W - hx_); cy_ = min(max(cy_, hy_), H - hy_)
        if card and portrait:
            draw_portrait_card(c, sh, t, frame_w, frame_h)
        else:
            c.translate(frame_w / 2 + wx + sx_, frame_h / 2 + sy_)
            c.scale(z * viewport_scale, z * viewport_scale)
            c.translate(-cx_, -cy_ - 5)
            draw_shot(name, proj, sh, c, t)
        c.restore()
        if not card: draw_overlay(sh, c, t, frame_w, frame_h)
        night = sh["spec"].get("set") in ("office", "sky") or (sh["spec"].get("pal") or {}).get("mood") == "night"
        if not card:
            kit.finish(surf, bloom=.42 if night else .14)
            c.save()
            c.scale(frame_w / W, frame_h / H)
            kit.vignette(c, .64 if night else .20)
            c.restore()
        if polar:
            gt_ = t - sh["s0"]
            if gt_ < flash_t:
                xs_ = list(sh["spec"].get("_xs", {}).values()); bx_ = xs_[0] if xs_ else W / 2
                head = (frame_w / 2 + sx_ + (bx_ - cx_) * z * viewport_scale,
                        frame_h / 2 + sy_ + (610 - cy_ - 5) * z * viewport_scale)
            else:
                if frozen is None: frozen = surf.makeImageSnapshot()
                polaroid(c, frozen, gt_ - flash_t, head, sh["spec"], frame_w, frame_h)
        if fl > .01: c.drawRect(skia.Rect(0, 0, frame_w, frame_h), kit.fp((255, 255, 255, int(255 * min(fl, 1)))))
        if sig:
            img = surf.makeImageSnapshot(); c.clear(kit.C((0, 0, 0)))
            bp = skia.Paint(); bp.setImageFilter(skia.ImageFilters.Blur(sig, 0.01, skia.TileMode.kClamp)); c.drawImage(img, 0, 0, skia.SamplingOptions(), bp)
        if stills:
            surf.makeImageSnapshot().save(f"{out}/still_{i:02d}.png", skia.kPNG)
        else:
            p.stdin.write(surf.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType).tobytes())
    if not stills:
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError(f"FFmpeg failed on shot {i + 1}")
        os.replace(f"{out}/shot_{i:02d}.tmp.mp4", f"{out}/shot_{i:02d}.mp4")
        with open(f"{out}/shot_{i:02d}.mp4.size.json", "w", encoding="utf-8") as metadata:
            json.dump([frame_w, frame_h], metadata)
    say(f"ช็อต {i + 1} · {'ภาพนิ่ง' if stills else 'วิดีโอ'}เสร็จแล้ว")
    return i


def cmd_stills(name):
    _imports(); proj = load(name); n = len(proj["shots"]); preflight(name, proj)
    with Pool(render_workers(n)) as pool: pool.map(render_one, [(name, i, True) for i in range(n)])
    d = os.path.join(pdir(name), "shots")
    sheet = os.path.join(pdir(name), "contact_sheet.png")
    thumb = "270:480" if proj.get("aspect") == "portrait" else "480:270"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-start_number", "0", "-i", f"{d}/still_%02d.png",
                    "-vf", f"scale={thumb},tile=4x{math.ceil(n / 4)}:nb_frames={n}:padding=6:color=black",
                    "-frames:v", "1", sheet], check=True)
    say("contact sheet:", sheet)


def join_shots(name, indices, filename):
    d = os.path.join(pdir(name), "shots"); os.makedirs(d, exist_ok=True)
    lst = os.path.join(d, f"{filename}.txt")
    with open(lst, "w", encoding="utf-8") as f:
        f.write("".join(f"file 'shot_{i:02d}.mp4'\n" for i in indices))
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    os.path.join(pdir(name), filename)], check=True)


def cmd_pilot(name):
    _imports(); proj = load(name); TL = timeline(name, proj); preflight(name, proj)
    if not TL: raise ValueError("project has no shots")
    end_at = min(20.0, TL[-1]["s1"])
    indices = [sh["i"] for sh in TL if sh["s0"] < end_at]
    actual_end = TL[indices[-1]]["s1"]
    d = os.path.join(pdir(name), "shots"); os.makedirs(d, exist_ok=True)
    # A pilot is a visual review render. Rebuild its shots from current scene
    # code and renderer even when old shot videos are already on disk.
    todo = indices
    render_pending_shots(name, TL, todo)
    join_shots(name, indices, "pilot.mp4")
    say("pilot:", os.path.join(pdir(name), "pilot.mp4"), "| %.1fs" % actual_end)


def render_pending_shots(name, timeline_shots, indices):
    if not indices:
        return
    # Start longer shots first so they do not hold up the end of the render.
    ordered = sorted(indices, key=lambda i: timeline_shots[i]["s1"] - timeline_shots[i]["s0"], reverse=True)
    with Pool(render_workers(len(ordered))) as pool:
        pool.map(render_one, [(name, i, False) for i in ordered], chunksize=1)


def cmd_render(name, fresh=False):
    _imports(); proj = load(name); n = len(proj["shots"]); preflight(name, proj)
    d = os.path.join(pdir(name), "shots"); os.makedirs(d, exist_ok=True)
    todo = list(range(n)) if fresh else [i for i in range(n) if not reusable_shot(f"{d}/shot_{i:02d}.mp4", output_size(proj))]
    render_pending_shots(name, timeline(name, proj), todo)
    join_shots(name, range(n), "video.mp4")
    say("video:", os.path.join(pdir(name), "video.mp4"))


# ------------------------------------------------------------------ audio
def _music(total, cues_black):
    """Original light swing bed: warm bass, short chord chops and a soft offbeat pulse."""
    n = int(total * SR); t = np.arange(n) / SR; bpm = 104; beat = 60 / bpm
    chords = [(110.0, (220.0, 261.6, 329.6)), (87.3, (174.6, 220.0, 261.6)), (73.4, (146.8, 174.6, 220.0)), (82.4, (164.8, 207.7, 246.9))]
    y = np.zeros(n)
    for b in range(int(total / beat) + 1):
        root, ch = chords[(b // 4) % 4]; s0 = int(b * beat * SR); L = min(int(beat * SR), n - s0)
        if L <= 0: break
        tt = np.arange(L) / SR; env = np.exp(-tt * 3.2)
        y[s0:s0 + L] += .5 * np.sin(2 * np.pi * root * tt) * env
        if b % 4 == 0:
            pad = sum(np.sin(2 * np.pi * f * np.arange(min(int(4 * beat * SR), n - s0)) / SR) for f in ch) * .06
            y[s0:s0 + len(pad)] += pad * np.minimum(1, np.arange(len(pad)) / (SR * .3))
        # Short chord chops on the swung offbeat keep the bed moving without
        # competing with narration or resembling a recognizable melody.
        off = int((b * beat + beat * .66) * SR)
        chop = min(int(beat * .27 * SR), n - off)
        if chop > 0:
            u = np.arange(chop) / SR; env_chop = np.exp(-u * 13)
            for f in ch:
                reed = (np.sin(2 * np.pi * f * u) + .34 * np.sin(4 * np.pi * f * u)
                        + .12 * np.sin(6 * np.pi * f * u))
                y[off:off + chop] += .018 * reed * env_chop
    # Fade out into black chapter cards, hold near silence, then fade back in.
    for (a, b_) in cues_black:
        i0, i1 = max(0, int((a - .12) * SR)), max(0, int(a * SR))
        i2, i3 = min(n, int(b_ * SR)), min(n, int((b_ + .18) * SR))
        if i1 > i0: y[i0:i1] *= np.linspace(1, 0, i1 - i0) ** 2
        if i2 > i1: y[i1:i2] = 0
        if i3 > i2: y[i2:i3] *= np.linspace(0, 1, i3 - i2) ** 2
    return y


def _effect_wave(tag, length, seed):
    """Small original procedural cues; no external samples or copyrighted recordings."""
    n = max(1, int(length * SR)); t = np.arange(n, dtype=np.float32) / SR
    u = np.arange(n, dtype=np.float32) / max(n - 1, 1)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n).astype(np.float32)
    if tag == "whoosh":
        env = np.maximum(np.sin(np.pi * np.clip(u, 0, 1)), 0.0) ** 1.5
        sweep = np.sin(2 * np.pi * (170 * t + 310 * t * t))
        return (.10 * noise + .035 * sweep) * env
    if tag in ("paper", "marker", "cash"):
        pulse = np.maximum(0, np.sin(2 * np.pi * (8 if tag == "paper" else 13) * t)) ** 5
        env = np.exp(-t * (3.0 if tag == "cash" else 4.5))
        gain = .075 if tag == "cash" else .055
        return noise * pulse * env * gain
    if tag == "stamp" or tag == "impact":
        f0 = 82 if tag == "stamp" else 58
        tone = np.sin(2 * np.pi * (f0 * t - 18 * t * t)) * np.exp(-t * 15)
        click = noise * np.exp(-t * 75)
        return .22 * tone + .065 * click
    if tag == "pop":
        f = 760 - 390 * np.clip(u, 0, 1)
        phase = 2 * np.pi * np.cumsum(f) / SR
        return .065 * np.sin(phase) * np.exp(-t * 13)
    if tag == "ping":
        tone = np.sin(2 * np.pi * 1040 * t) + .35 * np.sin(2 * np.pi * 1560 * t)
        return .035 * tone * np.exp(-t * 22)
    if tag == "shutter":
        click = noise * np.exp(-t * 100)
        spring = np.sin(2 * np.pi * (380 * t + 110 * t * t)) * np.exp(-t * 24)
        return .12 * click + .035 * spring
    if tag == "train":
        whistle = (np.sin(2 * np.pi * 660 * t) + .45 * np.sin(2 * np.pi * 990 * t)) * np.sin(np.pi * np.clip(u, 0, 1))
        chug = noise * np.maximum(0, np.sin(2 * np.pi * 7 * t)) ** 6 * np.exp(-t * 1.8)
        return .035 * whistle + .035 * chug
    return np.zeros(n, dtype=np.float32)


def _sound_effects(total, TL):
    """Layer restrained, event-led sound cues under the narration."""
    n = int(total * SR); out = np.zeros(n, dtype=np.float32)
    lengths = {"whoosh": .24, "paper": .34, "marker": .42, "cash": .48,
               "stamp": .28, "impact": .22, "pop": .14, "ping": .18, "shutter": .12, "train": .9}
    valid = set(lengths)
    def place(tag, at, index):
        if tag not in valid or at < 0 or at >= total: return
        cue = _effect_wave(tag, lengths[tag], (index + 1) * 92821 + int(at * 1000))
        start = int(at * SR); end = min(n, start + len(cue))
        if end > start: out[start:end] += cue[:end - start]

    for sh in TL:
        spec = sh["spec"]; kind = spec.get("kind"); start = sh["s0"]
        if kind == "card":
            # A quiet low hit gives chapter cards a deliberate punctuation.
            place("impact", start, sh["i"] * 17)
            continue
        # Whooshes match the selected visual whips; ordinary cuts stay clean.
        if whip_transition(TL, sh["i"]): place("whoosh", max(0, start - .04), sh["i"])
        cues = spec.get("sfx", [])
        if isinstance(cues, str): cues = [cues]
        if not cues:
            if kind == "insert": cues = ["paper", "marker"]
            elif kind == "map": cues = ["ping"]
            else: cues = []
            if spec.get("stamp"): cues.append("stamp")
            if spec.get("pop"): cues.append("pop")
            if spec.get("ending") == "polaroid": cues.append("shutter")
        at = emphasis_time(sh, .6)
        used = 0
        for tag in cues[:2]:
            tag = str(tag).lower()
            offset = .12 if tag in ("paper", "stamp", "cash", "impact") else .78 if used else .22
            place(tag, start + (at if tag in ("stamp", "pop", "impact") else offset), sh["i"] * 17 + used)
            used += 1
    return out


def cmd_audio(name):
    import soundfile as sf, scipy.signal as ss
    proj = load(name); TL = timeline(name, proj); A = os.path.join(pdir(name), "audio")
    total = TL[-1]["s1"] + .6; n = int(total * SR); voice = np.zeros(n)
    cards = [(sh["s0"], sh["s1"]) for sh in TL if sh["spec"].get("kind") == "card"]
    for sh in TL:
        for (key, who, text, t0, t1) in sh["cues"]:
            p = os.path.join(A, key + ".wav")
            if not os.path.exists(p): continue
            s, sr = sf.read(p); s = s.mean(1) if s.ndim > 1 else s
            s = ss.resample_poly(s, SR, sr); i0 = int(t0 * SR); voice[i0:i0 + len(s)] += s[:n - i0]
    sos = ss.butter(2, 72, "hp", fs=SR, output="sos"); voice = ss.sosfilt(sos, voice)
    env = np.convolve(np.abs(voice), np.ones(int(.05 * SR)) / int(.05 * SR), "same"); env = np.minimum(1, env / (env.max() + 1e-9) * 6)
    duck = 1 - .6 * np.convolve(env, np.ones(int(.25 * SR)) / int(.25 * SR), "same")
    mus = _music(total, cards) * .36 * duck
    fx = _sound_effects(total, TL) * .42
    mix = np.tanh((voice * 1.0 + mus + fx) * 1.1)
    wav = os.path.join(pdir(name), "mix.wav"); sf.write(wav, mix.astype(np.float32), SR)
    final = os.path.join(pdir(name), "final.mp4"); vid = os.path.join(pdir(name), "video.mp4")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", vid, "-i", wav, "-map", "0:v", "-map", "1:a", "-af", "loudnorm=I=-14:TP=-1.5:LRA=7",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", final], check=True)
    say("final:", final, "| length %.1fs" % total)


# ------------------------------------------------------------------ misc
def cmd_init(name):
    d = pdir(name); os.makedirs(d, exist_ok=True); p = os.path.join(d, "project.json")
    if os.path.exists(p): say("exists:", p); return
    with open(p, "w", encoding="utf-8") as f: json.dump(SAMPLE, f, indent=2, ensure_ascii=False)
    say("created:", p)


def cmd_check():
    ok = True
    for mod in ("skia", "numpy", "soundfile", "scipy", "sherpa_onnx"):
        try: __import__(mod); say("ok  ", mod)
        except Exception: say("MISSING", mod, "-> pip install", {"skia": "skia-python", "sherpa_onnx": "sherpa-onnx"}.get(mod, mod)); ok = False
    say("ok  " if shutil.which(FFMPEG) else "MISSING", "ffmpeg")
    say("ok  " if os.path.exists(os.path.join(KOKORO, "model.onnx")) else "MISSING (voice, optional)", "Kokoro model at", KOKORO)
    say("   download: curl -sSL -O https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2")
    for f in os.listdir(os.path.join(HERE, "fonts")): say("font", f)
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"): print(__doc__); sys.exit(0)
    cmd = a[0]; nm = a[1] if len(a) > 1 else None
    if cmd == "check": cmd_check()
    elif nm is None: print(__doc__); sys.exit(1)
    elif cmd == "validate":
        from validate import validate
        r = validate(load(nm), a[2] if len(a) > 2 else None); print(json.dumps(r, indent=1)); sys.exit(0 if r["ok"] else 1)
    elif cmd == "init": cmd_init(nm)
    elif cmd == "tts": cmd_tts(nm)
    elif cmd == "stills": cmd_stills(nm)
    elif cmd == "pilot": cmd_pilot(nm)
    elif cmd == "render": cmd_render(nm)
    elif cmd == "render-fresh": cmd_render(nm, fresh=True)
    elif cmd == "audio": cmd_audio(nm)
    elif cmd == "all": cmd_tts(nm); cmd_render(nm); cmd_audio(nm)
    else: print(__doc__); sys.exit(1)
