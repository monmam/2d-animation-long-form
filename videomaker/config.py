"""Paths and global settings. Edit config.yaml (optional) to override."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")
W, H, FPS = 1920, 1080, 30
SR = 48000


def _default_models():
    if os.name == "nt":
        return r"C:\videomaker\models"
    return os.path.join(os.path.expanduser("~"), "videomaker_models")


MODELS = os.environ.get("VIDEOMAKER_MODELS", _default_models())
KOKORO = os.path.join(MODELS, "kokoro-multi-lang-v1_0")
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")


def render_memory():
    """Return total and currently available physical memory in bytes, when known."""
    if os.name == "nt":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                        ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                        ("other", ctypes.c_uint64 * 5)]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.total, status.available
    elif sys.platform == "linux":
        try:
            with open("/proc/meminfo", encoding="ascii") as info:
                memory = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in info}
            return memory["MemTotal"], memory["MemAvailable"]
        except (OSError, ValueError, KeyError, IndexError):
            pass
    elif sys.platform == "darwin":
        import subprocess

        try:
            total = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"], timeout=2))
            return total, None
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return None, None


def render_workers(pending):
    cpu = (getattr(os, "process_cpu_count", os.cpu_count)() or 1)
    if hasattr(os, "sched_getaffinity"):
        cpu = min(cpu, len(os.sched_getaffinity(0)))
    total, available = render_memory()
    gib = 1024 ** 3
    # Budget 512 MiB per Full HD worker, leaving at least 1 GiB for other apps.
    budget = available if available is not None else (total // 2 if total else 3 * gib)
    memory_workers = max(1, (budget - gib) // (gib // 2))
    override = os.environ.get("VIDEOMAKER_WORKERS")
    workers = min(pending, max(1, int(override)) if override else max(1, cpu // 2), memory_workers)
    ram = f"{total / gib:.1f} GiB" if total else "ไม่ทราบ"
    free = f" · ว่าง {available / gib:.1f} GiB" if available is not None else ""
    say(f"เครื่องนี้ · CPU {cpu} เธรด · RAM {ram}{free} · วาดพร้อมกัน {workers} ช็อต")
    return workers

# Kokoro v1_0 speaker ids
VOICES = {"narrator": 16, "george": 26, "puck": 18, "fenrir": 14, "lewis": 27, "fable": 25, "michael": 16}
FEMALE_VOICES = {"heart": 3, "sarah": 9, "emma": 21}
VOICES.update(FEMALE_VOICES)


def speaker_id(proj, who):
    voice = (proj.get("voices") or {}).get(who, who)
    sid = voice if type(voice) is int else VOICES.get(voice, VOICES["narrator"])
    cast = (proj.get("cast") or {}).get(who, {})
    if who != proj.get("narrator", "narrator") and (cast.get("look") == "LADY" or cast.get("voice_profile") == "female"):
        if sid not in {*range(11), *range(20, 24)}:
            return FEMALE_VOICES["heart"]
    return sid


def is_ascii(p):
    try:
        p.encode("ascii"); return True
    except UnicodeEncodeError:
        return False


def say(*a):
    s = " ".join(str(x) for x in a)
    try:
        print(s, flush=True)
    except UnicodeEncodeError:
        print(s.encode("ascii", "replace").decode(), flush=True)
