# Security Policy

## Supported versions

Only the latest release gets fixes. Update from [Releases](https://github.com/akadeepesh/GoalWall/releases/latest).

## What GoalWall touches

GoalWall makes no network connections and collects nothing. On your machine it:

- reads and writes files in `%APPDATA%\GoalWall` (your aims, background, rendered wallpaper, config, log)
- sets the desktop wallpaper for the current user
- adds or removes a `HKCU\...\Run` entry when "Start with Windows" is toggled
- registers the Ctrl + Alt + G hotkey

It installs per user and never asks for admin rights.

## Reporting a vulnerability

Please **don't open a public issue**. Report it privately through [GitHub's private vulnerability reporting](https://github.com/akadeepesh/GoalWall/security/advisories/new).

Include what you found, how to reproduce it and the version you tested. Expect a first reply within a few days. Once it's fixed, you'll be credited in the release notes unless you'd rather not be.

## Unsigned installer

The installer isn't code-signed yet, so Windows SmartScreen may warn about it. Only download `GoalWall-Setup.exe` from this repo's [Releases](https://github.com/akadeepesh/GoalWall/releases) page; the build runs in public on GitHub Actions.
