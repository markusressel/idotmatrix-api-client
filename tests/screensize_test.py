from idotmatrix.screensize import ScreenSize
from tests import TestBase


class TestScreenSize(TestBase):

    def test_square_sizes_keep_their_values(self):
        self.assertEqual((16, 16), ScreenSize.SIZE_16x16.value)
        self.assertEqual((32, 32), ScreenSize.SIZE_32x32.value)
        self.assertEqual((64, 64), ScreenSize.SIZE_64x64.value)

    def test_value_is_width_and_height(self):
        # the name is rows x columns, like the device calls it, the value is (width, height)
        self.assertEqual((48, 24), ScreenSize.SIZE_24x48.value)
        self.assertEqual(48, ScreenSize.SIZE_24x48.width)
        self.assertEqual(24, ScreenSize.SIZE_24x48.height)

    def test_width_and_height_of_square_sizes(self):
        for size in (ScreenSize.SIZE_16x16, ScreenSize.SIZE_32x32, ScreenSize.SIZE_64x64):
            with self.subTest(size=size.name):
                self.assertEqual(size.value, (size.width, size.height))
