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
WORKERS = int(os.environ.get("VIDEOMAKER_WORKERS", "5"))

# Kokoro v1_0 speaker ids
VOICES = {"narrator": 16, "george": 26, "puck": 18, "fenrir": 14, "lewis": 27, "fable": 25, "michael": 16}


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
