#!/usr/bin/env python3
"""Local helper for the Videomaker Auto extension. Listens on 127.0.0.1:18765 only.
Only the extension (Origin chrome-extension://...) or plain local tools (no Origin) may call it;
web pages are refused, because this server runs renders and approved scene code.

  GET  /ping
  POST /job                      {id, fmt, project}      validate + save project.json
  GET  /job/<id>                 status, log tail, which outputs exist
  POST /job/<id>/run             {step: tts|stills|pilot|render|audio}   (one step at a time)
  POST /job/<id>/scene           {code}  save assistant-written scene as PENDING (not executed)
  GET  /job/<id>/scene           pending code (for the review gate)
  POST /job/<id>/scene/approve   user approved -> becomes scenes.py
  GET  /job/<id>/file/<name>     contact_sheet.png | pilot.mp4 | final.mp4 (Range supported)
"""
import ast, json, os, re, shutil, subprocess, sys, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from validate import validate  # noqa: E402

ROOT = os.environ.get("VIDEOMAKER_PROJECTS", os.path.expanduser("~/videomaker_projects"))
PORT = int(os.environ.get("VIDEOMAKER_PORT", "18765"))
FILES = {"contact_sheet.png": "image/png", "pilot.mp4": "video/mp4", "final.mp4": "video/mp4", "video.mp4": "video/mp4"}
STEPS = {"tts", "stills", "pilot", "render", "render-fresh", "audio"}
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
# Static screen for assistant-written scene code. Not a sandbox: the user still reviews the code before approving.
BAD_CODE = re.compile(r"\b(import|open|exec|eval|compile|globals|locals|getattr|setattr|delattr|input|breakpoint|"
                      r"os|sys|subprocess|socket|shutil|pathlib|ctypes|urllib|requests)\b|__")
BAD_NAMES = set(BAD_CODE.pattern.split("(")[1].split(")")[0].split("|"))


def bad_code(tree):
    """Screen the syntax tree (names, imports, dunder attributes), so words inside comments/strings are fine."""
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)): return "import"
        if isinstance(n, ast.Name) and (n.id in BAD_NAMES or n.id.startswith("__")): return n.id
        if isinstance(n, ast.Attribute) and n.attr.startswith("__"): return n.attr
        if isinstance(n, (ast.Global, ast.Nonlocal)): return "global"
    return None


RUN = {}   # id -> {"step", "proc", "t0"}
LOCK = threading.Lock()


def jdir(i): return os.path.join(ROOT, i)


def read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except Exception: return default


def status(i):
    d = jdir(i); r = RUN.get(i); running = bool(r and r["proc"].poll() is None)
    log = ""
    try:
        with open(os.path.join(d, "job.log"), encoding="utf-8", errors="replace") as f: log = f.read()[-3000:]
    except Exception: pass
    meta = read_json(os.path.join(d, "meta.json"), {})
    shots_done = len([x for x in os.listdir(os.path.join(d, "shots"))
                      if re.fullmatch(r"shot_\d+\.mp4", x)]) if os.path.isdir(os.path.join(d, "shots")) else 0
    return {"id": i, "meta": meta, "running": running,
            "step": r["step"] if r else None, "exit": (r["proc"].poll() if r and not running else None),
            "log": log, "shots_total": meta.get("shots", 0), "shots_done": shots_done,
            "has": {"tts": os.path.exists(os.path.join(d, "audio", "lines.json")),
                    "stills": os.path.exists(os.path.join(d, "contact_sheet.png")),
                    "pilot": os.path.exists(os.path.join(d, "pilot.mp4")),
                    "render": os.path.exists(os.path.join(d, "video.mp4")),
                    "audio": os.path.exists(os.path.join(d, "final.mp4"))},
            "scene_pending": os.path.exists(os.path.join(d, "scenes.pending.py")),
            "scene_approved": bool(approved_sets(i))}


def clean_code(code):
    """Server-side repair of text damaged by a chat page: invisible/private-use chars, #BEGIN/#END lines, smart quotes."""
    code = code.replace("\u00a0", " ").replace("\r", "")
    code = re.sub(r"[\u200b-\u200f\u2028\u2029\ufeff\ue000-\uf8ff\ufffd]", "", code)
    code = re.sub(r"^[ \t]*#\s*(BEGIN|END)[ \t]*$", "", code, flags=re.M)
    code = code.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    return code.strip("\n") + "\n"


def scene_names(code):
    """Names in a module-level SCENES = {...} assignment, without executing code."""
    try: tree = ast.parse(code)
    except SyntaxError: return ()
    out = []
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SCENES" for t in n.targets) and isinstance(n.value, ast.Dict):
            out += [k.value for k in n.value.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
    return tuple(out)


def approved_sets(i):
    d = os.path.join(jdir(i), "scenes")
    paths = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".py")] if os.path.isdir(d) else []
    old = os.path.join(jdir(i), "scenes.py")           # legacy merged file
    if os.path.exists(old): paths.insert(0, old)
    names = []
    for p in paths:
        try: names += scene_names(open(p, encoding="utf-8").read())
        except OSError: pass
    return tuple(names)


class H(BaseHTTPRequestHandler):
    server_version = "videomaker/1"

    def log_message(self, *a): pass

    # ---- helpers
    def origin_ok(self):
        o = self.headers.get("Origin")
        return o is None or o.startswith("chrome-extension://")

    def send(self, code, obj=None, ctype="application/json", raw=None, extra=None):
        body = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        o = self.headers.get("Origin")
        if o: self.send_header("Access-Control-Allow-Origin", o)
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 5_000_000: raise ValueError("body too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_OPTIONS(self):
        if not self.origin_ok(): return self.send(403, {"error": "forbidden origin"})
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin", ""))
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type"); self.end_headers()

    # ---- routes
    def do_GET(self):
        if not self.origin_ok(): return self.send(403, {"error": "forbidden origin"})
        p = self.path.split("?")[0].strip("/").split("/")
        if p == [""]:
            page = ("<!doctype html><meta charset=utf-8><title>Videomaker server</title>"
                    "<body style='font:18px/1.6 system-ui;max-width:640px;margin:60px auto;padding:0 20px'>"
                    "<h2>&#9989; เซิร์ฟเวอร์ทำงานอยู่แล้ว</h2>"
                    "<p>หน้านี้ไม่มีอะไรให้กด ให้ใช้งานผ่านส่วนขยาย Chrome:</p><ol>"
                    "<li>เปิด <code>chrome://extensions</code> แล้วเปิด <b>Developer mode</b> (มุมขวาบน)</li>"
                    "<li>กด <b>Load unpacked</b> แล้วเลือกโฟลเดอร์ <code>videomaker/extension</code></li>"
                    "<li>กดไอคอน Videomaker Auto ที่แถบเครื่องมือ (รูปจิ๊กซอว์ &rarr; ปักหมุด)</li></ol>"
                    "<p>เปิดหน้าต่าง Terminal ทิ้งไว้ตลอดที่ใช้งาน</p>")
            return self.send(200, ctype="text/html; charset=utf-8", raw=page.encode())
        if p == ["ping"]: return self.send(200, {"ok": True, "root": ROOT})
        if len(p) >= 2 and p[0] == "job" and ID_RE.match(p[1]):
            i = p[1]
            if not os.path.isdir(jdir(i)): return self.send(404, {"error": "no such job"})
            if len(p) == 2: return self.send(200, status(i))
            if p[2] == "scene":
                f = os.path.join(jdir(i), "scenes.pending.py")
                return self.send(200, {"code": open(f, encoding="utf-8").read() if os.path.exists(f) else ""})
            if p[2] == "file" and len(p) == 4 and p[3] in FILES: return self.file(os.path.join(jdir(i), p[3]), FILES[p[3]])
        self.send(404, {"error": "not found"})

    def file(self, path, ctype):
        if not os.path.exists(path): return self.send(404, {"error": "file not ready"})
        size = os.path.getsize(path); rng = self.headers.get("Range"); start, end = 0, size - 1
        m = re.match(r"bytes=(\d*)-(\d*)", rng or "")
        if m:
            if m.group(1): start = int(m.group(1))
            if m.group(2): end = min(int(m.group(2)), size - 1)
            if not m.group(1) and m.group(2): start = max(size - int(m.group(2)), 0); end = size - 1
        with open(path, "rb") as f:
            f.seek(start); data = f.read(end - start + 1)
        extra = {"Accept-Ranges": "bytes"}
        if m: extra["Content-Range"] = f"bytes {start}-{end}/{size}"
        self.send(206 if m else 200, ctype=ctype, raw=data, extra=extra)

    def do_POST(self):
        if not self.origin_ok(): return self.send(403, {"error": "forbidden origin"})
        try: data = self.body()
        except Exception as e: return self.send(400, {"error": str(e)})
        p = self.path.split("?")[0].strip("/").split("/")
        if p == ["job"]:
            i = str(data.get("id", ""))
            if not ID_RE.match(i): return self.send(400, {"error": "bad id"})
            os.makedirs(jdir(i), exist_ok=True)
            r = validate(data.get("project"), data.get("fmt"), approved_sets(i))
            if not r["ok"]: return self.send(422, r)
            for stale in ("audio", "shots"):   # new script -> old voices/shots no longer match
                shutil.rmtree(os.path.join(jdir(i), stale), ignore_errors=True)
            with open(os.path.join(jdir(i), "project.json"), "w", encoding="utf-8") as f:
                json.dump(data["project"], f, indent=2, ensure_ascii=False)
            with open(os.path.join(jdir(i), "meta.json"), "w", encoding="utf-8") as f:
                json.dump({"fmt": data.get("fmt"), "title": data["project"].get("title", ""),
                           "shots": r["stats"]["shots"], "words": r["stats"]["words"]}, f)
            # stale outputs from an earlier version of the script
            for old in ("contact_sheet.png", "pilot.mp4", "video.mp4", "final.mp4"):
                try: os.remove(os.path.join(jdir(i), old))
                except OSError: pass
            return self.send(200, r)
        if len(p) >= 3 and p[0] == "job" and ID_RE.match(p[1]) and os.path.isdir(jdir(p[1])):
            i = p[1]
            if p[2] == "run":
                step = data.get("step")
                if step not in STEPS: return self.send(400, {"error": "bad step"})
                with LOCK:
                    r = RUN.get(i)
                    if r and r["proc"].poll() is None: return self.send(409, {"error": "a step is already running"})
                    logf = open(os.path.join(jdir(i), "job.log"), "w", encoding="utf-8")
                    py = os.environ.get("VIDEOMAKER_PY", sys.executable)
                    proc = subprocess.Popen([py, os.path.join(HERE, "make.py"), step, jdir(i)], cwd=HERE,
                                            stdout=logf, stderr=subprocess.STDOUT,
                                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                    RUN[i] = {"step": step, "proc": proc, "t0": time.time()}
                return self.send(200, {"started": step})
            if p[2] == "scene" and len(p) == 3:
                code = clean_code(str(data.get("code", "")))
                if "SCENES" not in code: return self.send(422, {"error": "code must define SCENES = {...}"})
                try: tree = ast.parse(code)   # syntax only, never executed here
                except SyntaxError as e: return self.send(422, {"error": f"not valid Python (line {e.lineno}): {e.msg}"})
                if not scene_names(code): return self.send(422, {"error": "SCENES must be a module-level dict literal {\"name\": function}; use @0 SCENES outside the function"})
                bad = bad_code(tree)
                if bad: return self.send(422, {"error": f"scene code may only draw; forbidden: {bad}"})
                with open(os.path.join(jdir(i), "scenes.pending.py"), "w", encoding="utf-8") as f: f.write(code)
                return self.send(200, {"pending": True})
            if p[2:] == ["scene", "approve"]:
                src = os.path.join(jdir(i), "scenes.pending.py")
                if not os.path.exists(src): return self.send(404, {"error": "nothing pending"})
                code = open(src, encoding="utf-8").read(); names = scene_names(code)
                if not names: return self.send(422, {"error": "no scene names found"})
                os.makedirs(os.path.join(jdir(i), "scenes"), exist_ok=True)   # one file per scene: a bad one can't break the others
                with open(os.path.join(jdir(i), "scenes", names[0] + ".py"), "w", encoding="utf-8") as f: f.write(code)
                os.remove(src); return self.send(200, {"approved": True, "names": names})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    os.makedirs(ROOT, exist_ok=True)
    print(f"videomaker server on http://127.0.0.1:{PORT}  (projects: {ROOT})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
