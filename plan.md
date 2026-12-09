# Next Step Plan: Ship Rotate Screen v1.0.0

Status: **Proposed**
Date: 2026-12-09
Baseline: `b6647ce` on `main` (`https://github.com/kushalmanshrestha789/rotate_screen`)

## 1. Where the project is today

| Area | Verified state |
| --- | --- |
| App | Hotkey cycling (Alt+E default), tray menu with per-display rotation, settings GUI, 5 s startup notice (`--silent` for autostart), single instance, diagnostics log |
| Rotation | Works, but delegated to the abandoned `rotatescreen` package, which **ignores the `ChangeDisplaySettingsEx` return code** (silent failures are possible) |
| Tests | 18 `unittest` tests pass (`run_tests.bat`) |
| E2E | 31 checks passed on the built EXE; 15 installer install/uninstall checks passed |
| Installer | Inno Setup 6, per-user (`%LOCALAPPDATA%\Programs\RotateScreen`), autostart entry with `--silent` |
| Repo | MIT-less, placeholder publisher (`Local Build`) and placeholder URL (`https://github.com/local/rotate-screen`) in `installer.iss` |
| Distribution | None. No CI, no GitHub Release, no winget. Installer exists only locally |
| Tooling | `gh` CLI on this machine is unauthenticated, but `git push` works via Git Credential Manager |

Everything a user would run is feature-complete. What is missing is **trust** (dependency removed,
error handling), **automation** (CI + releases), and **packaging polish** (license, version metadata,
real publisher, download page).

## 2. Goal of the next step

Ship a public **v1.0.0** release that a stranger can download from GitHub Releases, install without
UAC, and use. Concretely:

1. Rotation is done by our own code with real error reporting (no `rotatescreen` dependency).
2. Every push/PR runs the test suite; every `v*` tag builds the EXE + installer and publishes a
   GitHub Release with checksums.
3. The repo has a license, a single version source, correct publisher metadata, and a README with
   download links, screenshots and a SmartScreen note.
4. The published installer is installed from the release asset, smoke-tested end to end, and
   uninstalled cleanly.

### Non-goals for this milestone

- New user-facing features (per-display hotkeys, profiles, scheduling).
- Auto-update.
- Code signing (evaluated in the fast-follow; not required to ship).
- winget availability (fast-follow; first submission is manual and can lag review).

## 3. Decision: why this is the right next step

| Option | Why not now |
| --- | --- |
| Add features (profiles, per-display hotkeys, DDC/CI) | Feature creep. Nothing can be discovered or used until v1.0.0 gets a public, verifiable download. |
| Auto-update first | Requires signing and a release feed; it is a layer on top of the release pipeline we do not have yet. |
| Code signing now | Real cost/eligibility work (certificate vs. SignPath vs. Azure Trusted Signing) and not needed to publish. A README SmartScreen note covers v1.0.0. Evaluate right after release. |
| winget first | The first winget submission needs a public installer URL, i.e. the release must exist first. Automated updates come after the first manual manifest. |
| **Harden the rotation engine + CI/CD + v1.0.0 release** | **Chosen.** Removes the only unreliable runtime dependency, then makes the build reproducible and the release verifiable. It is the shortest path from "works on my machine" to "anyone can install it". |

Sequencing: `A` (metadata) can run in parallel with `B` (engine); `C` (CI) needs both; `D` (release)
is the final gate.

```
A  repo & metadata  ──┐
                      ├──> C  CI + release automation ──> D  cut v1.0.0
B  first-party engine ┘                                        │
                                                               └──> E  fast-follow (winget, signing, roadmap)
```

Estimated effort: **about 3 working days** on the critical path (B 1–1.5 d → C 1 d → D 0.5 d),
with A in parallel.

## 4. Phase A — Repo and metadata polish (0.5 day)

The release artifact must not claim to be built by "Local Build" with a fake URL.

### Tasks

- **A1 — LICENSE (MIT).** Add `LICENSE` at the repo root. MIT matches the removed dependency and
  the intent (`.gitignore` and README already behave like an open project). Reference it from README.
- **A2 — Single version source.**
  - Add `__version__ = "1.0.0"` near the top of `src/rotate_screen.pyw` and a `--version` CLI flag
    (`argparse` `action="version"`).
  - `tools/build.py` (new, see Phase C) reads `__version__` with a regex and generates
    `build/version_info.txt` (`VSVersionInfo`, file/product version `1.0.0.0`) for
    PyInstaller's `--version-file`.
  - `build-installer.bat` reads the same version and passes `/DMyAppVersion=<ver>` to ISCC.
  - `installer/installer.iss`: make the define overridable and keep the current value as fallback:
    ```iss
    #ifndef MyAppVersion
    #define MyAppVersion "1.0.0"
    #endif
    ```
  - Keep the existing `AppId` GUID unchanged (upgrade identity).
- **A3 — Real publisher metadata.** In `installer.iss`: `MyAppPublisher` = the maintainer's display
  name (confirm: "Kushal Man Shrestha"), `MyAppURL`/`AppSupportURL`/`AppUpdatesURL` =
  `https://github.com/kushalmanshrestha789/rotate_screen`. No `Local Build`, no `/local/` URL.
- **A4 — Dependency split (after Phase B).**
  - `requirements.txt` becomes `pywin32>=306` only.
  - New `requirements-dev.txt`: `-r requirements.txt` plus `pyinstaller==6.19.0` (pin the version
    that built the verified EXE).
  - Drop the `rotatescreen` probes from `build.bat` and `run_tests.bat`; update their error text.
- **A5 — Docs.**
  - `README.md`: add a **Download** section pointing to
    `https://github.com/kushalmanshrestha789/rotate_screen/releases/latest`, a SmartScreen
    paragraph ("More info → Run anyway" until signed), uninstall instructions, and screenshots.
  - Capture three screenshots during manual testing: settings GUI, tray menu open, startup notice.
    Store them under `docs/images/` and embed in README.
  - Add `CHANGELOG.md` with the `1.0.0` entry (sections: Added / Changed / Fixed).
  - Remove the "Rotation is done through ... the `rotatescreen` package" note (Phase B supersedes it).

### Acceptance criteria

- `LICENSE` exists; README links it.
- `dist\rotate_screen.exe --version` prints `1.0.0`.
- EXE properties show File version `1.0.0.0` and Product name "Rotate Screen".
- Installer properties show the real publisher/URL (check the built setup's Details tab).
- `rg -i "rotatescreen"` returns nothing outside CHANGELOG/history.
- `run_tests.bat` passes; `build.bat` + `build-installer.bat` succeed.

## 5. Phase B — First-party display engine (1–1.5 days)

### Why

`rotatescreen` is a 28-star micro-package whose `rotate_to()` performs
`ChangeDisplaySettingsEx(...)` and **discards the result**. If a driver rejects a mode, the app
reports success while nothing rotates. We already know the exact Win32 calls; ~150 lines of
first-party code removes the dependency, enables real error handling, and becomes unit-testable.
This is the same mechanism PowerToys' PowerDisplay uses (`ChangeDisplaySettingsEx`, not DDC/CI).

### Design — new `src/display.py`

Testable structure: a small `WindowsApi` class wrapping ctypes plus pure helpers; all used through
an injectable `api` parameter so tests substitute a fake.

```python
# Constants
ENUM_CURRENT_SETTINGS = -1
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x4
DM_DISPLAYORIENTATION = 0x00000080
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
CDS_UPDATEREGISTRY = 0x00000001
DISP_CHANGE_SUCCESSFUL = 0
DISP_CHANGE_RESTART = 1
DISP_CHANGE_FAILED = -1
DISP_CHANGE_BADMODE = -2
DISP_CHANGE_NOTUPDATED = -3
DISP_CHANGE_BADPARAM = -4
DISP_CHANGE_BADFLAGS = -5
DMDO_TO_DEGREES = {0: 0, 1: 90, 2: 180, 3: 270}
```

`ctypes` structures: `DISPLAY_DEVICEW` (cb, DeviceName[32], DeviceString[128], StateFlags,
DeviceID[128], DeviceKey[128]) and `DEVMODEW` (dmDeviceName[32] … dmSize, dmFields, union with
dmDisplayOrientation, …, dmPelsWidth, dmPelsHeight, …). `dmSize` must be
`sizeof(DEVMODEW)` (220 bytes on x64; assert in tests).

Public API:

- `get_displays(api=None) -> list[Display]` — enumerate `EnumDisplayDevicesW` indices, keep only
  `StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP`, read current mode with
  `EnumDisplaySettingsExW(device, ENUM_CURRENT_SETTINGS, ...)`, expose
  `device`, `description`, `is_primary`, `current_orientation` (degrees).
- `get_primary_display(api=None) -> Display` — first `is_primary`, else first display; raise
  `DisplayError("No active displays found.")` when empty.
- `rotate_to(display, degrees, api=None)` — set only `DM_DISPLAYORIENTATION` first; check the
  `ChangeDisplaySettingsExW` result; on `DISP_CHANGE_BADMODE` for 90°/270° retry once with
  `dmPelsWidth`/`dmPelsHeight` swapped and `DM_PELSWIDTH | DM_PELSHEIGHT` added; raise
  `RotationError` with the numeric code and a readable name otherwise.
- `RotationError(device, code, message)` and `DisplayError` exceptions.
- After a successful apply, poll the current mode for up to 1 s (100 ms steps) to confirm the new
  orientation (some drivers lag); log/return the requested value meanwhile.

### Integration changes (`src/rotate_screen.pyw`)

- Replace `from rotatescreen import get_displays, get_primary_display` with
  `from display import ...`.
- `rotate_display()` catches `RotationError`, shows/logs the real message, returns `None` on failure
  instead of pretending success.
- `--cycle` / `--rotate INDEX`: on failure print the error and exit with code `3`.
- Hotkey and tray paths: error dialog (already exists) + log entry; no crash.
- Message loop: handle `WM_DISPLAYCHANGE (0x007E)` by logging "display configuration changed" and
  re-reading the primary (there is no display cache to invalidate; enumeration is per action).
- Keep `next_orientation()` unchanged (the cycle semantics are independent of the engine).

### Tests — `tests/test_display.py` (new, ~8 tests)

Using a `FakeApi` that returns canned `DISPLAY_DEVICEW`/`DEVMODEW` records:

- orientation mapping DMDO 0/1/2/3 → 0/90/180/270.
- attached-only filtering and primary selection (with fallback to first).
- `dmSize == 220` and `DM_DISPLAYORIENTATION` round-trip through the struct.
- `rotate_to` success path: only orientation field set, success code honored.
- `rotate_to` bad-mode fallback: second call swaps width/height and sets the extra fields.
- `rotate_to` failure raises `RotationError` with the mapped code name.
- no-display raises `DisplayError`.
- driver-lag confirmation loop is bounded and does not raise.

### Manual hardware checklist (cannot be done in CI)

- [ ] Alt+E: 0 → 90 → 180 → 270 → 0 (default full cycle).
- [ ] Toggle cycle and reverse cycle behave per settings.
- [ ] Tray: rotate the secondary display only; primary unchanged.
- [ ] Rotate from Windows Settings externally, then `--status` and hotkey stay consistent.
- [ ] Unplug the second monitor: hotkey rotates primary, no exception; re-plug works.
- [ ] Change primary display in Windows Settings; hotkey follows the new primary.
- [ ] Failure path via FakeApi test only (cannot force a real BADMODE safely).

### Acceptance criteria

- No `rotatescreen` import or install anywhere; `requirements.txt` has only `pywin32`.
- All rotations above verified on real hardware; failures now produce a dialog/log, never silence.
- Existing 18 tests plus new engine tests pass.

## 6. Phase C — CI/CD (1 day)

### C1 — `tools/build.py` (single build implementation)

Replaces duplicated PyInstaller invocations so local and CI builds cannot drift:

1. Find repo root; read `__version__` from `src/rotate_screen.pyw` (regex `^__version__\s*=\s*"(.+)"`).
2. Fail early if `assets/rotate-screen.ico` is missing.
3. Generate `build/version_info.txt` (`VSVersionInfo` with `filevers=(1,0,0,0)`, product name,
   description, company, real repo URL).
4. Run PyInstaller with the exact verified flags:
   `--noconfirm --onefile --noconsole --name rotate_screen --distpath dist --workpath build
   --specpath build --icon <abs ico> --add-data "<abs ico>;assets" --version-file
   build/version_info.txt src/rotate_screen.pyw`.
5. Print output path and SHA-256. Support `--version` (prints version and exits).

`build.bat` becomes a thin wrapper: choose Python (`.venv` → `python` → `py -3.13`, require
`win32api` + `PyInstaller`) and run `tools\build.py`.

### C2 — `.github/workflows/build.yml`

One workflow, two jobs:

```yaml
name: build
on:
  push:
    branches: [main]
    tags: ["v*"]
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  test:
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.13"
          cache: pip
      - run: pip install -r requirements-dev.txt
      - run: python -m unittest discover -s tests -v
      - run: python -m py_compile src/rotate_screen.pyw src/display.py
```

- CI runs on every push/PR; `test` must be green before a release can build.

### C3 — Release job (tags `v*`)

```yaml
  release:
    needs: test
    if: startsWith(github.ref, 'refs/tags/v')
    runs-on: windows-latest
    permissions:
      contents: write
    env:
      GH_TOKEN: ${{ github.token }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.13", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python tools/build.py
      - name: Build installer (Inno Setup)
        shell: pwsh
        run: |
          $version = (python tools/build.py --version).Trim()
          $iscc = @(
            "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
          ) | Where-Object { Test-Path $_ } | Select-Object -First 1
          if (-not $iscc) {
            choco install innosetup -y --no-progress
            $iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
          }
          if (-not (Test-Path $iscc)) { throw "ISCC.exe not found" }
          & $iscc "/DMyAppVersion=$version" installer\installer.iss
          if ($LASTEXITCODE) { exit $LASTEXITCODE }
      - name: Checksums
        shell: pwsh
        run: |
          $version = (python tools/build.py --version).Trim()
          $files = @("dist\rotate_screen.exe",
                     "installer\output\RotateScreen-Setup-$version.exe")
          $files | ForEach-Object {
            $h = (Get-FileHash $_ -Algorithm SHA256).Hash.ToLower()
            "$h  $(Split-Path $_ -Leaf)"
          } | Set-Content SHA256SUMS.txt
      - name: Publish release
        shell: pwsh
        run: |
          $version = (python tools/build.py --version).Trim()
          gh release create $env:GITHUB_REF_NAME `
            "dist\rotate_screen.exe" `
            "installer\output\RotateScreen-Setup-$version.exe" `
            SHA256SUMS.txt `
            --title "Rotate Screen $version" --generate-notes
      - uses: actions/upload-artifact@v4
        with:
          name: rotescreen-${{ github.ref_name }}
          path: |
            dist/rotate_screen.exe
            installer/output/*.exe
            SHA256SUMS.txt
```

Notes:

- **Local `gh` auth is broken; this does not matter.** `GITHUB_TOKEN` inside Actions creates the
  release; we only need `git push` (works via GCM) to push the tag.
- **Inno Setup is not guaranteed on `windows-latest`.** The image moved to Windows Server 2025;
  Inno was removed in Sept 2025, re-added in Oct 2025, and there are reports of it missing again in
  Feb 2026. The absolute-path lookup plus `choco install` fallback above is deliberately defensive;
  fail loudly if ISCC is still absent. Pin ISCC resolution in one place if this ever breaks again.
- Do not rely on `choco`'s stale version (6.7.1): any 6.7.x compiles this script fine; assert
  `ISCC.exe --version` in the log for traceability.
- Build time target: tests < 2 min, full tag release < 10 min.

### C4 — Dry run before the real tag

- Push a throwaway tag (e.g. `v0.0.0-ci-test`) or use `workflow_dispatch` with the release job
  temporarily gated to a branch, verify assets/checksums, then delete the tag/release.
- Acceptance: green check on PR; release job produces the installer with the correct embedded
  version and a valid `SHA256SUMS.txt`.

## 7. Phase D — Cut v1.0.0 (0.5 day)

1. Bump/confirm `__version__ = "1.0.0"`; update `CHANGELOG.md` date; final README screenshots.
2. Commit, then `git tag -a v1.0.0 -m "Rotate Screen 1.0.0"` and `git push origin v1.0.0`.
3. Watch the Actions run; verify the release contains:
   - `RotateScreen-Setup-1.0.0.exe`
   - `rotate_screen.exe`
   - `SHA256SUMS.txt`
4. Download the installer **from the release page** and verify its SHA-256 matches.
5. Uninstall the current local install, install from the downloaded asset, then run the smoke test:

   - [ ] Installer runs per-user with no UAC prompt; version/publisher shown correctly.
   - [ ] Start Menu shortcuts and optional Desktop shortcut work.
   - [ ] Autostart task writes `HKCU\...\Run\RotateScreen` ending in `--silent`.
   - [ ] First manual launch shows the 5 s notice; autostart is silent.
   - [ ] Alt+E cycles; tray double-click rotates; right-click per-display rotation.
   - [ ] Settings GUI saves; **Save & Restart** closes the window and applies the hotkey.
   - [ ] `--status`, `--cycle`, `--rotate 1`, `--version` behave.
   - [ ] Exit from tray removes the icon; relaunch is a single instance.
   - [ ] Uninstall removes the app dir and the autostart value; user settings/log may remain (documented).

6. Update README "Download" link (already live via Releases) and pin the release in the repo
   description/topics (`display`, `rotation`, `autohotkey`, `windows`, `tray`).

## 8. Phase E — Fast-follow after the release (optional, next milestone)

1. **winget** (0.5 day + review latency)
   - First submission is interactive/manual: `wingetcreate new "<release installer URL>"` with
     package id like `KushalManShrestha.RotateScreen`, publisher matching the installer, scope
     `user`, Inno Setup silent switches (`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`).
   - Submit the generated PR to `microsoft/winget-pkgs`; respond to review.
   - After the first manifest is merged, add `.github/workflows/winget.yml` triggered by
     `release: published`, using `wingetcreate update <id> --version ... --urls ... --submit`
     with a PAT stored as `WINGET_CREATE_GITHUB_TOKEN` (needs `public_repo`).
2. **Code-signing evaluation**
   - Compare SignPath.io (free for OSS), Azure Trusted Signing (eligibility/history requirements),
     and a standard OV certificate. Decide and, if feasible, add signing to the release job
     (SignPath action or `signtool` on the EXE, installer, and uninstaller).
   - Until signed, keep the README SmartScreen note.
3. **Roadmap candidates for v1.1+** (do not mix into the release): per-display hotkeys, rotation
   profiles/hotkey presets, tray icons showing orientation, `--status --json`, portable ZIP,
   ARM64 build, MSIX packaging, localization, auto-update powered by the release feed.

## 9. Risks and mitigations

| Risk | Likelihood | Mitigation |
| --- | --- | --- |
| Inno Setup missing on `windows-latest` | Medium | Absolute-path detection, `choco install` fallback, explicit failure; pin/download official Inno if the image regresses |
| `ChangeDisplaySettingsEx` differs per driver/VM | Medium | Return-code checking, width/height fallback, confirmation poll, hardware checklist; real failures now surface instead of passing silently |
| PyInstaller onefile flagged by antivirus/SmartScreen | Medium | Document SmartScreen step; evaluate signing in Phase E; onedir is a fallback if reports grow |
| Local `gh` is unauthenticated | High (already true) | Releases are created by Actions with `GITHUB_TOKEN`; local verification downloads the asset; `gh` login only needed for manual chores |
| Version drift between app, EXE metadata and installer | Low | Single `__version__` source read by `tools/build.py`; ISCC gets `/DMyAppVersion`; checksums file names derived from it |
| Test/CI environment differences (pywin32 import on runner) | Low | `pip install -r requirements-dev.txt` on `windows-latest`; `py_compile` + unittest only, no display calls in CI |
| Tag pushed before CI is green | Low | `release` job `needs: test`; no release on failing tests |

## 10. Verification runbook (summary)

```bat
:: local, before tagging
run_tests.bat
build.bat
build-installer.bat
dist\rotate_screen.exe --version
dist\rotate_screen.exe --status
```

```powershell
# after pushing the tag (release created by CI)
gh release view v1.0.0            # optional; skip while local gh auth is broken
# download assets, verify checksum
Get-FileHash .\RotateScreen-Setup-1.0.0.exe -Algorithm SHA256
```

Definition of done for the milestone:

- [ ] CI green on push/PR; tag `v1.0.0` produced a GitHub Release with EXE, installer, checksums.
- [ ] Downloaded installer passes the uninstall → install → 15-check smoke → uninstall cycle.
- [ ] No runtime dependency beyond `pywin32`; `rotatescreen` fully removed.
- [ ] LICENSE, version metadata, real publisher/URL, README download + screenshots + SmartScreen note.
- [ ] `run_tests.bat` passes locally (18 existing + ~8 engine tests).
- [ ] Repo history has a clean, readable commit sequence for the milestone.

Suggested commits (one per logical step):

1. `chore: add MIT license and real publisher/version metadata`
2. `feat: replace rotatescreen with first-party display engine`
3. `test: cover display enumeration, rotation and error paths`
4. `build: add tools/build.py with version-file metadata`
5. `ci: test on push/PR and publish releases on tags`
6. `docs: download section, screenshots and 1.0.0 changelog`
7. `chore(release): v1.0.0`

## 11. Research notes

- `rotatescreen` source (`danny-burrows/rotate-screen`, MIT): `Display.rotate_to()` calls
  `ChangeDisplaySettingsExW` and ignores its return value — the core motivation for Phase B.
  https://github.com/danny-burrows/rotate-screen
- Microsoft Learn, `ChangeDisplaySettingsExW` and DEVMODE/DM_DISPLAYORIENTATION semantics:
  https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-changedisplaysettingsexw
- Microsoft PowerToys PowerDisplay rotates via `ChangeDisplaySettingsEx` (no DDC/CI for rotation),
  confirming the approach: https://github.com/microsoft/PowerToys (PowerDisplay / MonitorManager)
- Inno Setup availability on GitHub-hosted Windows runners has fluctuated with the Windows Server
  2025 image rollout: https://github.com/actions/runner-images/issues/12947
- winget first submission is interactive (`wingetcreate new`); automated updates use
  `wingetcreate update --submit` with a PAT:
  https://github.com/microsoft/winget-create and
  https://learn.microsoft.com/en-us/windows/powertoys/command-palette/publish-extension-winget
- PyInstaller version metadata: `--version-file` with a `VSVersionInfo` text file:
  https://pyinstaller.org/en/stable/usage.html
- GitHub CLI releases in Actions (`gh release create` with `GH_TOKEN`):
  https://cli.github.com/manual/gh_release_create
