# GoalWall

**Your aims, always in sight.** Write your goals in a text file. Press save and they're on your wallpaper.

![GoalWall preview](docs/preview.png)

## Install (Windows)

1. Download **GoalWall-Setup.exe** from [Releases](https://github.com/akadeepesh/goalwall/releases/latest).
2. Run it and click through. It doesn't need admin rights.
3. Notepad opens with your aims file. Write your aims, press **Ctrl + S**, and look at your desktop.

> Windows may show "Windows protected your PC" because the installer isn't code-signed yet. Click **More info → Run anyway**.

## Editing your aims later

Use whichever is easiest:
- Press **Ctrl + Alt + G** anywhere.
- Search **"Edit my aims"** in the Start menu.
- Click the **GoalWall icon** in the tray, next to the clock.

## Writing aims

```
# 2027                                  the big title
## Career                               a small section label
Make ContextZip reach 10k people
Sell 100 copies of Siyahi @ 2027-12-31  shows "387 DAYS LEFT"
x Launch my portfolio                   an x at the start marks it done
// a note to self                       hidden from the wallpaper
```

Long aims wrap onto a second line, and long lists shrink to fit.

## Tray menu

- **Change background…**: use any photo. GoalWall puts your aims on the emptier side automatically, or you can choose **Text side → Left / Right**.
- **Start with Windows**: turn starting at login on or off.
- **Quit and restore my old wallpaper**: puts back the wallpaper you had before GoalWall.

Uninstalling also restores your old wallpaper. Your aims file stays in `%APPDATA%\GoalWall`.

## Is it heavy?

No. GoalWall sleeps until you save the file, so it uses no CPU in the meantime. It doesn't use AI, needs no account and doesn't connect to the internet.

## Run from source

```bash
pip install -r requirements.txt
python app.py
```

Releases are built by GitHub Actions: push a tag like `v1.0.0` and `GoalWall-Setup.exe` is attached to the release.

## Feedback and contributing

GoalWall is new, and feedback shapes what comes next. Tell me what works, what's confusing, or show off your wallpaper in [Discussions](https://github.com/akadeepesh/GoalWall/discussions). Found a bug? [Open an issue](https://github.com/akadeepesh/GoalWall/issues/new/choose).

Want to help build it? See [CONTRIBUTING.md](CONTRIBUTING.md). Security issues go through [SECURITY.md](SECURITY.md).

## License

MIT, see [LICENSE](LICENSE). Fonts: Bebas Neue and Inter, both under the SIL Open Font License (see `assets/fonts`).
