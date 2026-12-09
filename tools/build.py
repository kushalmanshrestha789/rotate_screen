#!/usr/bin/env python3
"""Build rotate_screen.exe with metadata generated from a single version source."""

import argparse
import hashlib
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "rotate_screen.pyw"
ICON = ROOT / "assets" / "rotate-screen.ico"
APP_NAME = "rotate_screen"
APP_DISPLAY_NAME = "Rotate Screen"
PUBLISHER = "Kushal Man Shrestha"
URL = "https://github.com/kushalmanshrestha789/rotate_screen"
VERSION_PATTERN = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.MULTILINE)


def read_version() -> str:
    match = VERSION_PATTERN.search(SOURCE.read_text(encoding="utf-8"))
    if not match:
        raise SystemExit(f"Could not find __version__ in {SOURCE}")
    return match.group(1)


def version_tuple(version: str) -> tuple[int, int, int, int]:
    parts = []
    for part in version.split("."):
        digits = re.match(r"\d+", part)
        if not digits:
            raise SystemExit(f"Unsupported version format: {version!r}")
        parts.append(int(digits.group()))
    return tuple((parts + [0, 0, 0, 0])[:4])


def write_version_info(version: str, path: Path) -> None:
    major, minor, patch, build = version_tuple(version)
    content = f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, {build}),
    prodvers=({major}, {minor}, {patch}, {build}),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '040904B0',
          [StringStruct('Comments', '{URL}'),
           StringStruct('CompanyName', '{PUBLISHER}'),
           StringStruct('FileDescription', '{APP_DISPLAY_NAME}'),
           StringStruct('FileVersion', '{version}'),
           StringStruct('InternalName', '{APP_NAME}'),
           StringStruct('LegalCopyright', 'Copyright (c) 2026 {PUBLISHER}'),
           StringStruct('OriginalFilename', '{APP_NAME}.exe'),
           StringStruct('ProductName', '{APP_DISPLAY_NAME}'),
           StringStruct('ProductVersion', '{version}')])
      ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build() -> int:
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit(
            "PyInstaller is not installed. Run: pip install -r requirements-dev.txt"
        )
    version = read_version()
    if not ICON.is_file():
        raise SystemExit(f"Missing icon: {ICON}")

    version_info = ROOT / "build" / "version_info.txt"
    write_version_info(version, version_info)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--noconsole",
        "--name",
        APP_NAME,
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        "--specpath",
        str(ROOT / "build"),
        "--icon",
        str(ICON),
        "--add-data",
        f"{ICON};assets",
        "--version-file",
        str(version_info),
        str(SOURCE),
    ]
    print(f"Building {APP_NAME}.exe v{version} ...")
    subprocess.run(command, check=True, cwd=ROOT)

    exe = ROOT / "dist" / f"{APP_NAME}.exe"
    print(f"\nEXE: {exe}")
    print(f"SHA-256: {sha256(exe)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Rotate Screen EXE.")
    parser.add_argument(
        "--version", action="store_true", help="Print the app version and exit."
    )
    args = parser.parse_args()
    if args.version:
        print(read_version())
        return 0
    return build()


if __name__ == "__main__":
    sys.exit(main())
