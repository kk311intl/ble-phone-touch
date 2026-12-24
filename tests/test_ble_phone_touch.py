"""Reports sent to the phone and the command line. Bluetooth itself is not touched."""
import io
import struct
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ble_phone_touch as touch


class Reports(unittest.TestCase):
    def test_descriptor_and_report_sizes_agree(self):
        self.assertEqual(list(touch.SIZES), [1, 2, 4, 3], "phones remember handles in this order")
        for kind in ("iphone", "android"):
            messages = [{"touch": [[0, 1, 5000, 10000], [1, 1, 0, 0]]}, {"touch": []}, {"text": "aZ~ 9"},
                        *({"key": name} for name in ("home", "recent", "enter", "left"))]
            for message in messages:
                rows = touch.reports(message, kind)
                self.assertTrue(rows, message)
                for report, data, _wait in rows:
                    self.assertEqual(len(data), touch.SIZES[report])
                if "touch" not in message:
                    self.assertFalse(any(rows[-1][1]), "keys are always released")

    def test_touch_layout(self):
        self.assertEqual(touch.contacts([[1, 1, 10000, 2]]), bytes(6) + struct.pack("<BBHH", 1, 2, 10000, 2) + b"\x01")
        self.assertEqual(touch.contacts([]), bytes(13))

    def test_buttons_depend_on_the_phone(self):
        self.assertEqual(touch.reports({"key": "back"}, "iphone"), [])
        self.assertEqual(touch.reports({"key": "back"}, "android")[0][1], b"\x02")

    def test_disconnect_command(self):
        self.assertEqual(touch.goodbye(1, "AA:BB:CC:DD:EE:01", "public"), bytes.fromhex("140001000700" "01eeddccbbaa" "01"))
        self.assertEqual(touch.goodbye(0, "AA:BB:CC:DD:EE:01", "random")[-1], 2)


class Options(unittest.TestCase):
    def test_options(self):
        self.assertEqual(touch.options(["iphone"]), {"kind": "iphone", "peer": None, "name": "Phone Touch", "known": []})
        chosen = touch.options(["android", "--peer", "aa:bb:cc:dd:ee:01", "--refuse", "AA:BB:CC:DD:EE:02"])
        self.assertEqual((chosen["peer"], chosen["known"]), ("AA:BB:CC:DD:EE:01", ["AA:BB:CC:DD:EE:02"]))
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            touch.options(["iphone", "--peer", "phone"])


if __name__ == "__main__":
    unittest.main()
