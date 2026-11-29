# HyperFest (planned)

HyperFest is a planned Android 17 custom ROM for the Exynos 990 Samsung Galaxy S20 and Galaxy Note 20 families. It is intended to use a **LineageOS foundation**, with a clean **Pixel-style interface**, Google apps, and an **iOS-inspired Liquid Glass visual theme**.

This is a project specification, not a public release announcement. There is no HyperFest build or flashable ZIP yet. All features below are goals until verified on real devices.

## Vision

- **ROM base:** LineageOS; exact compatible source tree and branch need to be confirmed
- **Android target:** Android 17; requires a compatible source branch and successful device bring-up
- **Interface:** Pixel-inspired launcher and ergonomics with Liquid Glass-inspired translucent panels, cards, and system styling
- **Google apps:** A local NikGapps Full Android 17 ARM64 recovery package is available as a candidate add-on; it is not integrated into the product or redistributed here
- **Package size:** Approximately 1.35 GB target; not measured
- **Initial scope:** Exynos 990 variants in the Galaxy S20 and Galaxy Note 20 families only

“Pixel-inspired” and “Liquid Glass-inspired” describe design goals only. HyperFest is not an official Google Pixel OS, does not include Pixel-exclusive software by default, and is not affiliated with Apple, Google, or Samsung.

## Intended device targets

Exact model support must be verified before any release:

| Device | Proposed codename | Model numbers |
| --- | --- | --- |
| Samsung Galaxy S20 | `x1s` | `SM-G980F`, `SM-G981B` |
| Samsung Galaxy S20+ | `y2s` | `SM-G985F/B`, `SM-G986B` |
| Samsung Galaxy S20 Ultra | `z3s` | `SM-G988B` |
| Samsung Galaxy Note 20 | `c1s` | `SM-N980F`, `SM-N981B` |
| Samsung Galaxy Note 20 Ultra | `c2s` | `SM-N985F`, `SM-N986B` |

> [!CAUTION]
> The intended target is Exynos 990 variants only. Do not flash a future build to Snapdragon models, including `SM-G98xU/U1/W/0` or `SM-N98xU/U1/W/0`. An incompatible image can prevent the device from booting or cause serious damage.

## Planned features

These are goals, not confirmed features:

- Pixel-style launcher, Google setup flow, system styling, and dynamic theming
- Liquid Glass-inspired translucent panels, background blur, and layered visual effects; actual blur depends on framework and device support
- Google apps and services via a compatible recovery add-on; the selected package's licensing and redistribution terms still apply
- Global languages and regions, if supported by the selected base
- Face unlock and fingerprint
- Wi-Fi, Bluetooth, mobile data, GPS, audio, and camera
- TWRP-compatible installation, if supported by the final device configuration
- Note 20 S Pen support, subject to model-specific implementation and testing

Hardware and software features must be tested on real hardware for each supported model before being advertised as working.

## Current inputs and status

- No LineageOS source tree, device tree, or kernel source is present in the project `sources/` directory.
- The Downloads copy of `lineage-24.0-20261128-nightly-y2s-signed.zip` is an installable LineageOS ROM package, not Android source code. Its metadata identifies `y2s` and reports Android SDK 37. The ZIP contains `system.new.dat.br`, `product.new.dat.br`, `system_ext.new.dat.br`, and `vendor.new.dat.br` with transfer lists; it does **not** contain `payload.bin`, so the proposed payload extraction workflow does not apply.
- That installer writes the `super` logical partitions and also writes `boot`, `dtbo`, and `vbmeta`. It cannot be treated as a passive source archive or repacked while assuming those device-critical partitions are untouched.
- The Downloads ZIP passed its CRC test and has been extracted locally to `work/partitions/` for analysis. Raw image sizes are system 1,197,588,480 bytes; product 2,548,334,592 bytes; system_ext 616,067,072 bytes; vendor 244,903,936 bytes. `system`, `product`, and `system_ext` are ext-family images; `vendor` is EROFS. These remain unmodified LineageOS base partitions, not HyperFest.
- An extraction-only helper is included. It reconstructs raw `system`, `product`, `system_ext`, and `vendor` images from the ZIP's block-based OTA data. It does not patch images, sign packages, or produce a flashable ROM.
- The same-named copy on the SD card failed its ZIP CRC check for `vendor.new.dat.br`. Do not use or flash that SD-card copy.
- The Xiaomi `houji` OTA archive is unrelated to this LineageOS-based project and is not a HyperFest build input.
- Official LineageOS `lineage-24.0` y2s, universal9830 common, kernel, and hardware dependencies are recorded in `manifests/y2s-lineage-24.xml`. The Android source tree has not yet been synced.
- `NikGapps-full-arm64-17-20261119-signed.zip` is present locally. Its embedded manifest identifies Android 17 and `arm64-v8a`; its installer says it cannot be flashed as a Magisk module and must be run from recovery. It is an optional post-ROM recovery add-on, not a build-time input. Do not commit or redistribute its proprietary payload.
- Proprietary vendor blobs must be extracted with the device trees' official `extract-files.py` scripts from a matching y2s device or compatible firmware. Do not commit proprietary blobs to this public repository.
- A compatible Android source tree, Android build tools, Pixel-style UI/GApps product integration, Liquid Glass/SystemUI implementation, and a verified packaging/signing workflow are still needed.

## Developer setup

The official LineageOS source sync is resource-intensive. Run it on Linux with at least 8 CPUs, 32 GiB available memory, and 500 GiB free disk; the supplied 2-core/8-GiB/32-GiB Codespace is intentionally rejected by the setup script.

Install Google's `repo` launcher and Git, clone this project, then run:

```sh
bash scripts/sync-lineage-y2s.sh
```

The script initializes the official LineageOS `lineage-24.0` manifest, adds the y2s device/kernel dependency manifest, syncs source, and adds a `hyperfest_y2s-userdebug` product target with the HyperFest boot animation. It does not build the ROM or fetch proprietary binaries.

### Original HyperFest startup animation

Android's boot animation is a standalone `bootanimation.zip` resource, ordinarily installed with the system/product build; it is not normally part of `boot.img`. This project keeps the device-matched LineageOS `boot.img` untouched. Generate a new original animation with:

```sh
python3 -m pip install -r requirements.txt
python3 tools/make_bootanimation.py
```

The output is `out/bootanimation.zip`: an original HyperFest title, animated loading dots, and a plain-text “Powered by Android” caption. It does not use Google's Android 16 boot animation or logo. The committed copy at `assets/bootanimation.zip` is wired into the y2s build product by the source integration script.

### App open/close motion

The y2s product includes original framework resource overlays for standard Android activity launch and exit animations. They use a short center-scale and fade with custom easing to give app transitions a smooth, glass-like feel. These are original HyperFest animations, not copied iOS artwork or assets. Android apps can request their own transitions, and this resource overlay does not replace SystemUI animations for notifications, Quick Settings, lock screen, or gesture navigation; those require separate SystemUI/framework implementation and device testing.

After a successful source sync and extraction of matching proprietary blobs, enter the Android source tree and select the product:

```sh
cd "$HOME/android/lineage-y2s"
source build/envsetup.sh
lunch hyperfest_y2s-userdebug
```

Then build using the LineageOS build instructions. This initial product target adds branded product identity, startup animation, and basic app activity open/close transitions; Pixel-style UI, built-in GApps integration, SystemUI interaction animations, complete device validation, and release signing are not implemented. Do not treat build output as flash-ready until those steps and device-specific tests are complete.

The local NikGapps package is designed for recovery installation, not inclusion in the Android product makefile. If a compatible HyperFest ROM is eventually built and validated, install the ROM first and then flash the matching NikGapps package in recovery before the first system boot, following NikGapps' own instructions. Do not flash the add-on by itself or against an unrelated ROM. There is currently no HyperFest ROM to install it onto.

To inspect the supplied y2s LineageOS ZIP on a machine with Python 3 and pip:

```sh
python3 -m pip install -r requirements.txt
python3 tools/unpack_block_ota.py ~/Downloads/lineage-24.0-20261128-nightly-y2s-signed.zip
```

The extractor only reads the archive and writes images under `work/partitions/`. It refuses non-y2s packages, duplicate ZIP entries, unsupported transfer-list operations, malformed/out-of-range extents, insufficient disk space, and overwriting existing output. Extraction is not a ROM build; a compatible source tree, matching proprietary blobs, device-specific changes, validation, and a safe signing/installation design are still required.

## Build and release status

| Item | Status |
| --- | --- |
| Project name | HyperFest |
| Release version | Not released |
| ROM base | LineageOS; compatible source tree not available |
| Android version | Android 17 target; not built or verified |
| Design direction | Pixel-style interface and Liquid Glass-inspired visuals |
| Package size | Approximately 1.35 GB goal; not measured |
| Google apps | Local Android 17 ARM64 NikGapps recovery add-on identified; not integrated or tested |
| Supported models | Proposed Exynos 990 Galaxy S20/Note 20 variants; not validated |
| Hardware support | Not tested in a HyperFest build |
| Recovery support | TWRP compatibility not tested |
| Download | Not available |

## Installation

There is no HyperFest installation package because no ROM or device-specific install procedure has been built and tested. Do not rename or flash another ROM's ZIP as if it were HyperFest. The local NikGapps ZIP is an add-on only and cannot substitute for the ROM.

Unlocking a Samsung bootloader can permanently trip the Knox e-fuse and disable Knox-dependent features. Research the exact model's supported bootloader and recovery process, and keep a complete backup before installing any future custom ROM.

## Credits

- LineageOS contributors
- Exynos 990 device maintainers
- TeamWin (TWRP), if used by the eventual installation process
- Future HyperFest testers and community
