# LineageOS 19.1 (Android 12.1) for Lenovo K6 / K6 Note (`karate` / `karatep`)

Build manifest, helper scripts, and GitHub Actions CI workflows for **Lenovo K6 (`karate` / K33)** and **Lenovo K6 Note (`karatep` / K53)** on **LineageOS 19.1** (`msm8937`, Linux kernel **4.9.236**).

## Device Overview

| Component | Details |
|---|---|
| Devices | `karate` (Lenovo K6 / K33), `karatep` (Lenovo K6 Note / K53) |
| Platform | Qualcomm `msm8937` |
| Kernel | Linux `4.9.236` (`mohamed4k-1/k6_4.9`, `karate-perf_defconfig` / `karatep-perf_defconfig`) |
| Display HAL | Mi-Thorium `LA.UM.9.6.4.r2-04300-89xx.QSSI13r2.0` (`QTI Gralloc4` / `hwcomposer`) |
| SELinux | Enforcing (policy in `karate-common`) |
| Partitions | `boot`, `preload` (`/vendor`), `system` |

## Bring-Up Status

- **`karatep` (Lenovo K6 Note):** `user` build (`k4.9`, SELinux Enforcing) booted and verified with working sound, fingerprint, display, and Wi-Fi/BT; TWRP flashable zip packaged.
- **`karate` (Lenovo K6):** Brought up from `karatep` (`k4.9`) baseline with synced `karate-perf_defconfig`; partition images built and TWRP zip packaged (pending full hardware verification).
- **Known Areas / WIP:** `VoLTE` / `SIM 2` verification.

## Source Repositories (`local_manifests/karatep.xml`)

Both `karate` and `karatep` share a single local manifest: [`local_manifests/karatep.xml`](local_manifests/karatep.xml).

| Path | Repository | Branch |
|---|---|---|
| `device/lenovo/karate-common` | `mohamed4k-1/android_device_lenovo_karate-common` | `lineage-19.1-k4.9` |
| `device/lenovo/karatep` | `mohamed4k-1/android_device_lenovo_karatep` | `lineage-19.1-k4.9` |
| `device/lenovo/karate` | `mohamed4k-1/android_device_lenovo_karate` | `lineage-19.1-k4.9` |
| `kernel/lenovo/msm8937` | `mohamed4k-1/k6_4.9` | `lineage-19.1` |
| `vendor/lenovo` | `mohamed4k-1/proprietary_vendor_lenovo` | `lineage-19.1` |
| `hardware/mithorium/display/hal` | `Mi-Thorium/android_hardware_qcom_display_mithorium` | `mithorium/LA.UM.9.6.4.r2-04300-89xx.QSSI13r2.0` |
| `hardware/sony/timekeep` | `LineageOS/android_hardware_sony_timekeep` | `lineage-19.1` |

> **Optional kernel branch:** `mohamed4k-1/k6_4.9` also maintains `lineage-19.1-bakasu` (`BakaSU` + `SUSFS v2.4.0` integrated on top of `lineage-19.1`).

## Building Locally from Source

1. Initialize LineageOS 19.1 and copy the local manifest (one file covers both `karate` and `karatep`):
   ```bash
   mkdir -p los19 && cd los19
   repo init -u https://github.com/LineageOS/android.git -b lineage-19.1 --depth=1 --git-lfs
   mkdir -p .repo/local_manifests
   curl -fsSL https://raw.githubusercontent.com/mohamed4k-1/los19/k4.9/local_manifests/karatep.xml \
     -o .repo/local_manifests/karatep.xml
   repo sync -c -j$(nproc) --force-sync --no-clone-bundle --no-tags --optimized-fetch
   ```
2. Apply source patches (prevents an NPE in `ChargingControlController` when Lineage Health HAL is absent, switches Soong/ART debug flags to `-gline-tables-only` to save disk/RAM, and retains property-guarded eBPF/cgroup2 fallbacks):
   ```bash
   python3 /path/to/los19/scripts/apply_patches.py .
   ```
3. Configure environment and build (`karatep` or `karate`, `user` or `userdebug`):
   ```bash
   source build/envsetup.sh
   lunch lineage_karatep-user   # or lineage_karate-user
   mka -j$(nproc) bacon
   ```
   Or build individual partitions:
   ```bash
   mka -j$(nproc) bootimage vendorimage systemimage
   ```

## GitHub Actions Workflows

### 1. ROM / Partition Build ([`.github/workflows/build-lineage-19.1.yml`](.github/workflows/build-lineage-19.1.yml))
- **Dispatch:** **Actions → Build LineageOS 19.1 (karatep / karate) → Run workflow**
- **Inputs:**
  - `device`: `karatep` or `karate`
  - `build_target`: e.g. `bootimage`, `vendorimage`, `systemimage`, `bootimage vendorimage`, or `bacon`
  - `precheck_targets`: optional space-separated targets compiled first in the same `out/`
  - `build_type`: `userdebug`, `user`, or `eng`
  - `with_dexpreopt`: keep `false` on standard GitHub-hosted runners to stay within disk and 6h time limits
- **Behavior:** Runs [`scripts/build.sh`](scripts/build.sh) with `ccache` + 5G swapfile, runs `checkvintf` when building `vendorimage`, compresses `.img` files >2 GB for GitHub Release limits, and publishes artifacts to **GitHub Releases** (uploading `out/error.log` on failure).

### 2. TWRP Flashable Zip Packager ([`.github/workflows/package-twrp-zip.yml`](.github/workflows/package-twrp-zip.yml))
- Combines separate CI partition releases (`boot.img`, `vendor.img[.gz]`, `system.img[.gz]`) into a TWRP-flashable `lineageos-19.1-<device>.zip` using [`scripts/package_twrp_zip.py`](scripts/package_twrp_zip.py).
- Leave `boot_run_id` / `vendor_run_id` / `system_run_id` blank to automatically pull the latest published assets for the chosen `device`, or specify exact workflow run IDs.
- Flashes `boot`, `vendor` → `preload`, and `system` directly in TWRP via `update-binary`.

### 3. Fast Kernel Check ([`.github/workflows/build-kernel.yml`](.github/workflows/build-kernel.yml))
- Builds `Image.gz-dtb` and `dtbs` standalone using LineageOS Clang `r416183b` + GCC 4.9 toolchains.
- Accepts `kernel_repo` (`mohamed4k-1/k6_4.9`), `kernel_branch` (`lineage-19.1` or `lineage-19.1-bakasu`), and `defconfig` (`karatep-perf_defconfig` or `karate-perf_defconfig`).

## Private ROM Signing (`SIGNING_KEYS_B64`)

- CI keeps private signing keys out of the public repository via the GitHub Actions repository secret `SIGNING_KEYS_B64` (base64-encoded `.tar.gz` of `vendor/lineage-priv/keys/`).
- When `SIGNING_KEYS_B64` is present, [`.github/workflows/build-lineage-19.1.yml`](.github/workflows/build-lineage-19.1.yml) extracts `keys.mk` and the `.pk8`/`.x509.pem` key pairs into `vendor/lineage-priv/keys/` (`PRODUCT_DEFAULT_DEV_CERTIFICATE := vendor/lineage-priv/keys/releasekey`), which LineageOS's `vendor/lineage/config/common.mk` automatically includes.
- Inline `mka` builds signed with custom keys report `dev-keys` in `ro.build.tags` (standard AOSP/LineageOS behavior when not post-processed with `sign_target_files_apks`), while all system APKs and `otacerts` are signed with your private keys instead of AOSP's public `testkey`.
- Note: switching from `testkey`-signed builds to privately signed builds normally requires a clean flash / **Format Data** (different system app signatures). Keep your keys tarball backed up safely so future updates remain seamless.
