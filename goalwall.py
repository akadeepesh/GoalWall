"""GoalWall core: reads goals.txt, draws the wallpaper, sets it, and watches for saves."""

import ctypes
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

IS_WIN = sys.platform == "win32"

# ───────────────────────────── paths ─────────────────────────────
if getattr(sys, "frozen", False):
    ASSETS = os.path.join(sys._MEIPASS, "assets")
else:
    ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "GoalWall") if IS_WIN \
    else os.path.join(os.path.expanduser("~"), ".goalwall")
GOALS_FILE = os.path.join(DATA_DIR, "goals.txt")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
OUT_DIR = os.path.join(DATA_DIR, "out")
LOG_FILE = os.path.join(DATA_DIR, "goalwall.log")
BG_BASENAME = "background"          # background.png / .jpg / ... inside DATA_DIR

FONT_TITLE = os.path.join(ASSETS, "fonts", "BebasNeue-Regular.ttf")
FONT_ITEM = os.path.join(ASSETS, "fonts", "Inter-Medium.otf")
FONT_META = os.path.join(ASSETS, "fonts", "Inter-SemiBold.otf")

# ───────────────────────────── look ──────────────────────────────
AREA_NEAR, AREA_FAR = 0.075, 0.46     # text column, as fractions of width from the chosen edge
AREA_TOP, AREA_BOTTOM = 0.10, 0.90
VERTICAL_ALIGN = 0.45
SIZE_TITLE, SIZE_SECTION, SIZE_ITEM, SIZE_NUM, SIZE_META = 104, 26, 31, 40, 15
GAP_ITEM, LINE_SPACING, MIN_SCALE = 30, 1.28, 0.40
C_TEXT, C_RED, C_DONE, C_META, C_FOOT = (236, 228, 225), (232, 34, 40), (110, 92, 90), (176, 120, 116), (90, 70, 68)

DEFAULT_GOALS = """# 2027
// Write one aim per line, then save (Ctrl+S). Your wallpaper updates by itself.
//
//   # Title           the first line starting with # is the big title
//   ## Label          a small section label
//   x My aim          an x at the start marks it done
//   My aim @ 2027-12-31   shows a days-left countdown
//   // anything       lines starting with // are hidden
//
// Open this file any time: Ctrl+Alt+G, the tray icon, or search "Edit my aims".

Read 24 books @ 2027-12-31
Learn something new every month
Travel somewhere I've never been
"""

DEFAULT_CONFIG = {"text_side": "auto", "hotkey": True, "original_wallpaper": None}


def log(msg):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 200_000:
            os.remove(LOG_FILE)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except OSError:
        pass


def load_config():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULT_CONFIG)


def save_config(cfg):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def ensure_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(GOALS_FILE):
        with open(GOALS_FILE, "w", encoding="utf-8") as f:
            f.write(DEFAULT_GOALS)
    cfg = load_config()
    if not os.path.exists(CONFIG_FILE):
        cfg["original_wallpaper"] = current_wallpaper()   # so uninstall can put it back
        save_config(cfg)
    return cfg


def background_path():
    for name in sorted(os.listdir(DATA_DIR)) if os.path.isdir(DATA_DIR) else []:
        if name.lower().startswith(BG_BASENAME + "."):
            return os.path.join(DATA_DIR, name)
    return None


def set_background(src):
    """Copy a user-chosen image in as the background."""
    old = background_path()
    ext = os.path.splitext(src)[1].lower() or ".png"
    Image.open(src).verify()                           # refuse non-images early
    tmp = os.path.join(DATA_DIR, "incoming" + ext)
    shutil.copyfile(src, tmp)
    if old:
        os.remove(old)
    os.replace(tmp, os.path.join(DATA_DIR, BG_BASENAME + ext))


# ───────────────────────────── parsing ───────────────────────────
DATE_RE = re.compile(r"\s*@\s*(\d{4}-\d{2}-\d{2})\s*$")
DONE_RE = re.compile(r"^(?:\[x\]|x)\s+", re.I)


def parse(text):
    title, rows = None, []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("##"):
            rows.append({"kind": "section", "text": line.lstrip("#").strip()})
            continue
        if line.startswith("#"):
            title = title or line.lstrip("#").strip()
            continue
        done = bool(DONE_RE.match(line))
        line = DONE_RE.sub("", line)
        due, m = None, DATE_RE.search(line)
        if m:
            try:
                due = dt.date.fromisoformat(m.group(1))
                line = line[: m.start()].rstrip()
            except ValueError:
                pass
        line = line.lstrip("-*• ").strip()
        if line:
            rows.append({"kind": "goal", "text": line, "done": done, "due": due})
    return title, rows


def days_label(due, today):
    d = (due - today).days
    if d > 1: return f"{d} DAYS LEFT"
    if d == 1: return "1 DAY LEFT"
    if d == 0: return "DUE TODAY"
    return f"{-d} DAY{'S' if d < -1 else ''} OVERDUE"


# ───────────────────────────── fonts ─────────────────────────────
WIN_FALLBACK = {FONT_TITLE: ["bahnschrift.ttf", "impact.ttf"], FONT_ITEM: ["seguisb.ttf", "segoeui.ttf"],
                FONT_META: ["seguisb.ttf", "segoeuib.ttf"]}
_fonts = {}


def font(path, size):
    size = max(6, int(round(size)))
    if (path, size) not in _fonts:
        f = None
        for c in [path] + [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", n) for n in WIN_FALLBACK.get(path, [])]:
            try:
                f = ImageFont.truetype(c, size); break
            except OSError:
                continue
        _fonts[(path, size)] = f or ImageFont.load_default(size)
    return _fonts[(path, size)]


def tracked_width(text, f, tr):
    return sum(f.getlength(c) for c in text) + tr * max(0, len(text) - 1)


def draw_tracked(d, xy, text, f, fill, tr):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += f.getlength(ch) + tr


def wrap(text, f, max_w):
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if f.getlength(trial) <= max_w:
            cur = trial; continue
        if cur:
            lines.append(cur)
        while f.getlength(w) > max_w and len(w) > 1:
            i = len(w)
            while i > 1 and f.getlength(w[:i] + "-") > max_w:
                i -= 1
            lines.append(w[:i] + "-"); w = w[i:]
        cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


# ───────────────────────────── layout ────────────────────────────
def layout(title, rows, W, H, s, today):
    k = (H / 1080) * s
    area_w = (AREA_FAR - AREA_NEAR) * W
    f_title, f_sec = font(FONT_TITLE, SIZE_TITLE * k), font(FONT_TITLE, SIZE_SECTION * k)
    f_item, f_num = font(FONT_ITEM, SIZE_ITEM * k), font(FONT_TITLE, SIZE_NUM * k)
    f_meta = font(FONT_META, max(SIZE_META * k, 11.5 * H / 1080))
    ops, y = [], 0.0
    if title:
        tr = 0.03 * f_title.size
        tw = tracked_width(title.upper(), f_title, tr)
        if tw > area_w:
            f_title = font(FONT_TITLE, f_title.size * area_w / tw); tr = 0.03 * f_title.size
        asc, desc = f_title.getmetrics()
        y += asc
        ops.append(("title", 0, y, title.upper(), f_title, tr))
        y += desc * 0.4 + 18 * k
        ops.append(("rule", 0, y, 64 * k, max(2, 4 * k)))
        y += 52 * k
    num_w = f_num.getlength("00") + 22 * k
    asc, desc = f_item.getmetrics()
    line_h = f_item.size * LINE_SPACING
    n, first = 0, True
    for r in rows:
        if r["kind"] == "section":
            if not first: y += 22 * k
            sa, sd = f_sec.getmetrics()
            y += sa
            ops.append(("section", 0, y, r["text"].upper(), f_sec, 0.18 * f_sec.size))
            y += sd + 16 * k; first = False
            continue
        n += 1
        lines = wrap(r["text"], f_item, area_w - num_w)
        base = y + asc
        ops.append(("num", 0, base, f"{n:02d}", f_num, r["done"]))
        for i, ln in enumerate(lines):
            ops.append(("line", num_w, base + i * line_h, ln, f_item, r["done"]))
        y = base + (len(lines) - 1) * line_h + desc
        if r["due"] and not r["done"]:
            ma, md = f_meta.getmetrics()
            y += 9 * k + ma
            ops.append(("meta", num_w, y, days_label(r["due"], today), f_meta, 0.12 * f_meta.size))
            y += md
        y += GAP_ITEM * k; first = False
    if rows:
        y -= GAP_ITEM * k
    return ops, y


def fit(title, rows, W, H, today):
    avail = (AREA_BOTTOM - AREA_TOP) * H
    ops, h = layout(title, rows, W, H, 1.0, today)
    if h <= avail:
        return ops, h
    lo, hi = MIN_SCALE, 1.0
    for _ in range(14):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if layout(title, rows, W, H, mid, today)[1] <= avail else (lo, mid)
    return layout(title, rows, W, H, lo, today)


# ───────────────────────────── render ────────────────────────────
def default_background(W, H):
    """Plain dark background with a soft red glow on the right, used until the user picks one."""
    img = Image.new("RGB", (W, H), (6, 5, 6))
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse([W * 0.55, H * 0.05, W * 1.25, H * 1.05], fill=120)
    glow = glow.filter(ImageFilter.GaussianBlur(H / 5))
    return Image.composite(Image.new("RGB", (W, H), (120, 10, 16)), img, glow)


def cover(img, W, H, side):
    r = max(W / img.width, H / img.height)
    img = img.resize((max(W, round(img.width * r)), max(H, round(img.height * r))), Image.LANCZOS)
    left = img.width - W if side == "left" else 0      # keep the busy side in frame
    top = (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))


def quieter_side(img):
    """'left' or 'right': whichever half has less going on (detail + brightness)."""
    small = img.convert("L").resize((160, 90))
    edges = small.filter(ImageFilter.FIND_EDGES)
    score = []
    for box in [(0, 0, 80, 90), (80, 0, 160, 90)]:
        score.append(ImageStat.Stat(edges.crop(box)).mean[0] * 2 + ImageStat.Stat(small.crop(box)).mean[0])
    return "left" if score[0] <= score[1] else "right"


def render(W, H, text, today=None, bg_path=None, side="auto"):
    today = today or dt.date.today()
    if bg_path and os.path.exists(bg_path):
        bg = Image.open(bg_path).convert("RGB")
    else:
        bg = default_background(W, H)
    if side == "auto":
        side = quieter_side(bg)
    img = cover(bg, W, H, side).convert("RGBA")

    title, rows = parse(text)
    ops, h = fit(title, rows, W, H, today)
    x0 = (AREA_NEAR if side == "left" else 1 - AREA_FAR) * W
    avail = (AREA_BOTTOM - AREA_TOP) * H
    y0 = AREA_TOP * H + max(0, avail - h) * VERTICAL_ALIGN

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for op in ops:
        kind, dx, dy = op[0], x0 + op[1], y0 + op[2]
        if kind == "title":
            draw_tracked(d, (dx, dy), op[3], op[4], C_TEXT, op[5])
            draw_tracked(ImageDraw.Draw(glow), (dx, dy), op[3], op[4], C_RED + (150,), op[5])
        elif kind == "rule":
            d.rectangle([dx, dy, dx + op[3], dy + op[4]], fill=C_RED)
        elif kind == "section":
            draw_tracked(d, (dx, dy), op[3], op[4], C_RED, op[5])
        elif kind == "num":
            d.text((dx, dy), op[3], font=op[4], fill=C_DONE if op[5] else C_RED, anchor="ls")
        elif kind == "line":
            t, f, done = op[3], op[4], op[5]
            d.text((dx, dy), t, font=f, fill=C_DONE if done else C_TEXT, anchor="ls")
            if done and t:
                yy = dy - f.size * 0.32
                d.line([dx, yy, dx + f.getlength(t), yy], fill=C_DONE, width=max(1, f.size // 14))
        elif kind == "meta":
            draw_tracked(d, (dx, dy), op[3], op[4], C_META, op[5])
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(H / 70)))
    img.alpha_composite(layer)
    return img.convert("RGB")


# ───────────────────────────── windows ───────────────────────────
_dpi_done = False


def screen_size():
    global _dpi_done
    if IS_WIN:
        if not _dpi_done:
            try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try: ctypes.windll.user32.SetProcessDPIAware()
                except Exception: pass
            _dpi_done = True
        u = ctypes.windll.user32
        return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    return 1920, 1080


def current_wallpaper():
    if not IS_WIN:
        return None
    buf = ctypes.create_unicode_buffer(520)
    ctypes.windll.user32.SystemParametersInfoW(0x0073, 520, buf, 0)   # SPI_GETDESKWALLPAPER
    path = buf.value
    return path if path and OUT_DIR.lower() not in path.lower() else None


def set_wallpaper(path):
    if not IS_WIN:
        print("(not Windows: wallpaper not changed)", path); return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "WallpaperStyle", 0, winreg.REG_SZ, "10")
        winreg.SetValueEx(k, "TileWallpaper", 0, winreg.REG_SZ, "0")
    if not ctypes.windll.user32.SystemParametersInfoW(20, 0, path, 3):
        raise ctypes.WinError()


def restore_wallpaper():
    orig = load_config().get("original_wallpaper")
    if orig and os.path.exists(orig):
        set_wallpaper(orig)


# ───────────────────────────── update / watch ────────────────────
_lock = threading.Lock()
_last = None


def update(force=False):
    global _last
    with _lock:
        cfg = ensure_data()
        text = ""
        for _ in range(5):
            try:
                with open(GOALS_FILE, encoding="utf-8-sig") as f:
                    text = f.read()
                break
            except OSError:
                time.sleep(0.2)
        bg = background_path()
        W, H = screen_size()
        sig = f"{text}|{dt.date.today()}|{W}x{H}|{bg}|{bg and os.path.getmtime(bg)}|{cfg['text_side']}"
        h = hashlib.sha1(sig.encode()).hexdigest()
        if h == _last and not force:
            return
        _last = h
        os.makedirs(OUT_DIR, exist_ok=True)
        a, b = os.path.join(OUT_DIR, "wallpaper_a.png"), os.path.join(OUT_DIR, "wallpaper_b.png")
        out, other = (b, a) if os.path.exists(a) else (a, b)
        render(W, H, text, bg_path=bg, side=cfg["text_side"]).save(out)
        set_wallpaper(out)
        try: os.remove(other)
        except OSError: pass
        log(f"wallpaper updated ({W}x{H})")


def _safe_update():
    try:
        update()
    except Exception:
        log(traceback.format_exc())


def watch(stop=None):
    """Re-render when anything in DATA_DIR changes (goals or background), and when the date changes."""
    ensure_data()
    _safe_update()
    day = dt.date.today()
    snapshot = lambda: {n: os.path.getmtime(os.path.join(DATA_DIR, n)) for n in os.listdir(DATA_DIR)
                        if n == "goals.txt" or n.startswith(BG_BASENAME + ".")}
    last = snapshot()
    if not IS_WIN:
        while not (stop and stop.is_set()):
            time.sleep(2)
            if snapshot() != last or dt.date.today() != day:
                last, day = snapshot(), dt.date.today(); time.sleep(0.3); _safe_update()
        return
    k32 = ctypes.windll.kernel32
    k32.FindFirstChangeNotificationW.restype = ctypes.c_void_p
    k32.FindNextChangeNotification.argtypes = [ctypes.c_void_p]
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    handle = k32.FindFirstChangeNotificationW(DATA_DIR, False, 0x1 | 0x10)  # file name | last write
    if handle in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError()
    while not (stop and stop.is_set()):
        # sleeps inside Windows: no CPU until a file changes (or an hour passes, for the date)
        if k32.WaitForSingleObject(handle, 60 * 60 * 1000) == 0:
            k32.FindNextChangeNotification(handle)
            time.sleep(0.3)
            try:
                now = snapshot()
            except OSError:
                continue
            if now != last:
                last = now; _safe_update()
        if dt.date.today() != day:
            day = dt.date.today(); _safe_update()
