# LineageOS 19.1 (Android 12.1) for Lenovo K6 Note (`karatep`)

GitHub Actions build repo for `karatep` targeting **LineageOS 19.1** on kernel `3.18.124` using `no-bpf` + non-PSI LMKD bring-up patches.

## Usage
1. Go to **Actions → Build LineageOS 19.1 (karatep) → Run workflow**.
2. Recommended bring-up order using `build_target`:
   - `bootimage` — verifies kernel `3.18.124` + ramdisk/fstab compilation quickly (~20–30 min).
   - `vendorimage` — verifies `karate-common`, `karatep`, QCOM HALs, and SELinux policy (~45–60 min).
   - `bacon` — builds the full flashable LineageOS 19.1 ZIP (keep `with_dexpreopt: false` on free runners to fit disk & 6h limits).

Artifacts are uploaded to **GitHub Releases** (and `out/error.log` is saved as a workflow artifact on failure).
