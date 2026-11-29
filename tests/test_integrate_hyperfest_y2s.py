import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from tools.integrate_hyperfest_y2s import (
    ANIMATION_ASSET,
    FRAMEWORK_OVERLAY,
    PRODUCT_TEMPLATE,
    integrate,
)


class IntegrateHyperFestProductTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        device_dir = self.root / "device/samsung/y2s"
        device_dir.mkdir(parents=True)
        (device_dir / "lineage_y2s.mk").write_text("PRODUCT_NAME := lineage_y2s\n")
        self.products_file = device_dir / "AndroidProducts.mk"
        self.products_file.write_text(
            "PRODUCT_MAKEFILES := \\\n"
            "    $(LOCAL_DIR)/lineage_y2s.mk\n"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_framework_animation_resources_are_valid_xml(self):
        animation_names = {
            "activity_open_enter.xml",
            "activity_open_exit.xml",
            "activity_close_enter.xml",
            "activity_close_exit.xml",
        }
        found = {
            path.name
            for path in (
                FRAMEWORK_OVERLAY / "frameworks/base/core/res/res/anim"
            ).glob("*.xml")
        }
        self.assertEqual(found, animation_names)
        for path in FRAMEWORK_OVERLAY.rglob("*.xml"):
            with self.subTest(path=path):
                ElementTree.parse(path)

    def test_adds_product_target_and_animation_idempotently(self):
        integrate(self.root)
        first_result = self.products_file.read_text()
        integrate(self.root)

        self.assertEqual(self.products_file.read_text(), first_result)
        self.assertIn("$(LOCAL_DIR)/hyperfest_y2s.mk", first_result)
        self.assertIn("hyperfest_y2s-userdebug", first_result)
        self.assertEqual(
            (self.root / "device/samsung/y2s/hyperfest_y2s.mk").read_bytes(),
            PRODUCT_TEMPLATE.read_bytes(),
        )
        self.assertEqual(
            (self.root / "vendor/hyperfest/media/bootanimation.zip").read_bytes(),
            ANIMATION_ASSET.read_bytes(),
        )
        self.assertIn(
            "PRODUCT_PACKAGE_OVERLAYS",
            (self.root / "device/samsung/y2s/hyperfest_y2s.mk").read_text(),
        )
        for overlay_file in FRAMEWORK_OVERLAY.rglob("*"):
            if overlay_file.is_file():
                installed_file = (
                    self.root / "vendor/hyperfest/overlay" / overlay_file.relative_to(FRAMEWORK_OVERLAY)
                )
                self.assertEqual(installed_file.read_bytes(), overlay_file.read_bytes())

    def test_refuses_to_overwrite_a_custom_product_file(self):
        product = self.root / "device/samsung/y2s/hyperfest_y2s.mk"
        product.write_text("custom content\n")
        original_products = self.products_file.read_text()

        with self.assertRaises(FileExistsError):
            integrate(self.root)

        self.assertEqual(self.products_file.read_text(), original_products)

    def test_refuses_to_overwrite_a_custom_framework_animation(self):
        overlay_file = next(path for path in FRAMEWORK_OVERLAY.rglob("*") if path.is_file())
        relative = overlay_file.relative_to(FRAMEWORK_OVERLAY)
        installed_file = self.root / "vendor/hyperfest/overlay" / relative
        installed_file.parent.mkdir(parents=True)
        installed_file.write_text("custom animation\n")
        original_products = self.products_file.read_text()

        with self.assertRaises(FileExistsError):
            integrate(self.root)

        self.assertEqual(self.products_file.read_text(), original_products)

    def test_refuses_a_source_tree_without_the_expected_device_product(self):
        self.products_file.write_text("PRODUCT_MAKEFILES := unrelated.mk\n")

        with self.assertRaises(ValueError):
            integrate(self.root)


if __name__ == "__main__":
    unittest.main()
