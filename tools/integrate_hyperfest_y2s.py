#!/usr/bin/env python3
"""Add the HyperFest y2s product target to a synced LineageOS source tree."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRODUCT_TEMPLATE = PROJECT_ROOT / "build" / "hyperfest_y2s.mk"
ANIMATION_ASSET = PROJECT_ROOT / "assets" / "bootanimation.zip"
FRAMEWORK_OVERLAY = PROJECT_ROOT / "overlays"
PRODUCT_MARKER = "$(LOCAL_DIR)/hyperfest_y2s.mk"
LINEAGE_PRODUCT = "$(LOCAL_DIR)/lineage_y2s.mk"
LUNCH_CHOICES = "COMMON_LUNCH_CHOICES := \\\n    hyperfest_y2s-userdebug"


def _validate_target(destination: Path, expected: bytes) -> None:
    if destination.exists() and destination.read_bytes() != expected:
        raise FileExistsError(f"Refusing to overwrite customized file: {destination}")


def integrate(source_root: Path) -> None:
    source_root = source_root.resolve()
    device_dir = source_root / "device/samsung/y2s"
    products_file = device_dir / "AndroidProducts.mk"
    lineage_product = device_dir / "lineage_y2s.mk"
    if not products_file.is_file() or not lineage_product.is_file():
        raise FileNotFoundError(
            "Expected the synced LineageOS y2s device tree at "
            f"{device_dir}; sync the lineage-24.0 y2s source first."
        )
    if (
        not PRODUCT_TEMPLATE.is_file()
        or not ANIMATION_ASSET.is_file()
        or not FRAMEWORK_OVERLAY.is_dir()
    ):
        raise FileNotFoundError("HyperFest product template, assets, or framework overlay is missing.")

    original = products_file.read_text(encoding="utf-8")
    if LINEAGE_PRODUCT not in original:
        raise ValueError(f"{products_file} does not list the expected LineageOS y2s product.")

    template = PRODUCT_TEMPLATE.read_bytes()
    animation = ANIMATION_ASSET.read_bytes()
    product_target = device_dir / "hyperfest_y2s.mk"
    animation_target = source_root / "vendor/hyperfest/media/bootanimation.zip"
    overlay_target = source_root / "vendor/hyperfest/overlay"
    _validate_target(product_target, template)
    _validate_target(animation_target, animation)
    overlay_files = {
        overlay_target / path.relative_to(FRAMEWORK_OVERLAY): path.read_bytes()
        for path in FRAMEWORK_OVERLAY.rglob("*")
        if path.is_file()
    }
    if not overlay_files:
        raise FileNotFoundError(f"No framework overlay resources found in {FRAMEWORK_OVERLAY}.")
    for destination, content in overlay_files.items():
        _validate_target(destination, content)

    updated = original
    if PRODUCT_MARKER not in updated:
        lines = updated.splitlines()
        matches = [index for index, line in enumerate(lines) if LINEAGE_PRODUCT in line]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one LineageOS product entry in {products_file}.")
        index = matches[0]
        lines[index] = lines[index].rstrip()
        if not lines[index].endswith("\\"):
            lines[index] += " \\"
        lines.insert(index + 1, f"    {PRODUCT_MARKER}")
        updated = "\n".join(lines) + "\n"

    if "hyperfest_y2s-userdebug" not in updated:
        updated = updated.rstrip() + "\n\n" + LUNCH_CHOICES + "\n"

    product_target.write_bytes(template)
    animation_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ANIMATION_ASSET, animation_target)
    for destination, content in overlay_files.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    products_file.write_text(updated, encoding="utf-8")
    print(f"Added hyperfest_y2s-userdebug to {source_root}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path, help="root of the synced Android source tree")
    args = parser.parse_args()
    integrate(args.source_root)


if __name__ == "__main__":
    main()
