import struct
import unittest
import zlib

from kitctl import pjob


def decode(png: bytes):
    w, h = struct.unpack(">II", png[16:24])
    i, idat = 8, b""
    while i < len(png):
        n = struct.unpack(">I", png[i:i + 4])[0]
        if png[i + 4:i + 8] == b"IDAT":
            idat += png[i + 8:i + 8 + n]
        i += 12 + n
    raw = zlib.decompress(idat)
    rows = [raw[r * (w * 4 + 1) + 1:(r + 1) * (w * 4 + 1)] for r in range(h)]
    return w, h, rows


class XrayTest(unittest.TestCase):
    def test_demo_job_side_view(self):
        data = pjob.demo_job()
        idx = pjob.index(data)
        png, h = pjob.xray(data, idx)
        w, rows_n, rows = decode(png)
        self.assertEqual(w, 240)
        self.assertEqual(rows_n, round(idx["height_mm"] / pjob.XRAY_ROW_MM))
        self.assertAlmostEqual(h, rows_n * pjob.XRAY_ROW_MM)
        alpha = lambda row, x_mm: row[(int((x_mm + 60) * 2)) * 4 + 3]
        bottom = rows[-1]
        self.assertGreater(alpha(bottom, 45), 0)    # Gehäuse x 20–70 mm
        self.assertEqual(alpha(bottom, -30), 0)     # links davon nichts
        self.assertEqual(alpha(bottom, 10), 0)


if __name__ == "__main__":
    unittest.main()
