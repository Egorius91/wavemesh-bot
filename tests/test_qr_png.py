import unittest

import png
import qrcode

from bot.utils.key_generator import generate_qr_code


class QRCodeTests(unittest.TestCase):
    def test_png_preserves_payload_modules_and_quiet_zone(self):
        for data in ("https://pay.example.invalid/checkout?id=123&mode=qr",
                     "https://sub.example.invalid/n/" + "a1b2c3" * 24):
            with self.subTest(data=data):
                expected = qrcode.QRCode(
                    version=1, error_correction=qrcode.constants.ERROR_CORRECT_L,
                    box_size=10, border=4,
                )
                expected.add_data(data)
                expected.make(fit=True)
                matrix = expected.get_matrix()

                width, height, rows, info = png.Reader(bytes=generate_qr_code(data)).read()
                self.assertEqual((width, height), (len(matrix) * 10,) * 2)
                self.assertEqual((info["planes"], info["bitdepth"]), (1, 1))
                rows = iter(rows)
                for modules in matrix:
                    pixels = bytes(int(not dark) for dark in modules for _ in range(10))
                    for _ in range(10):
                        self.assertEqual(bytes(next(rows)), pixels)
                self.assertIsNone(next(rows, None))
