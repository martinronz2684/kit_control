import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import tempfile  # noqa: E402
os.environ.setdefault("KIT_STATE_DIR", tempfile.mkdtemp(prefix="kitd-test-"))

from kitctl.client import Kit  # noqa: E402
from kitd import server  # noqa: E402
from kitd.demo import DemoTransport  # noqa: E402


class CoolingTest(unittest.TestCase):
    def test_cooling_time_and_end_are_recorded(self):
        t = DemoTransport()
        w = server.KitWorker()
        w.kit = Kit(t)
        w._set(connected=True)
        t.printing = True
        w._poll()
        self.assertEqual(w.snapshot()["state"], 8)
        # Druck fertig belichtet -> Kühlt ab; Schicht und Prozent bleiben stehen
        t.printing, t.cool_until = False, time.time() + 60
        w._set(layer=680, percent=100)
        w.refresh_soon("state", "print")
        w._poll()
        st = w.snapshot()
        self.assertEqual(st["state"], 9)
        self.assertTrue(st["cool_since"])
        self.assertEqual(st["percent"], 100)
        # Kit meldet bereit -> Dauer und Temperaturen werden festgehalten
        w._set(cool_since=st["cool_since"] - 3600)
        t.cool_until = 0
        w.refresh_soon("state")
        w._poll()
        st = w.snapshot()
        self.assertEqual(st["state"], 1)
        self.assertIsNone(st["cool_since"])
        self.assertGreaterEqual(st["last_cool"]["s"], 3600)
        self.assertEqual(st["last_cool"]["state"], 1)


if __name__ == "__main__":
    unittest.main()
