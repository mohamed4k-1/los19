#!/usr/bin/env bash
set -euo pipefail

ROM_DIR="${1:?Usage: build.sh <rom_dir>}"
BUILD_TARGET="${BUILD_TARGET:-bacon}"
BUILD_TYPE="${BUILD_TYPE:-userdebug}"
WITH_DEXPREOPT_FLAG="${WITH_DEXPREOPT_FLAG:-false}"

cd "$ROM_DIR"

echo "==> Pruning unused directories to maximize GitHub runner disk space..."
rm -rf .repo
rm -rf prebuilts/*/darwin-x86 prebuilts/clang/host/darwin-x86
rm -rf hardware/qcom-caf/msm8953 hardware/qcom-caf/msm8998 \
       hardware/qcom-caf/sdm845 hardware/qcom-caf/sm8150 \
       hardware/qcom-caf/sm8250 hardware/qcom-caf/sm8350
rm -rf cts

# Offload static prebuilts + TMPDIR onto /mnt via bind mounts (not symlinks, so Soong walks them)
MNT_AVAIL_KB=$(df --output=avail /mnt | tail -n 1 | tr -d ' ')
if [[ "${MNT_AVAIL_KB:-0}" -ge 6291456 ]]; then
    mkdir -p /mnt/tmp /mnt/split
    export TMPDIR=/mnt/tmp
    RESERVE_KB=2097152 # keep 2 GB free on /mnt for TMPDIR
    for d in prebuilts/clang prebuilts/vndk; do
        if [[ -d "$d" ]] && ! mountpoint -q "$d"; then
            DIR_KB=$(du -sk "$d" | awk '{print $1}')
            MNT_NOW_KB=$(df --output=avail /mnt | tail -n 1 | tr -d ' ')
            if (( DIR_KB + RESERVE_KB < MNT_NOW_KB )); then
                mkdir -p "/mnt/split/$(dirname "$d")"
                mv "$d" "/mnt/split/$d"
                mkdir -p "$d"
                sudo mount --bind "/mnt/split/$d" "$d"
                echo "Bind-mounted $d ($((DIR_KB / 1024)) MiB) onto /mnt"
            fi
        fi
    done
fi
df -h . /mnt

export BUILD_USERNAME="${BUILD_USERNAME:-mohamed4k-1}"
export BUILD_HOSTNAME="github-actions"
export USE_CCACHE=0
export WITHOUT_CHECK_API=true

if [[ "$WITH_DEXPREOPT_FLAG" == "false" ]]; then
    export WITH_DEXPREOPT=false
fi

# Keep ninja parallelism conservative for 16 GB RAM runners
JOBS="$(nproc --all)"

set +u
source build/envsetup.sh
lunch "lineage_karatep-${BUILD_TYPE}"

echo "==> Building target: ${BUILD_TARGET} with -j${JOBS}"
mka -j"${JOBS}" "${BUILD_TARGET}"

echo "==> Build finished. Disk usage:"
df -h .
ls -lh out/target/product/karatep/*.img out/target/product/karatep/lineage-*.zip 2>/dev/null || true
