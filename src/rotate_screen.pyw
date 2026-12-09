"""
Global hotkey -> cycle a display's orientation through 0, 90, 180, 270.

Run modes:
  - Normal:     rotates the primary display on the configured hotkey, with an
                optional tray icon for per-display rotation, settings and exit.
  - --cycle:    rotates once and exits.
  - --status:   lists every display with its index and current orientation.
  - --rotate N: rotates display N once and exits (index from --status).
  - --version:  prints the app version and exits.

Settings are read from %APPDATA%\\RotateScreen\\settings.json. Run settings.bat
to change the hotkey, cycle mode, beep, logging, tray icon or start at login.
"""

import argparse
import ctypes
import json
import os
import subprocess
import sys
import winreg
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import win32api
import win32con
import win32gui
from display import DisplayError, RotationError, get_displays, get_primary_display, rotate_to

__version__ = "1.0.0"

HOTKEY_ID = 1
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_COMMAND = 0x0111
WM_DISPLAYCHANGE = 0x007E
WM_TRAYICON = 0x8000 + 20
MB_ICONERROR = 0x00000010
MB_TOPMOST = 0x00040000
ERROR_ALREADY_EXISTS = 183

TRAY_UID = 1
CMD_DISPLAY_BASE = 1000
CMD_SETTINGS = 2000
CMD_AUTOSTART = 2001
CMD_EXIT = 2002

IDT_SPLASH = 1
SPLASH_WIDTH = 440
SPLASH_HEIGHT = 132
SPLASH_MS = 5000
COLOR_BG = (15, 52, 98)
COLOR_HINT = (199, 216, 232)

FULL_CYCLE = [0, 90, 180, 270]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "RotateScreen"

DEFAULT_SETTINGS = {
    "hotkey": {"ctrl": False, "alt": True, "shift": False, "win": False, "key": "E"},
    "beep": True,
    "reverse": False,
    "cycle": "full",
    "log": False,
    "tray": True,
}

beep = ctypes.windll.kernel32.Beep
beep.argtypes = [wintypes.DWORD, wintypes.DWORD]
beep.restype = wintypes.BOOL

_gdi32 = ctypes.windll.gdi32
_gdi32.CreateFontW.restype = wintypes.HANDLE
_gdi32.CreateFontW.argtypes = [
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.DWORD, wintypes.LPCWSTR,
]

_user32 = ctypes.windll.user32
_user32.SetTimer.restype = ctypes.c_size_t
_user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
_user32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]


def create_font(height: int, weight: int):
    return _gdi32.CreateFontW(height, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")


_ACTIVE_SETTINGS = {"log": False}


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    base = getattr(sys, "_MEIPASS", None)
    root = Path(base) if base else app_dir()
    return root.joinpath(*parts)


def settings_path() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home()
    return root / "RotateScreen" / "settings.json"


def load_settings(path=None) -> dict:
    settings = {
        "hotkey": dict(DEFAULT_SETTINGS["hotkey"]),
        "beep": DEFAULT_SETTINGS["beep"],
        "reverse": DEFAULT_SETTINGS["reverse"],
        "cycle": DEFAULT_SETTINGS["cycle"],
        "log": DEFAULT_SETTINGS["log"],
        "tray": DEFAULT_SETTINGS["tray"],
    }
    try:
        raw = Path(path).read_text(encoding="utf-8-sig") if path else settings_path().read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except (OSError, ValueError):
        return settings
    if not isinstance(data, dict):
        return settings
    hotkey = data.get("hotkey")
    if isinstance(hotkey, dict):
        for name in ("ctrl", "alt", "shift", "win"):
            if isinstance(hotkey.get(name), bool):
                settings["hotkey"][name] = hotkey[name]
        key = hotkey.get("key")
        if isinstance(key, str) and key.strip():
            settings["hotkey"]["key"] = key.strip().upper()
    for name in ("beep", "reverse", "log", "tray"):
        if isinstance(data.get(name), bool):
            settings[name] = data[name]
    cycle = data.get("cycle")
    if isinstance(cycle, str) and cycle in ("full", "toggle"):
        settings["cycle"] = cycle
    return settings


def log_event(message: str) -> None:
    if not _ACTIVE_SETTINGS.get("log"):
        return
    try:
        path = settings_path().parent / "rotate_screen.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > 512 * 1024:
            path.unlink()
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except OSError:
        pass


def key_to_vk(key: str) -> int:
    key = key.strip().upper()
    if len(key) == 1 and (key.isalpha() or key.isdigit()):
        return ord(key)
    if key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return 0x70 + int(key[1:]) - 1
    raise ValueError(f"Unsupported key {key!r}; use A-Z, 0-9 or F1-F24.")


def hotkey_from_settings(settings: dict) -> tuple[int, int, str]:
    hotkey = settings["hotkey"]
    modifiers = 0
    names = []
    if hotkey["ctrl"]:
        modifiers |= MOD_CONTROL
        names.append("Ctrl")
    if hotkey["alt"]:
        modifiers |= MOD_ALT
        names.append("Alt")
    if hotkey["shift"]:
        modifiers |= MOD_SHIFT
        names.append("Shift")
    if hotkey["win"]:
        modifiers |= MOD_WIN
        names.append("Win")
    if not modifiers:
        raise ValueError("Hotkey needs at least one modifier: Ctrl, Alt, Shift or Win.")
    vk = key_to_vk(hotkey["key"])
    label = "+".join(names + [hotkey["key"].strip().upper()])
    return modifiers, vk, label


def hotkey_label(settings: dict) -> str:
    try:
        return hotkey_from_settings(settings)[2]
    except ValueError:
        return "the hotkey"


def next_orientation(current: int, settings: dict) -> int:
    current = int(current) % 360
    if settings.get("cycle") == "toggle":
        return 90 if current % 180 == 0 else 0
    order = list(FULL_CYCLE)
    if settings.get("reverse"):
        order.reverse()
    if current in order:
        return order[(order.index(current) + 1) % len(order)]
    return order[0]


def show_error(message: str) -> None:
    log_event(f"error dialog: {message}")
    ctypes.windll.user32.MessageBoxW(None, message, "Rotate Screen", MB_ICONERROR | MB_TOPMOST)


def acquire_instance_mutex():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    handle = kernel32.CreateMutexW(None, False, "Local\\RotateScreenHotkey")
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return None
    return handle


def startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --silent'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    launcher = pythonw if pythonw.exists() else Path(sys.executable)
    script = Path(__file__).resolve()
    return f'"{launcher}" "{script}" --silent'


def startup_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, RUN_NAME)
        return True
    except OSError:
        return False


def set_startup(enabled: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass


def find_settings_bat():
    candidates = [
        app_dir() / "settings.bat",
        app_dir() / ".." / "settings.bat",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "RotateScreen" / "settings.bat",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "RotateScreen" / "settings.bat",
    ]
    for candidate in candidates:
        try:
            if candidate.exists():
                return candidate
        except OSError:
            pass
    return None


def open_settings() -> None:
    bat = find_settings_bat()
    if bat is None:
        show_error("settings.bat was not found.\nReinstall the app or run it from the project folder.")
        return
    try:
        subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x08000000)
    except OSError as exc:
        show_error(f"Could not open settings.bat:\n{exc}")


def rotate_display(display, settings: dict, show_errors: bool = True):
    new_deg = next_orientation(display.current_orientation, settings)
    try:
        rotate_to(display, new_deg)
    except RotationError as exc:
        log_event(f"rotation failed on {display.device}: {exc}")
        if show_errors:
            show_error(f"Could not rotate {display.device}:\n{exc}")
        else:
            print(f"Rotation failed: {exc}", file=sys.stderr)
        return None
    return new_deg


def rotate_once(settings: dict, show_errors: bool = True):
    return rotate_display(get_primary_display(), settings, show_errors=show_errors)


def show_status() -> None:
    displays = get_displays()
    for index, display in enumerate(displays):
        print(
            f"[{index}] {display.device}  primary={bool(display.is_primary)}  "
            f"orientation={display.current_orientation}deg"
        )
        print(f"    {display.description}")
    if not displays:
        print("No displays found.")


class TrayApp:
    def __init__(self, settings: dict, on_rotate_primary, on_rotate_display):
        self.settings = settings
        self.on_rotate_primary = on_rotate_primary
        self.on_rotate_display = on_rotate_display
        self.hwnd = None
        self.hicon = None
        self.owns_icon = False
        self.taskbar_created = win32gui.RegisterWindowMessage("TaskbarCreated")
        self._create_window()
        self._add_icon()

    def _create_window(self) -> None:
        wc = win32gui.WNDCLASS()
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "RotateScreenTrayWindow"
        wc.lpfnWndProc = self._wnd_proc
        win32gui.RegisterClass(wc)
        self.hwnd = win32gui.CreateWindow(
            wc.lpszClassName, "Rotate Screen", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None
        )

    def _load_icon(self):
        icon_path = resource_path("assets", "rotate-screen.ico")
        try:
            if icon_path.exists():
                handle = win32gui.LoadImage(
                    0, str(icon_path), win32con.IMAGE_ICON, 16, 16, win32con.LR_LOADFROMFILE
                )
                if handle:
                    self.owns_icon = True
                    return handle
        except Exception:
            pass
        return win32gui.LoadIcon(0, win32con.IDI_APPLICATION)

    def _add_icon(self) -> None:
        self.hicon = self._load_icon()
        tip = f"Rotate Screen - {hotkey_label(self.settings)} cycles primary"
        self._nid = (
            self.hwnd,
            TRAY_UID,
            win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP,
            WM_TRAYICON,
            self.hicon,
            tip[:127],
        )
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._nid)

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAYICON:
                event = win32api.LOWORD(lparam)
                if event == win32con.WM_LBUTTONDBLCLK:
                    self.on_rotate_primary()
                elif event in (win32con.WM_RBUTTONUP, win32con.WM_CONTEXTMENU):
                    self._show_menu()
                return 0
            if msg == WM_COMMAND:
                self._on_command(win32api.LOWORD(wparam))
                return 0
            if msg == self.taskbar_created:
                self._add_icon()
                return 0
        except Exception as exc:
            log_event(f"tray error: {exc}")
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _show_menu(self) -> None:
        menu = win32gui.CreatePopupMenu()
        try:
            displays = get_displays()
        except Exception:
            displays = []
        if displays:
            for index, display in enumerate(displays):
                name = display.description or "display"
                prefix = "Primary" if display.is_primary else f"Display {index + 1}"
                text = f"{prefix}: {name} ({display.current_orientation} deg)"
                win32gui.AppendMenu(
                    menu, win32con.MF_STRING, CMD_DISPLAY_BASE + index, text.replace("&", "&&")
                )
        else:
            win32gui.AppendMenu(menu, win32con.MF_STRING, CMD_DISPLAY_BASE, "Rotate primary display")
        win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, '')
        win32gui.AppendMenu(menu, win32con.MF_STRING, CMD_SETTINGS, "Settings...")
        flags = win32con.MF_STRING | (win32con.MF_CHECKED if startup_enabled() else 0)
        win32gui.AppendMenu(menu, flags, CMD_AUTOSTART, "Start with Windows")
        win32gui.AppendMenu(menu, win32con.MF_SEPARATOR, 0, '')
        win32gui.AppendMenu(menu, win32con.MF_STRING, CMD_EXIT, "Exit")
        x, y = win32gui.GetCursorPos()
        try:
            win32gui.SetForegroundWindow(self.hwnd)
        except Exception:
            pass
        win32gui.TrackPopupMenu(
            menu, win32con.TPM_LEFTALIGN | win32con.TPM_RIGHTBUTTON, x, y, 0, self.hwnd, None
        )
        win32gui.PostMessage(self.hwnd, win32con.WM_NULL, 0, 0)
        win32gui.DestroyMenu(menu)

    def _on_command(self, command: int) -> None:
        if CMD_DISPLAY_BASE <= command < CMD_DISPLAY_BASE + 100:
            index = command - CMD_DISPLAY_BASE
            try:
                displays = get_displays()
            except Exception:
                displays = []
            if index < len(displays):
                self.on_rotate_display(displays[index])
            else:
                self.on_rotate_primary()
        elif command == CMD_SETTINGS:
            open_settings()
        elif command == CMD_AUTOSTART:
            try:
                set_startup(not startup_enabled())
            except OSError as exc:
                show_error(f"Could not update the Windows startup entry:\n{exc}")
        elif command == CMD_EXIT:
            win32gui.PostQuitMessage(0)

    def close(self) -> None:
        try:
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, TRAY_UID))
        except Exception:
            pass
        if self.hwnd:
            try:
                win32gui.DestroyWindow(self.hwnd)
            except Exception:
                pass
        if self.hicon and self.owns_icon:
            try:
                win32gui.DestroyIcon(self.hicon)
            except Exception:
                pass


class SplashWindow:
    def __init__(self, settings: dict):
        self.hwnd = None
        self.hicon = None
        self.brush = None
        self.fonts = []
        label = hotkey_label(settings)
        self.body = f"Press {label} to rotate the primary display."
        self.hint = "Right-click the tray icon for settings and per-display rotation."
        self._create()

    def _load_icon(self):
        icon_path = resource_path("assets", "rotate-screen.ico")
        try:
            if icon_path.exists():
                return win32gui.LoadImage(
                    0, str(icon_path), win32con.IMAGE_ICON, 48, 48, win32con.LR_LOADFROMFILE
                )
        except Exception:
            pass
        return None

    def _create(self) -> None:
        self.title_font = create_font(-21, win32con.FW_BOLD)
        self.body_font = create_font(-17, 400)
        self.hint_font = create_font(-15, 400)
        self.fonts = [self.title_font, self.body_font, self.hint_font]
        self.hicon = self._load_icon()

        self.brush = win32gui.CreateSolidBrush(win32api.RGB(*COLOR_BG))
        wc = win32gui.WNDCLASS()
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "RotateScreenSplash"
        wc.lpfnWndProc = self._wnd_proc
        wc.hbrBackground = self.brush
        try:
            win32gui.RegisterClass(wc)
        except Exception:
            pass

        work = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0):
            x = work.right - SPLASH_WIDTH - 16
            y = work.bottom - SPLASH_HEIGHT - 16
        else:
            x = win32api.GetSystemMetrics(0) - SPLASH_WIDTH - 16
            y = win32api.GetSystemMetrics(1) - SPLASH_HEIGHT - 64
        self.hwnd = win32gui.CreateWindowEx(
            win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE,
            wc.lpszClassName,
            "",
            win32con.WS_POPUP,
            x,
            y,
            SPLASH_WIDTH,
            SPLASH_HEIGHT,
            0,
            0,
            wc.hInstance,
            None,
        )
        region = win32gui.CreateRoundRectRgn(0, 0, SPLASH_WIDTH + 1, SPLASH_HEIGHT + 1, 18, 18)
        win32gui.SetWindowRgn(self.hwnd, region, True)
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE)
        _user32.SetTimer(self.hwnd, IDT_SPLASH, SPLASH_MS, None)

    def _paint(self, hwnd) -> None:
        hdc, ps = win32gui.BeginPaint(hwnd)
        try:
            win32gui.FillRect(hdc, (0, 0, SPLASH_WIDTH, SPLASH_HEIGHT), self.brush)
            win32gui.SetBkMode(hdc, win32con.TRANSPARENT)
            line_flags = win32con.DT_LEFT | win32con.DT_SINGLELINE | win32con.DT_NOPREFIX
            if self.hicon:
                win32gui.DrawIconEx(hdc, 20, 42, self.hicon, 48, 48, 0, None, 3)
                text_x = 84
            else:
                text_x = 20
            win32gui.SelectObject(hdc, self.title_font)
            win32gui.SetTextColor(hdc, win32api.RGB(255, 255, 255))
            win32gui.DrawText(hdc, "Rotate Screen is running", -1, (text_x, 20, SPLASH_WIDTH - 20, 48), line_flags)
            win32gui.SelectObject(hdc, self.body_font)
            win32gui.DrawText(hdc, self.body, -1, (text_x, 52, SPLASH_WIDTH - 20, 74), line_flags)
            win32gui.SelectObject(hdc, self.hint_font)
            win32gui.SetTextColor(hdc, win32api.RGB(*COLOR_HINT))
            win32gui.DrawText(
                hdc,
                self.hint,
                -1,
                (text_x, 78, SPLASH_WIDTH - 20, 120),
                win32con.DT_LEFT | win32con.DT_WORDBREAK | win32con.DT_NOPREFIX,
            )
        finally:
            win32gui.EndPaint(hwnd, ps)

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == win32con.WM_ERASEBKGND:
            win32gui.FillRect(wparam, (0, 0, SPLASH_WIDTH, SPLASH_HEIGHT), self.brush)
            return 1
        if msg == win32con.WM_PAINT:
            self._paint(hwnd)
            return 0
        if msg == win32con.WM_TIMER and wparam == IDT_SPLASH:
            _user32.KillTimer(hwnd, IDT_SPLASH)
            try:
                win32gui.AnimateWindow(hwnd, 250, 0x00010000 | 0x00080000)
            except Exception:
                pass
            win32gui.DestroyWindow(hwnd)
            return 0
        if msg == win32con.WM_LBUTTONUP:
            win32gui.DestroyWindow(hwnd)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def close(self) -> None:
        if self.hwnd:
            try:
                win32gui.DestroyWindow(self.hwnd)
            except Exception:
                pass
            self.hwnd = None
        if self.hicon:
            try:
                win32gui.DestroyIcon(self.hicon)
            except Exception:
                pass
            self.hicon = None
        for font in self.fonts:
            try:
                win32gui.DeleteObject(font)
            except Exception:
                pass
        self.fonts = []
        if self.brush:
            try:
                win32gui.DeleteObject(self.brush)
            except Exception:
                pass
            self.brush = None


def run_hotkey_loop(silent: bool = False) -> None:
    mutex = acquire_instance_mutex()
    if mutex is None:
        sys.exit(0)

    settings = load_settings()
    _ACTIVE_SETTINGS.update(settings)

    try:
        modifiers, vk, label = hotkey_from_settings(settings)
    except ValueError as exc:
        show_error(f"Invalid hotkey setting:\n{exc}\n\nRun settings.bat to fix it.")
        sys.exit(1)

    user32 = ctypes.windll.user32
    if not user32.RegisterHotKey(None, HOTKEY_ID, modifiers | MOD_NOREPEAT, vk):
        log_event(f"hotkey registration failed for {label}")
        show_error(
            f"Could not register {label}.\n"
            "Another program is probably using it.\n\n"
            "Run settings.bat and choose a different hotkey."
        )
        sys.exit(1)

    log_event(f"started; hotkey={label}; tray={settings['tray']}")
    print(f"rotate_screen listening. Press {label} to cycle. Close this window to exit.")
    if settings["tray"]:
        print("Tray icon active: right-click it for displays, settings and exit.")

    def do_rotate(display, source: str) -> None:
        if settings.get("beep", True):
            beep(880, 80)
        try:
            new_deg = rotate_display(display, settings)
        except Exception as exc:
            log_event(f"{source} failed: {exc}")
            show_error(f"Could not rotate the display:\n{exc}")
            return
        if new_deg is None:
            print(f"{source} failed", file=sys.stderr)
            return
        log_event(f"{source}: {display.device} -> {new_deg}deg")
        print(f"{source} -> {new_deg}deg")

    def rotate_primary(source: str) -> None:
        try:
            display = get_primary_display()
        except DisplayError as exc:
            log_event(f"{source} failed: {exc}")
            show_error(str(exc))
            return
        do_rotate(display, source)

    tray = None
    if settings["tray"]:
        try:
            tray = TrayApp(
                settings,
                on_rotate_primary=lambda: rotate_primary(label),
                on_rotate_display=lambda display: do_rotate(display, label),
            )
        except Exception as exc:
            log_event(f"tray icon unavailable: {exc}")

    splash = None
    if not silent:
        try:
            splash = SplashWindow(settings)
        except Exception as exc:
            log_event(f"startup notice unavailable: {exc}")

    try:
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                rotate_primary(label)
            elif msg.message == WM_DISPLAYCHANGE:
                log_event("display configuration changed")
                try:
                    primary = get_primary_display()
                except DisplayError as exc:
                    log_event(f"primary display unavailable: {exc}")
                else:
                    log_event(f"primary display is now {primary.device}")
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    finally:
        if splash is not None:
            splash.close()
        if tray is not None:
            tray.close()
        user32.UnregisterHotKey(None, HOTKEY_ID)
        log_event("stopped")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cycle display orientation with a global hotkey.")
    parser.add_argument(
        "--version", action="version", version=f"Rotate Screen {__version__}"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cycle", action="store_true", help="Rotate the primary display once and exit.")
    group.add_argument("--status", action="store_true", help="List displays and orientations, then exit.")
    group.add_argument(
        "--rotate",
        type=int,
        metavar="INDEX",
        help="Rotate display INDEX (from --status) once and exit.",
    )
    parser.add_argument(
        "--silent",
        action="store_true",
        help="Start without the 5-second startup notice (used for autostart).",
    )
    args = parser.parse_args()

    if args.status:
        show_status()
        return

    settings = load_settings()
    _ACTIVE_SETTINGS.update(settings)

    if args.cycle:
        try:
            result = rotate_once(settings, show_errors=False)
        except DisplayError as exc:
            print(f"Rotation failed: {exc}", file=sys.stderr)
            sys.exit(3)
        if result is None:
            sys.exit(3)
        print(result)
        return

    if args.rotate is not None:
        displays = get_displays()
        if not 0 <= args.rotate < len(displays):
            print(f"Display index out of range (0-{max(len(displays) - 1, 0)}).", file=sys.stderr)
            sys.exit(2)
        result = rotate_display(displays[args.rotate], settings, show_errors=False)
        if result is None:
            sys.exit(3)
        print(result)
        return

    run_hotkey_loop(silent=args.silent)


if __name__ == "__main__":
    main()
