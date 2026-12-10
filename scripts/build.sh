#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROM_DIR="${1:?Usage: build.sh <rom_dir>}"
PRECHECK_TARGETS="${PRECHECK_TARGETS:-}"
DEVICE_CODENAME="${DEVICE_CODENAME:-karatep}"
BUILD_TARGET="${BUILD_TARGET:-bacon}"
BUILD_TYPE="${BUILD_TYPE:-userdebug}"
WITH_DEXPREOPT_FLAG="${WITH_DEXPREOPT_FLAG:-false}"

cd "$ROM_DIR"

echo "==> Capturing pinned manifest snapshot before pruning .repo..."
if [[ -f .repo/repo/repo ]]; then
    python3 .repo/repo/repo manifest -o .build-manifest-snapshot.xml -r
else
    repo manifest -o .build-manifest-snapshot.xml -r
fi

echo "==> Pruning unused directories to maximize GitHub runner disk space..."
rm -rf .repo
mkdir -p .repo/repo
cat > .repo/repo/repo << 'PY'
#!/usr/bin/env python3
from pathlib import Path
print((Path(__file__).resolve().parents[2] / ".build-manifest-snapshot.xml").read_text(), end="")
PY
chmod +x .repo/repo/repo
rm -rf prebuilts/*/darwin-x86 prebuilts/clang/host/darwin-x86
rm -rf hardware/qcom-caf/msm8953 hardware/qcom-caf/msm8996/display \
       hardware/qcom-caf/msm8998 hardware/qcom-caf/sdm845 \
       hardware/qcom-caf/sm8150 hardware/qcom-caf/sm8250 hardware/qcom-caf/sm8350
df -h .

export BUILD_USERNAME="${BUILD_USERNAME:-mohamed4k-1}"
export BUILD_HOSTNAME="github-actions"
export USE_CCACHE="${USE_CCACHE:-1}"
export CCACHE_EXEC="${CCACHE_EXEC:-$(command -v ccache || true)}"
export CCACHE_DIR="${CCACHE_DIR:-/home/runner/.ccache}"
export CCACHE_COMPILERCHECK=content
export CCACHE_SLOPPINESS=time_macros,include_file_mtime,file_macro
export CCACHE_NOHASHDIR=1
export WITHOUT_CHECK_API=true

if [[ "$USE_CCACHE" == "1" ]] && [[ -n "$CCACHE_EXEC" ]]; then
    mkdir -p "$CCACHE_DIR"
    "$CCACHE_EXEC" -M 4.5G >/dev/null
    "$CCACHE_EXEC" -o compression=true -o compression_level=6 >/dev/null
    "$CCACHE_EXEC" -s || true
fi

if [[ "$WITH_DEXPREOPT_FLAG" == "false" ]]; then
    export WITH_DEXPREOPT=false
fi

# Use all runner cores (-j4 on 4-vCPU runners); -gline-tables-only + 8G swap keep linker RAM in bounds
JOBS="$(nproc --all)"
free -h || true

set +u
source build/envsetup.sh
lunch "lineage_${DEVICE_CODENAME}-${BUILD_TYPE}"

run_mka() {
    # Stream through quiet log filter so GitHub UI never truncates while pipefail preserves mka status.
    mka -j"${JOBS}" "$@" 2>&1 | python3 -u "${SCRIPT_DIR}/filter_mka_log.py"
}

if [[ -n "$PRECHECK_TARGETS" ]]; then
    echo "==> Building precheck targets first: ${PRECHECK_TARGETS} with -j${JOBS}"
    # Intentional word splitting so multiple targets can be passed.
    run_mka ${PRECHECK_TARGETS}
fi

echo "==> Building target: ${BUILD_TARGET} with -j${JOBS}"
# Intentional word splitting so multiple space-separated targets work.
run_mka ${BUILD_TARGET}

if [[ " ${BUILD_TARGET} " == *" vendorimage"* ]]; then
    echo "==> Verifying vendor VINTF manifest via checkvintf..."
    run_mka checkvintf
    "${ANDROID_HOST_OUT}/bin/checkvintf" --check-one \
        --dirmap "/vendor:${ANDROID_PRODUCT_OUT}/vendor" \
        --property ro.boot.product.vendor.sku=
fi

echo "==> Build finished. Disk usage:"
df -h .
if [[ "$USE_CCACHE" == "1" ]] && [[ -n "$CCACHE_EXEC" ]]; then
    "$CCACHE_EXEC" -s || true
fi
ls -lh out/target/product/${DEVICE_CODENAME}/*.img out/target/product/${DEVICE_CODENAME}/lineage-*.zip 2>/dev/null || true
