"""GoalWall tray app (this is what GoalWall.exe runs).

    GoalWall.exe            start in the tray; if it is already running, open goals.txt instead
    GoalWall.exe --edit     open goals.txt (used by the "Edit my aims" Start menu entry)
    GoalWall.exe --restore  put back the wallpaper you had before GoalWall (used by the uninstaller)
"""

import ctypes
import os
import subprocess
import sys
import threading
import traceback

import goalwall as gw

IS_WIN = sys.platform == "win32"
MUTEX_NAME = "GoalWallAppMutex"          # also referenced by installer.iss (AppMutex)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


# ───────────────────────────── small actions ─────────────────────
def open_goals(*_):
    gw.ensure_data()
    if IS_WIN:
        os.startfile(gw.GOALS_FILE)          # opens in their default text editor (Notepad)
    else:
        subprocess.Popen(["xdg-open", gw.GOALS_FILE])


def open_folder(*_):
    gw.ensure_data()
    if IS_WIN:
        os.startfile(gw.DATA_DIR)


def refresh(*_):
    threading.Thread(target=lambda: _try(lambda: gw.update(force=True)), daemon=True).start()


def _try(fn):
    try:
        fn()
    except Exception:
        gw.log(traceback.format_exc())


def choose_background(*_):
    def pick():
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        path = filedialog.askopenfilename(
            title="Choose a background image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All files", "*.*")])
        root.destroy()
        if path:
            gw.set_background(path)          # the watcher sees the new file and re-renders
    threading.Thread(target=lambda: _try(pick), daemon=True).start()


def reset_background(*_):
    def go():
        p = gw.background_path()
        if p:
            os.remove(p)
    _try(go)


def set_side(side):
    def handler(*_):
        cfg = gw.load_config(); cfg["text_side"] = side; gw.save_config(cfg)
        refresh()
    return handler


def side_is(side):
    return lambda item: gw.load_config()["text_side"] == side


# ───────────────────────────── start with windows ────────────────
def exe_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pyw if os.path.exists(pyw) else sys.executable}" "{os.path.abspath(__file__)}"'


def autostart_enabled(*_):
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "GoalWall")
            return True
    except OSError:
        return False


def toggle_autostart(*_):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if autostart_enabled():
            winreg.DeleteValue(k, "GoalWall")
        else:
            winreg.SetValueEx(k, "GoalWall", 0, winreg.REG_SZ, exe_command())


# ───────────────────────────── hotkey: Ctrl+Alt+G ────────────────
def hotkey_loop():
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY = 0x1, 0x2, 0x4000, 0x0312
    if not user32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("G")):
        gw.log("Ctrl+Alt+G is taken by another app; hotkey disabled")
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:   # sleeps until a key press
        if msg.message == WM_HOTKEY:
            _try(open_goals)


# ───────────────────────────── tray ──────────────────────────────
def tray_icon_image():
    from PIL import Image
    p = os.path.join(gw.ASSETS, "icon.png")
    return Image.open(p) if os.path.exists(p) else Image.new("RGB", (64, 64), (232, 34, 40))


def run_tray():
    import pystray
    from pystray import Menu, MenuItem as Item

    def quit_app(icon, _):
        icon.stop()

    def quit_restore(icon, _):
        _try(gw.restore_wallpaper)
        icon.stop()

    menu = Menu(
        Item("Edit my aims  (Ctrl+Alt+G)", open_goals, default=True),
        Item("Refresh wallpaper", refresh),
        Menu.SEPARATOR,
        Item("Change background…", choose_background),
        Item("Use the plain background", reset_background),
        Item("Text side", Menu(
            Item("Auto (emptier side)", set_side("auto"), checked=side_is("auto"), radio=True),
            Item("Left", set_side("left"), checked=side_is("left"), radio=True),
            Item("Right", set_side("right"), checked=side_is("right"), radio=True))),
        Menu.SEPARATOR,
        Item("Start with Windows", toggle_autostart, checked=autostart_enabled),
        Item("Open GoalWall folder", open_folder),
        Menu.SEPARATOR,
        Item("Quit and restore my old wallpaper", quit_restore),
        Item("Quit", quit_app),
    )
    icon = pystray.Icon("GoalWall", tray_icon_image(), "GoalWall: your aims, always in sight", menu)

    def setup(icon):
        icon.visible = True
        threading.Thread(target=lambda: _try(gw.watch), daemon=True).start()
        if IS_WIN and gw.load_config().get("hotkey", True):
            threading.Thread(target=hotkey_loop, daemon=True).start()
        if not os.path.exists(os.path.join(gw.DATA_DIR, ".welcomed")):
            open(os.path.join(gw.DATA_DIR, ".welcomed"), "w").close()
            icon.notify("Your aims are on your wallpaper. Press Ctrl+Alt+G to edit them.", "GoalWall is running")

    icon.run(setup)
    os._exit(0)                              # end the watcher/hotkey threads too


# ───────────────────────────── entry ─────────────────────────────
def already_running():
    if not IS_WIN:
        return False
    ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.windll.kernel32.GetLastError() == 183    # ERROR_ALREADY_EXISTS


def main():
    args = sys.argv[1:]
    try:
        gw.ensure_data()
        if "--restore" in args:
            gw.restore_wallpaper()
            return
        running = already_running()
        if "--edit" in args or running:
            open_goals()                     # clicking GoalWall again = edit your aims
        if not running:
            run_tray()
    except Exception:
        gw.log(traceback.format_exc())
        raise


if __name__ == "__main__":
    main()
