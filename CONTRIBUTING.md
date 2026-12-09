# Contributing to GoalWall

Thanks for helping. GoalWall is small on purpose, so the best contributions keep it simple, light and offline.

## Ways to help

- **Report a bug:** [open a bug report](https://github.com/akadeepesh/GoalWall/issues/new?template=bug_report.yml). Include your Windows version, screen resolution and the contents of `%APPDATA%\GoalWall\goalwall.log`.
- **Suggest an idea:** [open a feature request](https://github.com/akadeepesh/GoalWall/issues/new?template=feature_request.yml), or start a thread in [Discussions](https://github.com/akadeepesh/GoalWall/discussions) if it's still rough.
- **Share feedback:** what you like, what's confusing, what your wallpaper looks like. [Discussions](https://github.com/akadeepesh/GoalWall/discussions) is the place.
- **Send a pull request:** for anything bigger than a small fix, open an issue first so we can agree on the approach.

## Running from source

Needs Windows and Python 3.12+.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Your aims file, background and logs live in `%APPDATA%\GoalWall`. Quit the installed GoalWall from the tray first, since only one copy runs at a time.

## Project layout

| File | What it does |
|---|---|
| `goalwall.py` | Core: parses `goals.txt`, renders the wallpaper, sets it, watches for saves |
| `app.py` | Tray app, hotkey, background picker, autostart, restore |
| `installer.iss` | Inno Setup script for `GoalWall-Setup.exe` |
| `.github/workflows/release.yml` | Builds the installer; a `v*` tag publishes a release |
| `assets/` | Fonts (OFL), icon |

## Guidelines

- Keep it light: no network calls, no telemetry, no heavy dependencies. Pillow and pystray are the only runtime deps; adding another needs a good reason.
- Keep idle cost at zero. The watcher sleeps in the kernel until a file changes; don't add polling loops.
- Match the existing style: plain functions, settings as constants at the top of `goalwall.py`.
- Test what you touch. For rendering changes, try a long list, an empty file, a custom background and both text sides, and attach a screenshot to the PR.
- One change per PR, with a clear title.

## Releasing (maintainer)

Push a tag like `v1.1.0`. GitHub Actions builds the installer and attaches it to the release.

By contributing, you agree your work is released under the [MIT License](LICENSE) and that you'll follow the [Code of Conduct](CODE_OF_CONDUCT.md).
