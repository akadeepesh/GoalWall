# GoalWall

Your goals file becomes your wallpaper. Edit `goals.txt`, press save, and the wallpaper updates within a second.

## Setup (Windows, one time)

```bash
pip install pillow
python goalwall.py            # renders once to check it works
python goalwall.py --install  # runs silently at every login, starting now
```

Then edit `goals.txt` in any editor and save.

To stop it: `python goalwall.py --uninstall`. To swap the background, replace `background.png`.

## goals.txt syntax

```
# AIMS                                   big title (first # line)
## Building                              small red section label
Make ContextZip reach 10k people @ 2026-12-31   goal + "22 DAYS LEFT"
x Launch the portfolio                   done: dimmed + struck through
// a comment                             ignored
```

## Resource usage

`--watch` asks Windows to notify it when the folder changes, then sleeps inside the kernel. It uses no CPU while you're not editing, wakes once an hour to check whether the date changed, and uses about 25 MB of RAM. A render takes under a second.

## Tweaks

Every setting is at the top of `goalwall.py`: the text area (`AREA_RIGHT = 0.46` keeps the text off the portrait), font files, sizes, colours, glow and the "updated" footer.
Errors are written to `goalwall.log`.

Fonts: Bebas Neue and Inter, both under the SIL Open Font License.
