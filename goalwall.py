"""
GoalWall - turns goals.txt into your desktop wallpaper.

    python goalwall.py              render once and set as wallpaper
    python goalwall.py --watch      render, then re-render whenever goals.txt is saved
    python goalwall.py --install    run --watch silently at every login (and start it now)
    python goalwall.py --uninstall  remove it from login and stop it
    python goalwall.py --preview x.png   render to a file only (no wallpaper change)

Idle cost in --watch mode: the process sleeps inside the OS (WaitForSingleObject on a
directory-change handle), so it uses 0% CPU and ~25 MB RAM until you save the file.
Only dependency: Pillow  (pip install pillow)
"""

import ctypes
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
import time
import traceback

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ───────────────────────────── settings ─────────────────────────────
HERE = os.path.dirname(os.path.abspath(__file__))
GOALS_FILE = os.path.join(HERE, "goals.txt")
BACKGROUND = os.path.join(HERE, "background.png")
OUT_DIR = os.path.join(HERE, "out")
LOG_FILE = os.path.join(HERE, "goalwall.log")

FONT_TITLE = os.path.join(HERE, "fonts", "BebasNeue-Regular.ttf")   # title, numbers, labels
FONT_ITEM = os.path.join(HERE, "fonts", "Inter-Medium.otf")        # goal text
FONT_META = os.path.join(HERE, "fonts", "Inter-SemiBold.otf")      # "23 days left"

# Text area as fractions of the screen. Your face starts at ~55% width, so stop at 46%.
AREA_LEFT, AREA_RIGHT = 0.075, 0.46
AREA_TOP, AREA_BOTTOM = 0.10, 0.90
VERTICAL_ALIGN = 0.45          # 0 = top, 0.5 = centred, 1 = bottom

# Sizes in px at 1080p (scaled to your real resolution, then shrunk to fit if needed)
SIZE_TITLE, SIZE_SECTION, SIZE_ITEM, SIZE_NUM, SIZE_META = 104, 26, 31, 40, 15
GAP_ITEM, LINE_SPACING = 30, 1.28
MIN_SCALE = 0.40               # never shrink below 40% (then it just clips at the bottom)

C_TEXT = (236, 228, 225)
C_RED = (232, 34, 40)
C_DONE = (110, 92, 90)
C_META = (176, 120, 116)
C_FOOT = (90, 70, 68)
TITLE_GLOW = True
SHOW_UPDATED = True            # tiny "updated 9 Dec" line at the bottom

DEFAULT_GOALS = """# AIMS
// One goal per line. Save the file and the wallpaper updates.
// "# Title"   first line with # becomes the big title
// "## Label"  a small section label
// "x Goal"    marks a goal done (dimmed + struck through)
// "Goal @ 2026-12-31"  adds a days-left counter
// Lines starting with // are ignored.

Make ContextZip reach 10k people @ 2026-12-31
Sell 100 copies of Siyahi @ 2027-12-31
"""
# ────────────────────────────────────────────────────────────────────

IS_WIN = sys.platform == "win32"


def log(msg):
    try:
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 200_000:
            os.remove(LOG_FILE)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except OSError:
        pass


# ───────────────────────────── parsing ──────────────────────────────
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
            if title is None:
                title = line.lstrip("#").strip()
            continue
        done = bool(DONE_RE.match(line))
        line = DONE_RE.sub("", line)
        due = None
        m = DATE_RE.search(line)
        if m:
            try:
                due = dt.date.fromisoformat(m.group(1))
                line = line[: m.start()].rstrip()
            except ValueError:
                pass
        line = line.lstrip("-*• ").strip()          # tolerate "- goal" bullets
        if line:
            rows.append({"kind": "goal", "text": line, "done": done, "due": due})
    return title, rows


def days_label(due, today):
    d = (due - today).days
    if d > 1:
        return f"{d} DAYS LEFT"
    if d == 1:
        return "1 DAY LEFT"
    if d == 0:
        return "DUE TODAY"
    return f"{-d} DAY{'S' if d < -1 else ''} OVERDUE"


# ───────────────────────────── fonts ────────────────────────────────
WIN_FALLBACK = {
    FONT_TITLE: ["bahnschrift.ttf", "impact.ttf", "segoeuib.ttf"],
    FONT_ITEM: ["seguisb.ttf", "segoeui.ttf", "arial.ttf"],
    FONT_META: ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],
}
_font_cache = {}


def font(path, size):
    size = max(6, int(round(size)))
    key = (path, size)
    if key in _font_cache:
        return _font_cache[key]
    candidates = [path] + [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", n)
                           for n in WIN_FALLBACK.get(path, [])]
    f = None
    for c in candidates:
        try:
            f = ImageFont.truetype(c, size)
            break
        except OSError:
            continue
    if f is None:
        f = ImageFont.load_default(size)
    _font_cache[key] = f
    return f


def tracked_width(text, f, tracking):
    if not text:
        return 0
    return sum(f.getlength(ch) for ch in text) + tracking * (len(text) - 1)


def draw_tracked(draw, xy, text, f, fill, tracking):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += f.getlength(ch) + tracking


def wrap(text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if f.getlength(trial) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        # a single word wider than the column: hard-break it
        while f.getlength(w) > max_w and len(w) > 1:
            i = len(w)
            while i > 1 and f.getlength(w[:i] + "-") > max_w:
                i -= 1
            lines.append(w[:i] + "-")
            w = w[i:]
        cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


# ───────────────────────────── layout ───────────────────────────────
def layout(title, rows, W, H, s, today):
    """Return (ops, total_height) with y measured from the top of the text block."""
    k = (H / 1080) * s
    area_w = (AREA_RIGHT - AREA_LEFT) * W
    f_title, f_sec = font(FONT_TITLE, SIZE_TITLE * k), font(FONT_TITLE, SIZE_SECTION * k)
    f_item, f_num = font(FONT_ITEM, SIZE_ITEM * k), font(FONT_TITLE, SIZE_NUM * k)
    f_meta = font(FONT_META, max(SIZE_META * k, 11.5 * H / 1080))   # stays readable when shrunk

    ops, y = [], 0.0
    if title:
        tr = 0.03 * f_title.size
        asc, desc = f_title.getmetrics()
        # shrink the title on its own if it is wider than the column
        tw = tracked_width(title.upper(), f_title, tr)
        if tw > area_w:
            f_title = font(FONT_TITLE, f_title.size * area_w / tw)
            tr = 0.03 * f_title.size
            asc, desc = f_title.getmetrics()
        y += asc
        ops.append(("title", 0, y, title.upper(), f_title, tr))
        y += desc * 0.4 + 18 * k
        ops.append(("rule", 0, y, 64 * k, max(2, 4 * k)))
        y += 52 * k

    num_w = f_num.getlength("00") + 22 * k
    text_w = area_w - num_w
    asc, desc = f_item.getmetrics()
    line_h = f_item.size * LINE_SPACING
    n = 0
    first = True
    for r in rows:
        if r["kind"] == "section":
            if not first:
                y += 22 * k
            sa, sd = f_sec.getmetrics()
            y += sa
            ops.append(("section", 0, y, r["text"].upper(), f_sec, 0.18 * f_sec.size))
            y += sd + 16 * k
            first = False
            continue
        n += 1
        lines = wrap(r["text"], f_item, text_w)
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
        y += GAP_ITEM * k
        first = False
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
        _, h = layout(title, rows, W, H, mid, today)
        lo, hi = (mid, hi) if h <= avail else (lo, mid)
    return layout(title, rows, W, H, lo, today)


# ───────────────────────────── render ───────────────────────────────
def cover(img, W, H):
    r = max(W / img.width, H / img.height)
    img = img.resize((max(W, round(img.width * r)), max(H, round(img.height * r))), Image.LANCZOS)
    # keep the right edge anchored so the portrait never gets cropped away
    left = img.width - W
    top = (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))


def render(W, H, text, today=None):
    today = today or dt.date.today()
    bg = Image.open(BACKGROUND).convert("RGB") if os.path.exists(BACKGROUND) \
        else Image.new("RGB", (W, H), (0, 0, 0))
    img = cover(bg, W, H).convert("RGBA")

    title, rows = parse(text)
    ops, h = fit(title, rows, W, H, today)
    x0 = AREA_LEFT * W
    avail = (AREA_BOTTOM - AREA_TOP) * H
    y0 = AREA_TOP * H + max(0, avail - h) * VERTICAL_ALIGN

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)) if TITLE_GLOW else None

    for op in ops:
        kind, dx, dy = op[0], x0 + op[1], y0 + op[2]
        if kind == "title":
            _, _, _, t, f, tr = op
            draw_tracked(d, (dx, dy), t, f, C_TEXT, tr)
            if glow is not None:
                draw_tracked(ImageDraw.Draw(glow), (dx, dy), t, f, C_RED + (150,), tr)
        elif kind == "rule":
            _, _, _, w, th = op
            d.rectangle([dx, dy, dx + w, dy + th], fill=C_RED)
        elif kind == "section":
            _, _, _, t, f, tr = op
            draw_tracked(d, (dx, dy), t, f, C_RED, tr)
        elif kind == "num":
            _, _, _, t, f, done = op
            d.text((dx, dy), t, font=f, fill=C_DONE if done else C_RED, anchor="ls")
        elif kind == "line":
            _, _, _, t, f, done = op
            d.text((dx, dy), t, font=f, fill=C_DONE if done else C_TEXT, anchor="ls")
            if done and t:
                yy = dy - f.size * 0.32
                d.line([dx, yy, dx + f.getlength(t), yy], fill=C_DONE, width=max(1, f.size // 14))
        elif kind == "meta":
            _, _, _, t, f, tr = op
            draw_tracked(d, (dx, dy), t, f, C_META, tr)

    if SHOW_UPDATED:
        f = font(FONT_META, 12 * H / 1080)
        draw_tracked(d, (x0, H * 0.955), f"UPDATED {today:%d %b %Y}".upper(), f, C_FOOT, 0.15 * f.size)

    if glow is not None:
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(H / 70)))
    img.alpha_composite(layer)
    return img.convert("RGB")


# ───────────────────────────── windows bits ─────────────────────────
def screen_size():
    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        u = ctypes.windll.user32
        return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    if os.path.exists(BACKGROUND):
        return Image.open(BACKGROUND).size
    return 1920, 1080


def set_wallpaper(path):
    if not IS_WIN:
        print("(not Windows: skipping wallpaper change)", path)
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop", 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "WallpaperStyle", 0, winreg.REG_SZ, "10")   # Fill
        winreg.SetValueEx(k, "TileWallpaper", 0, winreg.REG_SZ, "0")
    SPI_SETDESKWALLPAPER, SPIF_UPDATEINIFILE, SPIF_SENDCHANGE = 20, 1, 2
    ok = ctypes.windll.user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER, 0, path, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)
    if not ok:
        raise ctypes.WinError()


_last_hash = None


def update(force=False):
    """Render and apply. Skips work if goals.txt content and date are unchanged."""
    global _last_hash
    if not os.path.exists(GOALS_FILE):
        with open(GOALS_FILE, "w", encoding="utf-8") as f:
            f.write(DEFAULT_GOALS)
    for _ in range(5):                       # editors sometimes hold the file briefly
        try:
            with open(GOALS_FILE, encoding="utf-8-sig") as f:
                text = f.read()
            break
        except OSError:
            time.sleep(0.2)
    else:
        return
    W, H = screen_size()
    h = hashlib.sha1(f"{text}|{dt.date.today()}|{W}x{H}".encode()).hexdigest()
    if h == _last_hash and not force:
        return
    _last_hash = h
    os.makedirs(OUT_DIR, exist_ok=True)
    # alternate file names: Windows sometimes ignores a "new" wallpaper with the same path
    name = "wallpaper_a.png" if not os.path.exists(os.path.join(OUT_DIR, "wallpaper_a.png")) else "wallpaper_b.png"
    other = "wallpaper_b.png" if name == "wallpaper_a.png" else "wallpaper_a.png"
    out = os.path.join(OUT_DIR, name)
    render(W, H, text).save(out, optimize=True)
    set_wallpaper(out)
    try:
        os.remove(os.path.join(OUT_DIR, other))
    except OSError:
        pass
    log(f"wallpaper updated ({W}x{H})")


def watch():
    update(force=True)
    folder = os.path.dirname(GOALS_FILE)
    last_mtime = os.path.getmtime(GOALS_FILE)
    last_day = dt.date.today()

    if not IS_WIN:                           # fallback for other OSes: cheap 2 s poll
        while True:
            time.sleep(2)
            m = os.path.getmtime(GOALS_FILE)
            if m != last_mtime or dt.date.today() != last_day:
                last_mtime, last_day = m, dt.date.today()
                time.sleep(0.3)
                update()

    k32 = ctypes.windll.kernel32
    k32.FindFirstChangeNotificationW.restype = ctypes.c_void_p
    k32.FindNextChangeNotification.argtypes = [ctypes.c_void_p]
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    FILE_NOTIFY_CHANGE_FILE_NAME, FILE_NOTIFY_CHANGE_LAST_WRITE = 0x1, 0x10
    handle = k32.FindFirstChangeNotificationW(
        folder, False, FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_LAST_WRITE)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError()
    WAIT_OBJECT_0 = 0
    while True:
        # Sleeps in the kernel: zero CPU. Wakes on a change, or hourly to roll the date over.
        r = k32.WaitForSingleObject(handle, 60 * 60 * 1000)
        if r == WAIT_OBJECT_0:
            k32.FindNextChangeNotification(handle)
            time.sleep(0.3)                  # let the editor finish writing
            try:
                m = os.path.getmtime(GOALS_FILE)
            except OSError:
                continue
            if m != last_mtime:
                last_mtime = m
                try:
                    update()
                except Exception:
                    log(traceback.format_exc())
        if dt.date.today() != last_day:      # new day: refresh "days left"
            last_day = dt.date.today()
            try:
                update()
            except Exception:
                log(traceback.format_exc())


def single_instance():
    if IS_WIN:
        ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\GoalWallWatcher")
        if ctypes.windll.kernel32.GetLastError() == 183:    # ERROR_ALREADY_EXISTS
            sys.exit(0)


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pythonw():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.exists(cand) else exe


def install():
    import winreg
    cmd = f'"{pythonw()}" "{os.path.abspath(__file__)}" --watch'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "GoalWall", 0, winreg.REG_SZ, cmd)
    subprocess.Popen(cmd, creationflags=0x00000008 | 0x00000200)  # DETACHED | NEW_GROUP
    print("Installed. GoalWall now runs at login and is running now.")
    print("Edit:", GOALS_FILE)


def uninstall():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "GoalWall")
    except FileNotFoundError:
        pass
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*goalwall.py*--watch*' }"
          " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    print("Uninstalled. Your wallpaper stays as it is.")


def main():
    args = sys.argv[1:]
    try:
        if "--preview" in args:
            i = args.index("--preview")
            out = args[i + 1] if len(args) > i + 1 else "preview.png"
            with open(GOALS_FILE, encoding="utf-8-sig") as f:
                render(*screen_size(), f.read()).save(out)
            print("saved", out)
        elif "--install" in args:
            install()
        elif "--uninstall" in args:
            uninstall()
        elif "--watch" in args:
            single_instance()
            watch()
        else:
            update(force=True)
            print("Wallpaper updated.")
    except Exception:
        log(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
