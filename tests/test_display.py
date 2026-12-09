import ctypes
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import display


def make_device(name, description="Monitor", primary=False, attached=True):
    device = display.DISPLAY_DEVICEW()
    device.cb = ctypes.sizeof(display.DISPLAY_DEVICEW)
    device.DeviceName = name
    device.DeviceString = description
    device.StateFlags = 0
    if attached:
        device.StateFlags |= display.DISPLAY_DEVICE_ATTACHED_TO_DESKTOP
    if primary:
        device.StateFlags |= display.DISPLAY_DEVICE_PRIMARY_DEVICE
    return device


def make_mode(orientation=0, width=1920, height=1080):
    mode = display.DEVMODEW()
    mode.dmSize = ctypes.sizeof(display.DEVMODEW)
    mode.dmDisplayOrientation = orientation
    mode.dmPelsWidth = width
    mode.dmPelsHeight = height
    return mode


def clone_mode(mode):
    return display.DEVMODEW.from_buffer_copy(bytes(mode))


class FakeApi:
    def __init__(self, devices, modes):
        self.devices = devices
        self.modes = modes
        self.change_results = []
        self.changes = []
        self.mode_reads = 0
        self.apply_on_success = True

    def enum_display_devices(self, index):
        if 0 <= index < len(self.devices):
            return self.devices[index]
        return None

    def enum_display_settings(self, device_name):
        self.mode_reads += 1
        mode = self.modes.get(device_name)
        return clone_mode(mode) if mode is not None else None

    def change_display_settings(self, device_name, mode, flags=display.CDS_UPDATEREGISTRY):
        self.changes.append((device_name, clone_mode(mode), flags))
        result = (
            self.change_results.pop(0)
            if self.change_results
            else display.DISP_CHANGE_SUCCESSFUL
        )
        if result == display.DISP_CHANGE_SUCCESSFUL and self.apply_on_success:
            self.modes[device_name].dmDisplayOrientation = mode.dmDisplayOrientation
        return result


class OrientationMappingTests(unittest.TestCase):
    def test_dmdo_maps_to_degrees(self):
        self.assertEqual(display.DMDO_TO_DEGREES, {0: 0, 1: 90, 2: 180, 3: 270})

    def test_get_displays_reads_orientation(self):
        devices = [
            make_device(r"\\.\DISPLAY1", primary=True),
            make_device(r"\\.\DISPLAY2"),
        ]
        modes = {
            r"\\.\DISPLAY1": make_mode(1),
            r"\\.\DISPLAY2": make_mode(3),
        }
        displays = display.get_displays(FakeApi(devices, modes))
        self.assertEqual([item.current_orientation for item in displays], [90, 270])


class DisplaySelectionTests(unittest.TestCase):
    def test_ignores_detached_displays(self):
        devices = [make_device("A", attached=False), make_device("B")]
        api = FakeApi(devices, {"B": make_mode()})
        displays = display.get_displays(api)
        self.assertEqual([item.device for item in displays], ["B"])

    def test_prefers_primary_display(self):
        devices = [make_device("A"), make_device("B", primary=True)]
        api = FakeApi(devices, {"A": make_mode(), "B": make_mode()})
        self.assertEqual(display.get_primary_display(api).device, "B")

    def test_falls_back_to_first_display(self):
        api = FakeApi([make_device("A")], {"A": make_mode()})
        self.assertEqual(display.get_primary_display(api).device, "A")

    def test_no_displays_raises_display_error(self):
        with self.assertRaises(display.DisplayError):
            display.get_primary_display(FakeApi([], {}))


class DevModeStructTests(unittest.TestCase):
    def test_size_matches_windows_devmode(self):
        self.assertEqual(ctypes.sizeof(display.DEVMODEW), 220)

    def test_orientation_round_trips(self):
        mode = display.DEVMODEW()
        mode.dmDisplayOrientation = 3
        self.assertEqual(mode.dmDisplayOrientation, 3)


class RotateToTests(unittest.TestCase):
    device_name = r"\\.\DISPLAY1"

    def setUp(self):
        self.api = FakeApi(
            [make_device(self.device_name, primary=True)],
            {self.device_name: make_mode()},
        )
        self.display = display.Display(self.device_name, "Monitor", True, 0)

    def rotate(self, degrees):
        return display.rotate_to(
            self.display, degrees, api=self.api, sleep=lambda seconds: None
        )

    def test_success_sets_only_orientation(self):
        result = self.rotate(90)
        self.assertEqual(result, 90)
        self.assertEqual(len(self.api.changes), 1)
        device_name, mode, flags = self.api.changes[0]
        self.assertEqual(device_name, self.device_name)
        self.assertEqual(flags, display.CDS_UPDATEREGISTRY)
        self.assertEqual(mode.dmFields, display.DM_DISPLAYORIENTATION)
        self.assertEqual(mode.dmDisplayOrientation, 1)

    def test_bad_mode_retries_with_swapped_size(self):
        self.api.change_results = [
            display.DISP_CHANGE_BADMODE,
            display.DISP_CHANGE_SUCCESSFUL,
        ]
        self.assertEqual(self.rotate(270), 270)
        self.assertEqual(len(self.api.changes), 2)
        _, retry, _ = self.api.changes[1]
        self.assertEqual(
            retry.dmFields,
            display.DM_DISPLAYORIENTATION
            | display.DM_PELSWIDTH
            | display.DM_PELSHEIGHT,
        )
        self.assertEqual(retry.dmPelsWidth, 1080)
        self.assertEqual(retry.dmPelsHeight, 1920)
        self.assertEqual(retry.dmDisplayOrientation, 3)

    def test_failure_raises_rotation_error_with_code_name(self):
        self.api.change_results = [display.DISP_CHANGE_BADMODE]
        with self.assertRaises(display.RotationError) as caught:
            self.rotate(0)
        self.assertEqual(caught.exception.device, self.device_name)
        self.assertEqual(caught.exception.code, display.DISP_CHANGE_BADMODE)
        self.assertIn("DISP_CHANGE_BADMODE", str(caught.exception))

    def test_unreadable_mode_raises_rotation_error(self):
        api = FakeApi([make_device(self.device_name)], {})
        with self.assertRaises(display.RotationError):
            display.rotate_to(
                self.display, 90, api=api, sleep=lambda seconds: None
            )

    def test_confirmation_poll_is_bounded(self):
        self.api.apply_on_success = False
        sleeps = []
        self.assertEqual(
            display.rotate_to(
                self.display, 90, api=self.api, sleep=sleeps.append
            ),
            90,
        )
        self.assertLessEqual(len(sleeps), 10)
        self.assertLessEqual(self.api.mode_reads, 11)


if __name__ == "__main__":
    unittest.main()
