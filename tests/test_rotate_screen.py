import importlib.util
import json
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "rotate_screen.pyw"
sys.path.insert(0, str(SRC.parent))

loader = SourceFileLoader("rotate_screen", str(SRC))
spec = importlib.util.spec_from_loader("rotate_screen", loader)
app = importlib.util.module_from_spec(spec)
loader.exec_module(app)


class KeyToVkTests(unittest.TestCase):
    def test_letters_and_digits(self):
        self.assertEqual(app.key_to_vk("a"), 0x41)
        self.assertEqual(app.key_to_vk("Z"), 0x5A)
        self.assertEqual(app.key_to_vk("5"), 0x35)

    def test_function_keys(self):
        self.assertEqual(app.key_to_vk("f1"), 0x70)
        self.assertEqual(app.key_to_vk("F24"), 0x87)

    def test_rejects_unknown_keys(self):
        for key in ("", "Enter", "F25", "AB"):
            with self.assertRaises(ValueError):
                app.key_to_vk(key)


class HotkeyTests(unittest.TestCase):
    def settings(self, **hotkey):
        base = {"ctrl": False, "alt": True, "shift": False, "win": False, "key": "E"}
        base.update(hotkey)
        return {"hotkey": base}

    def test_default(self):
        modifiers, vk, label = app.hotkey_from_settings(self.settings())
        self.assertEqual(modifiers, app.MOD_ALT)
        self.assertEqual(vk, ord("E"))
        self.assertEqual(label, "Alt+E")

    def test_all_modifiers_label_order(self):
        _, _, label = app.hotkey_from_settings(
            self.settings(ctrl=True, alt=True, shift=True, win=True, key="f9")
        )
        self.assertEqual(label, "Ctrl+Alt+Shift+Win+F9")

    def test_requires_modifier(self):
        with self.assertRaises(ValueError):
            app.hotkey_from_settings(self.settings(alt=False))

    def test_label_falls_back_for_invalid_settings(self):
        self.assertEqual(app.hotkey_label(self.settings(alt=False)), "the hotkey")


class NextOrientationTests(unittest.TestCase):
    def test_full_cycle_forward(self):
        settings = {"cycle": "full", "reverse": False}
        self.assertEqual(app.next_orientation(0, settings), 90)
        self.assertEqual(app.next_orientation(90, settings), 180)
        self.assertEqual(app.next_orientation(180, settings), 270)
        self.assertEqual(app.next_orientation(270, settings), 0)

    def test_full_cycle_reverse(self):
        settings = {"cycle": "full", "reverse": True}
        self.assertEqual(app.next_orientation(0, settings), 270)
        self.assertEqual(app.next_orientation(270, settings), 180)

    def test_toggle(self):
        settings = {"cycle": "toggle", "reverse": False}
        self.assertEqual(app.next_orientation(0, settings), 90)
        self.assertEqual(app.next_orientation(90, settings), 0)
        self.assertEqual(app.next_orientation(180, settings), 90)
        self.assertEqual(app.next_orientation(270, settings), 0)

    def test_unexpected_current_returns_first_step(self):
        settings = {"cycle": "full", "reverse": False}
        self.assertEqual(app.next_orientation(45, settings), 0)
        self.assertEqual(app.next_orientation(-90, settings), 0)


class LoadSettingsTests(unittest.TestCase):
    def test_missing_file_returns_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = app.load_settings(Path(tmp) / "missing.json")
        self.assertEqual(settings, app.DEFAULT_SETTINGS)

    def test_reads_full_settings_with_bom(self):
        payload = {
            "hotkey": {"ctrl": True, "alt": False, "shift": False, "win": True, "key": "f8"},
            "beep": False,
            "reverse": True,
            "cycle": "toggle",
            "log": True,
            "tray": False,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("\ufeff" + json.dumps(payload), encoding="utf-8")
            settings = app.load_settings(path)
        self.assertEqual(settings["hotkey"], {"ctrl": True, "alt": False, "shift": False, "win": True, "key": "F8"})
        self.assertFalse(settings["beep"])
        self.assertTrue(settings["reverse"])
        self.assertEqual(settings["cycle"], "toggle")
        self.assertTrue(settings["log"])
        self.assertFalse(settings["tray"])

    def test_ignores_invalid_values(self):
        payload = {
            "hotkey": {"ctrl": "yes", "alt": True, "shift": False, "win": False, "key": ""},
            "beep": "no",
            "reverse": 1,
            "cycle": "bogus",
            "log": None,
            "tray": "yes",
            "extra": 42,
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            settings = app.load_settings(path)
        self.assertEqual(settings, app.DEFAULT_SETTINGS)

    def test_invalid_json_returns_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("{not json", encoding="utf-8")
            settings = app.load_settings(path)
        self.assertEqual(settings, app.DEFAULT_SETTINGS)


class StartupTests(unittest.TestCase):
    def test_startup_command_starts_silent(self):
        self.assertTrue(app.startup_command().endswith(" --silent"))

    def test_splash_duration_is_five_seconds(self):
        self.assertEqual(app.SPLASH_MS, 5000)


class IconAssetTests(unittest.TestCase):
    def test_icon_is_valid_ico_with_expected_sizes(self):
        data = (ROOT / "assets" / "rotate-screen.ico").read_bytes()
        self.assertEqual(data[:4], b"\x00\x00\x01\x00")
        count = int.from_bytes(data[4:6], "little")
        self.assertEqual(count, 6)
        sizes = set()
        offset = 6
        for _ in range(count):
            width = data[offset] or 256
            height = data[offset + 1] or 256
            sizes.add((width, height))
            offset += 16
        self.assertEqual(sizes, {(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)})


if __name__ == "__main__":
    unittest.main()
