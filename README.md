# Rotate Screen

A tiny Windows tray utility that registers a global hotkey to rotate displays.
By default **Alt+E** cycles the primary display through 0° → 90° → 180° → 270°.

## Download

Get the latest release from
[GitHub Releases](https://github.com/kushalmanshrestha789/rotate_screen/releases/latest):

- **`RotateScreen-Setup-*.exe`** — per-user installer; no admin rights or UAC prompt.
- **`rotate_screen.exe`** — portable single-file build.
- **SHA256SUMS.txt** — SHA-256 checksums for both binaries.

On first launch Windows SmartScreen may warn because the build is unsigned.
Click **More info** → **Run anyway**. After installing, uninstall from
Settings → Apps → Installed apps → Rotate Screen, or run the uninstaller in
`%LOCALAPPDATA%\Programs\RotateScreen`.

## Features

- Configurable global hotkey: Ctrl / Alt / Shift / Win plus A-Z, 0-9 or F1-F24.
- Tray icon: double-click rotates the primary display, right-click opens a menu
  with per-display rotation, settings, start-with-Windows and exit.
- Cycle modes: **full** (0, 90, 180, 270) or **toggle** (0 and 90), with an
  optional reverse direction for the full cycle.
- Optional beep on rotation and optional diagnostics log.
- A small "Rotate Screen is running" notice appears for 5 seconds when you
  launch it manually; autostart launches silently.
- Single instance: launching it again just exits.
- Hotkey conflicts, unreadable modes and rejected rotations show a dialog and
  are logged instead of failing silently.
- Settings GUI with start / stop / restart and live running status.
- CLI flags for scripting and diagnostics.
- Per-user installer built with Inno Setup.
- First-party display engine (no third-party rotation dependency).

## Project layout

```
rotate-screen/
├── src/
│   ├── rotate_screen.pyw       # main program (source)
│   └── display.py              # first-party display rotation engine
├── assets/
│   └── rotate-screen.ico       # app/tray icon
├── scripts/
│   └── make_icon.ps1           # regenerates the icon
├── tools/
│   └── build.py                # single build implementation (version metadata)
├── .github/workflows/build.yml # CI tests + tag-triggered release
├── dist/
│   └── rotate_screen.exe       # PyInstaller build
├── tests/
│   ├── test_rotate_screen.py   # app unit tests
│   └── test_display.py         # display engine unit tests
├── installer/
│   ├── installer.iss           # Inno Setup script
│   └── output/                 # built installer goes here
├── settings.bat                # settings GUI
├── run.bat                     # quick launcher for the background app
├── run_tests.bat               # runs the unit tests
├── build.bat                   # builds dist\rotate_screen.exe
├── build-installer.bat         # builds the installer (needs Inno Setup)
├── requirements.txt            # runtime dependency (pywin32)
├── requirements-dev.txt        # runtime + PyInstaller for builds
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## Use

Start the app in any of these ways:

- Double-click `dist\rotate_screen.exe` (or the Desktop / Start Menu shortcut).
- Double-click `run.bat` — starts it and reports if it is already running.
- Double-click `settings.bat` and press **Start**.
- Install it (see below) and let it start with Windows.

Then press the configured hotkey anywhere. The app has no main window; a small
notice confirms the start and disappears after 5 seconds (the autostart entry
passes `--silent` so it does not appear at log-in).

Tray icon (when enabled):

- Double-click: rotate the primary display once.
- Right-click: rotate a specific display, open **Settings...**, toggle
  **Start with Windows**, or **Exit**.

## Settings

Run `settings.bat` (double-click, Start Menu shortcut, or tray → Settings...).
The GUI lets you:

- Change the global hotkey.
- Turn the beep on or off.
- Show or hide the tray icon.
- Pick the cycle mode: full (0, 90, 180, 270) or toggle (0 and 90).
- Reverse the full cycle direction.
- Write a diagnostics log to `%APPDATA%\RotateScreen\rotate_screen.log`
  (off by default; rotated at 512 KB).
- Start Rotate Screen automatically when you log in.
- Start / stop / restart the background app and see whether it is running.

Settings are stored in `%APPDATA%\RotateScreen\settings.json` and take effect
the next time the app starts. **Save & Restart** applies them immediately;
**Save & Close** applies them on the next launch.

## CLI flags

- `rotate_screen.exe` — run the hotkey listener.
- `rotate_screen.exe --status` — list every display with its index, device,
  primary flag and current orientation.
- `rotate_screen.exe --cycle` — rotate the primary display once and exit.
- `rotate_screen.exe --rotate INDEX` — rotate one display once and exit
  (indices come from `--status`).
- `rotate_screen.exe --silent` — start without the 5-second startup notice
  (used by the autostart entry).
- `rotate_screen.exe --version` — print the version and exit.

`--cycle` and `--rotate` exit with code `3` when Windows rejects the rotation,
and print the Win32 result name (for example `DISP_CHANGE_BADMODE`).

Examples:

```bat
dist\rotate_screen.exe --status
dist\rotate_screen.exe --rotate 1
```

## Build

### EXE only

```bat
build.bat
```

Outputs `dist\rotate_screen.exe` — single file, no Python install needed.
The script uses the `.venv` if its dependencies are present, falls back to a
system Python that has them, and only runs `pip install` when needed. The EXE
embeds `assets\rotate-screen.ico`, its version metadata comes from
`__version__` in `src\rotate_screen.pyw`, and the tray icon is bundled too.

`build.bat` is a thin wrapper around `python tools\build.py`, so local and CI
builds use the same PyInstaller flags. `python tools\build.py --version` prints
the version used for the EXE and installer.

### Installer

1. Install [Inno Setup 6](https://jrsoftware.org/isinfo.php).
2. `build-installer.bat`
3. Installer lands at `installer\output\RotateScreen-Setup-1.0.0.exe`.

The installer:

- Installs per-user into `%LOCALAPPDATA%\Programs\RotateScreen` (no UAC prompt,
  and the HKCU autostart entry matches the user who runs the app).
- Creates Start Menu shortcuts (app + settings) and an optional Desktop shortcut.
- Offers to enable autostart on log-in (writes `HKCU\...\Run\RotateScreen`).
- Registers an uninstaller under "Apps & Features".

Autostart can also be toggled from `settings.bat` or the tray menu.

## Tests

```bat
run_tests.bat
```

Runs the unit tests for key mapping, hotkey parsing, cycle logic, settings
loading, the icon asset and the display engine (enumeration, rotation fallback
and error paths, using a fake Windows API).

## Notes

- If another program already owns the chosen hotkey, the app shows an error
  dialog. Pick a different combination in `settings.bat`.
- Regenerate the icon (only needed when changing the design):
  `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\make_icon.ps1`
- Rotation uses `ChangeDisplaySettingsExW` directly; the return code is checked
  and a bad mode retries once with swapped width/height. Some drivers report
  orientation changes slightly late, so the app confirms the new mode for up to
  one second after applying it.

## License

[MIT](LICENSE). See [CHANGELOG.md](CHANGELOG.md) for release notes.

## TODO / Roadmap

See [plan.md](plan.md) for the detailed plan.

### v1.0.0 release

- [x] Replace the `rotatescreen` dependency with a first-party display engine
      (error-checked `ChangeDisplaySettingsEx`, retry fallback, unit tests).
- [x] Add MIT `LICENSE`, real publisher/URL metadata in the installer, and a
      single version source (`__version__`, `--version`, EXE version info).
- [x] Add GitHub Actions CI that runs the unit tests on every push and PR.
- [x] Add a tag-triggered release workflow that builds the EXE and installer
      and publishes a GitHub Release with `SHA256SUMS.txt`.
- [ ] Cut and verify the `v1.0.0` release (install/uninstall from the release
      asset, smoke test, README screenshots).

### After release

- [ ] Submit to winget with `wingetcreate` and add automated manifest updates.
- [ ] Evaluate code signing (SignPath / Azure Trusted Signing).
- [ ] Future features: per-display hotkeys, rotation profiles, auto-update.
