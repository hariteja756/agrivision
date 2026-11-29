import unittest

from PIL import Image, ImageDraw

from leaf_validation import is_likely_leaf


class LeafValidationTests(unittest.TestCase):
    def test_accepts_green_leaf_like_image(self):
        image = Image.new("RGB", (224, 224), "#f4f4f4")
        draw = ImageDraw.Draw(image)
        draw.ellipse((36, 16, 188, 208), fill="#347a35")
        draw.line((55, 193, 169, 32), fill="#9fc76b", width=4)

        self.assertTrue(is_likely_leaf(image))

    def test_accepts_brown_leaf_like_image(self):
        image = Image.new("RGB", (224, 224), "#f4f4f4")
        draw = ImageDraw.Draw(image)
        draw.ellipse((36, 16, 188, 208), fill="#80512f")
        draw.line((55, 193, 169, 32), fill="#c69a68", width=4)

        self.assertTrue(is_likely_leaf(image))

    def test_rejects_unrelated_blue_image(self):
        image = Image.new("RGB", (224, 224), "#659bd1")
        draw = ImageDraw.Draw(image)
        draw.ellipse((35, 40, 190, 170), fill="#eeeeee")

        self.assertFalse(is_likely_leaf(image))

    def test_rejects_uniform_green_image(self):
        image = Image.new("RGB", (224, 224), "#347a35")

        self.assertFalse(is_likely_leaf(image))


if __name__ == "__main__":
    unittest.main()
