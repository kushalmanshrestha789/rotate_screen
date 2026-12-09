"""First-party Windows display rotation engine.

Wraps ``EnumDisplayDevicesW``, ``EnumDisplaySettingsExW`` and
``ChangeDisplaySettingsExW`` with real error checking so a rejected mode is
reported instead of silently pretending success. Windows-only.
"""

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass

ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004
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
DEGREES_TO_DMDO = {degrees: dmdo for dmdo, degrees in DMDO_TO_DEGREES.items()}
DISP_CHANGE_NAMES = {
    DISP_CHANGE_SUCCESSFUL: "DISP_CHANGE_SUCCESSFUL",
    DISP_CHANGE_RESTART: "DISP_CHANGE_RESTART",
    DISP_CHANGE_FAILED: "DISP_CHANGE_FAILED",
    DISP_CHANGE_BADMODE: "DISP_CHANGE_BADMODE",
    DISP_CHANGE_NOTUPDATED: "DISP_CHANGE_NOTUPDATED",
    DISP_CHANGE_BADPARAM: "DISP_CHANGE_BADPARAM",
    DISP_CHANGE_BADFLAGS: "DISP_CHANGE_BADFLAGS",
}


class DisplayError(Exception):
    """Raised when displays cannot be enumerated."""


class RotationError(Exception):
    """Raised when Windows rejects an orientation change."""

    def __init__(self, device: str, code: int, message: str):
        self.device = device
        self.code = code
        super().__init__(message)


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


class _POINTL(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _DevModePrint(ctypes.Structure):
    _fields_ = [
        ("dmOrientation", wintypes.SHORT),
        ("dmPaperSize", wintypes.SHORT),
        ("dmPaperLength", wintypes.SHORT),
        ("dmPaperWidth", wintypes.SHORT),
        ("dmScale", wintypes.SHORT),
        ("dmCopies", wintypes.SHORT),
        ("dmDefaultSource", wintypes.SHORT),
        ("dmPrintQuality", wintypes.SHORT),
    ]


class _DevModeDisplay(ctypes.Structure):
    _fields_ = [
        ("dmPosition", _POINTL),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
    ]


class _DevModeUnion(ctypes.Union):
    _anonymous_ = ("print", "display")
    _fields_ = [("print", _DevModePrint), ("display", _DevModeDisplay)]


class _DisplayFlags(ctypes.Union):
    _fields_ = [("dmDisplayFlags", wintypes.DWORD), ("dmNup", wintypes.DWORD)]


class DEVMODEW(ctypes.Structure):
    _anonymous_ = ("_mode", "_flags")
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("_mode", _DevModeUnion),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("_flags", _DisplayFlags),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class Display:
    device: str
    description: str
    is_primary: bool
    current_orientation: int


class WindowsApi:
    """Thin ctypes wrapper; substitute a fake in tests."""

    def __init__(self):
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.EnumDisplayDevicesW.restype = wintypes.BOOL
        self.user32.EnumDisplayDevicesW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.POINTER(DISPLAY_DEVICEW),
            wintypes.DWORD,
        ]
        self.user32.EnumDisplaySettingsExW.restype = wintypes.BOOL
        self.user32.EnumDisplaySettingsExW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.POINTER(DEVMODEW),
            wintypes.DWORD,
        ]
        self.user32.ChangeDisplaySettingsExW.restype = wintypes.LONG
        self.user32.ChangeDisplaySettingsExW.argtypes = [
            wintypes.LPCWSTR,
            ctypes.POINTER(DEVMODEW),
            wintypes.HWND,
            wintypes.DWORD,
            wintypes.LPVOID,
        ]

    def enum_display_devices(self, index: int):
        device = DISPLAY_DEVICEW()
        device.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        if not self.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
            return None
        return device

    def enum_display_settings(self, device_name: str):
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        if not self.user32.EnumDisplaySettingsExW(
            device_name, ENUM_CURRENT_SETTINGS, ctypes.byref(mode), 0
        ):
            return None
        return mode

    def change_display_settings(self, device_name: str, mode: DEVMODEW, flags: int = CDS_UPDATEREGISTRY) -> int:
        return self.user32.ChangeDisplaySettingsExW(
            device_name, ctypes.byref(mode), None, flags, None
        )


_DEFAULT_API = None


def _resolve_api(api):
    global _DEFAULT_API
    if api is not None:
        return api
    if _DEFAULT_API is None:
        _DEFAULT_API = WindowsApi()
    return _DEFAULT_API


def get_displays(api=None) -> list[Display]:
    api = _resolve_api(api)
    displays = []
    index = 0
    while True:
        device = api.enum_display_devices(index)
        index += 1
        if device is None:
            break
        if not device.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP:
            continue
        mode = api.enum_display_settings(device.DeviceName)
        orientation = 0
        if mode is not None:
            orientation = DMDO_TO_DEGREES.get(mode.dmDisplayOrientation, 0)
        displays.append(
            Display(
                device=device.DeviceName,
                description=device.DeviceString,
                is_primary=bool(device.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE),
                current_orientation=orientation,
            )
        )
    return displays


def get_primary_display(api=None) -> Display:
    displays = get_displays(api)
    if not displays:
        raise DisplayError("No active displays found.")
    for display in displays:
        if display.is_primary:
            return display
    return displays[0]


def _wait_for_orientation(device: str, degrees: int, api, sleep) -> bool:
    target = DEGREES_TO_DMDO[degrees]
    for _ in range(10):
        mode = api.enum_display_settings(device)
        if mode is not None and mode.dmDisplayOrientation == target:
            return True
        sleep(0.1)
    return False


def rotate_to(display: Display, degrees: int, api=None, sleep=time.sleep) -> int:
    if degrees not in DEGREES_TO_DMDO:
        raise ValueError(f"Unsupported orientation {degrees}; use 0, 90, 180 or 270.")
    api = _resolve_api(api)
    mode = api.enum_display_settings(display.device)
    if mode is None:
        raise RotationError(
            display.device,
            DISP_CHANGE_BADMODE,
            f"{display.device}: could not read the current display mode.",
        )

    mode.dmSize = ctypes.sizeof(DEVMODEW)
    mode.dmFields = DM_DISPLAYORIENTATION
    mode.dmDisplayOrientation = DEGREES_TO_DMDO[degrees]
    code = api.change_display_settings(display.device, mode)

    if code == DISP_CHANGE_BADMODE and degrees in (90, 270):
        mode.dmPelsWidth, mode.dmPelsHeight = mode.dmPelsHeight, mode.dmPelsWidth
        mode.dmFields = DM_DISPLAYORIENTATION | DM_PELSWIDTH | DM_PELSHEIGHT
        code = api.change_display_settings(display.device, mode)

    if code != DISP_CHANGE_SUCCESSFUL:
        name = DISP_CHANGE_NAMES.get(code, "UNKNOWN")
        raise RotationError(
            display.device,
            code,
            f"{display.device}: rotating to {degrees} deg failed with {name} ({code}).",
        )

    _wait_for_orientation(display.device, degrees, api, sleep)
    return degrees
