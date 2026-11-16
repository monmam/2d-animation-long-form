#!/usr/bin/env python3
"""videomaker - turn a small JSON script into a 2D ink-style animated explainer (MP4).
Made for the "2d-animation-long-form-aivxer" skill.

Usage (run from the videomaker folder, with the venv python):
  python make.py init  myvideo            create myvideo/project.json (editable sample)
  python make.py check                    check dependencies, fonts and voice models
  python make.py tts    myvideo           voice every line (Kokoro) -> myvideo/audio/*.wav
  python make.py stills myvideo           PNG contact sheet of the busiest frames (look before rendering!)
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
from config import W, H, FPS, SR, KOKORO, FFMPEG, WORKERS, VOICES, say  # noqa: E402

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


def load(name):
    with open(os.path.join(pdir(name), "project.json"), encoding="utf-8") as f:
        return json.load(f)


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
        who = ln["who"]; vname = proj.get("voices", {}).get(who, who)
        sid = VOICES.get(vname, vname if isinstance(vname, int) else VOICES["narrator"])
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
    look = c.get("look", "LUSTIG")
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


def custom_scenes(name):
    """Scenes defined in <project>/scenes.py as SCENES = {"set_name": fn(c, t, gt, sc, kit, skia, spec)}.
    The file only exists after the user approved it (server /scene/approve)."""
    if name not in _custom:
        p = os.path.join(pdir(name), "scenes.py"); d = {}
        if os.path.exists(p):
            try: exec(compile(open(p, encoding="utf-8").read(), p, "exec"), d)
            except Exception as e: say("!! scenes.py failed:", e)
        _custom[name] = d.get("SCENES", {})
    return _custom[name]


def draw_shot(name, proj, sh, c, t):
    K, ease, pop, back = kit.K if hasattr(kit, "K") else sc.K, kit.ease, kit.pop, kit.back
    spec = sh["spec"]; kind = spec["kind"]; gt = t - sh["s0"]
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
        for i, r in enumerate(rows): kit.label(c, r, W / 2, y0 + i * 160, 130, "#FFFFFF", kit.FONT_HAND, align="center", skew=0)
        return
    st = spec.get("set", "office")
    chars = [(w, proj["cast"][w]) for w in spec.get("chars", [])]
    spk = next((cu for cu in sh["cues"] if cu[3] <= t < cu[4] + .05), None)
    if st == "office":
        sc.office_bg(c, t, gt, plant=spec.get("plant", False))
    elif st == "sky":  # exterior night with landmark
        sc.sky(c); sc.stars(c, t); sc.moon(c, 300, 200, 55); sc.cloud(c, 1300 + gt * 6, 260, 1.2)
        c.save(); c.translate(0, 120); sc.far_city(c, 800, 5); c.restore()
        sc.tower(c, W / 2 + 200, 960, 760, t=t)
    elif st in custom_scenes(name):  # approved assistant-written scene (<project>/scenes.py)
        custom_scenes(name)[st](c, t, gt, sc, kit, skia, spec)
    else:
        c.drawRect(skia.Rect(-900, -900, W + 900, H + 900), kit.fp(spec.get("bg", "#1A2250")))
    for (who, cd) in chars:
        sq = max(0.0, 1 - (gt - .02) / .25) * .12 if gt < .27 else 0
        talking = spk is not None and spk[1] == who
        m = "smile"
        if talking:
            mt = mouth_at(name, spk[0], t - spk[3]); m = {"closed": "flat", "mid": "mid", "open": "open"}[mt]
        yb = cd.get("y", 985)
        kit.draw_char3(c, cd.get("x", 960), yb, cd.get("s", 1.0), look_of(proj, who), face=cd.get("face", 0), mouth=m,
                       eyes="closed" if kit.blink(t, 2.3, cd.get("x", 0) % 1.1) else cd.get("eyes", "dot"),
                       bob=3 * math.sin(t * 2.6 + cd.get("x", 0)), squash=sq, hat=cd.get("hat", False),
                       arms=tuple(cd.get("arms", ("gesture", "down") if talking else ("down", "down"))),
                       brow=cd.get("brow", 0.0), rim="#CFE0FF" if st == "office" else None)
    if st == "office": sc.office_night(c)
    elif st == "sky": kit.night(c, [("pool", W / 2 + 200, 560, 900, .8)], "#6A78B8")
    if spec.get("tag"): sc.tag(c, spec["tag"], sc.K(gt, .1, .4))
    if spec.get("name"): sc.lower_third(c, spec["name"], spec.get("sub", ""), sc.K(gt, .3, .4), 80, 760)
    if spec.get("stamp"): sc.stamp(c, spec["stamp"], 960, 520, sc.K(gt, .6, .2))
    if spec.get("pop"):
        pu = pop(sc.K(gt, .3, .3)); c.save(); c.translate(W / 2, 240); c.rotate(math.radians(-4)); c.scale(pu, pu)
        kit.label(c, spec["pop"], 0, 0, 130, "#B8F04A", kit.FONT_HAND, align="center", stroke=15); c.restore()


def render_one(args):
    name, i, stills = args
    _imports(); proj = load(name); TL = timeline(name, proj); sh = TL[i]
    n0, n1 = round(sh["s0"] * FPS), round(sh["s1"] * FPS)
    surf = skia.Surface(W, H); c = surf.getCanvas()
    push = sh["spec"].get("push", .06); card = sh["spec"]["kind"] == "card"
    frames = range(n0, n1)
    out = os.path.join(pdir(name), "shots"); os.makedirs(out, exist_ok=True)
    if stills:  # one busy frame: 70% through the shot
        frames = [n0 + int((n1 - n0) * .7)]
    else:
        p = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                              "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", f"{out}/shot_{i:02d}.tmp.mp4"], stdin=subprocess.PIPE)
    for f in frames:
        t = f / FPS; e = kit.ease((f - n0) / max(n1 - n0 - 1, 1)); wx = sig = 0
        if i > 0 and f - n0 < 4: wx = (4 - (f - n0)) ** 2 * 52; sig = (4 - (f - n0)) * 18
        if i < len(TL) - 1 and n1 - f <= 5 and not card: wx = -((6 - (n1 - f)) ** 2) * 34; sig = (6 - (n1 - f)) * 16
        c.clear(kit.C((0, 0, 0))); c.save(); c.translate(W / 2 + wx, H / 2); z = 1 + push * e; c.scale(z, z); c.translate(-W / 2, -H / 2 - 5)
        draw_shot(name, proj, sh, c, t); c.restore()
        if not card: kit.finish(surf); kit.vignette(c, .64)
        if sig:
            img = surf.makeImageSnapshot(); c.clear(kit.C((0, 0, 0)))
            bp = skia.Paint(); bp.setImageFilter(skia.ImageFilters.Blur(sig, 0.01, skia.TileMode.kClamp)); c.drawImage(img, 0, 0, skia.SamplingOptions(), bp)
        if stills:
            surf.makeImageSnapshot().save(f"{out}/still_{i:02d}.png", skia.kPNG)
        else:
            p.stdin.write(surf.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType).tobytes())
    if not stills:
        p.stdin.close()
        if p.wait() == 0: os.replace(f"{out}/shot_{i:02d}.tmp.mp4", f"{out}/shot_{i:02d}.mp4")
    return i


def cmd_stills(name):
    _imports(); proj = load(name); n = len(proj["shots"])
    with Pool(min(WORKERS, n)) as pool: pool.map(render_one, [(name, i, True) for i in range(n)])
    d = os.path.join(pdir(name), "shots")
    sheet = os.path.join(pdir(name), "contact_sheet.png")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-pattern_type", "glob", "-i", f"{d}/still_*.png", "-vf", f"scale=480:270,tile=4x{math.ceil(n / 4)}:padding=6:color=black", "-frames:v", "1", sheet])
    say("contact sheet:", sheet)


def cmd_render(name):
    _imports(); proj = load(name); n = len(proj["shots"])
    with Pool(min(WORKERS, n)) as pool: pool.map(render_one, [(name, i, False) for i in range(n)])
    d = os.path.join(pdir(name), "shots"); lst = os.path.join(d, "list.txt")
    open(lst, "w").write("".join(f"file 'shot_{i:02d}.mp4'\n" for i in range(n)))
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", os.path.join(pdir(name), "video.mp4")], check=True)
    say("video:", os.path.join(pdir(name), "video.mp4"))


# ------------------------------------------------------------------ audio
def _music(total, cues_black):
    """Original soft A-minor loop: bass + pad + pluck, numpy only. Silent under black cards."""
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
        if b % 2 == 1:
            for f in ch: y[s0:s0 + L] += .05 * np.sin(2 * np.pi * f * 2 * tt) * np.exp(-tt * 9)
    for (a, b_) in cues_black:  # silence on black cards
        y[int(a * SR): int(b_ * SR)] *= np.linspace(1, 0, max(1, int(b_ * SR) - int(a * SR))) ** 2
    return y


def cmd_audio(name):
    import soundfile as sf, scipy.signal as ss
    proj = load(name); TL = timeline(name, proj); A = os.path.join(pdir(name), "audio")
    total = TL[-1]["s1"] + .6; n = int(total * SR); voice = np.zeros(n); black = []
    for sh in TL:
        if sh["spec"]["kind"] == "card": black.append((sh["s0"], sh["s1"]))
        for (key, who, text, t0, t1) in sh["cues"]:
            p = os.path.join(A, key + ".wav")
            if not os.path.exists(p): continue
            s, sr = sf.read(p); s = s.mean(1) if s.ndim > 1 else s
            s = ss.resample_poly(s, SR, sr); i0 = int(t0 * SR); voice[i0:i0 + len(s)] += s[:n - i0]
    sos = ss.butter(2, 72, "hp", fs=SR, output="sos"); voice = ss.sosfilt(sos, voice)
    env = np.convolve(np.abs(voice), np.ones(int(.05 * SR)) / int(.05 * SR), "same"); env = np.minimum(1, env / (env.max() + 1e-9) * 6)
    duck = 1 - .6 * np.convolve(env, np.ones(int(.25 * SR)) / int(.25 * SR), "same")
    mus = _music(total, black) * .36 * duck
    mix = np.tanh((voice * 1.0 + mus) * 1.1)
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
    elif cmd == "render": cmd_render(nm)
    elif cmd == "audio": cmd_audio(nm)
    elif cmd == "all": cmd_tts(nm); cmd_render(nm); cmd_audio(nm)
    else: print(__doc__); sys.exit(1)
