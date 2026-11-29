import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from tools.make_bootanimation import create_bootanimation


class BootAnimationTests(unittest.TestCase):
    def test_creates_android_bootanimation_archive(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "bootanimation.zip"
            create_bootanimation(output, width=180, height=400, frame_count=3, fps=12)

            with zipfile.ZipFile(output) as archive:
                self.assertEqual(
                    archive.read("desc.txt").decode(),
                    "180 400 12\np 0 0 part0\n",
                )
                frame_names = sorted(name for name in archive.namelist() if name.endswith(".png"))
                self.assertEqual(frame_names, [
                    "part0/00000.png",
                    "part0/00001.png",
                    "part0/00002.png",
                ])
                with archive.open(frame_names[0]) as frame_file:
                    with Image.open(frame_file) as frame:
                        self.assertEqual(frame.size, (180, 400))

    def test_rejects_nonpositive_dimensions_or_timing(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "bootanimation.zip"
            for options in (
                {"width": 0},
                {"height": 0},
                {"frame_count": 0},
                {"fps": 0},
            ):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    create_bootanimation(output, **options)


if __name__ == "__main__":
    unittest.main()
