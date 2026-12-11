#!/usr/bin/env python3
"""Apply LineageOS 19.1 compatibility, Soong debug-info, and Health HAL patches."""

from pathlib import Path
import sys


def replace_once(path: Path, old: str, new: str, marker: str) -> None:
    text = path.read_text(encoding="utf-8")
    if marker in text:
        print(f"[skip] {path}: already patched")
        return
    if old not in text:
        raise RuntimeError(f"Expected snippet not found in {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"[ok]   {path}: patched")


def patch_bpfloader(root: Path) -> None:
    target = root / "system/bpf/bpfloader/BpfLoader.cpp"
    old = """int main() {
    // Load all ELF objects, create programs and maps, and pin them
    for (const auto location : locations) {
        createSysFsBpfSubDir(location.prefix);
        if (loadAllElfObjects(location.dir, location.prefix) != 0) {
            ALOGE("=== CRITICAL FAILURE LOADING BPF PROGRAMS FROM %s ===", location.dir);
            ALOGE("If this triggers reliably, you're probably missing kernel options or patches.");
            ALOGE("If this triggers randomly, you might be hitting some memory allocation "
                  "problems or startup script race.");
            ALOGE("--- DO NOT EXPECT SYSTEM TO BOOT SUCCESSFULLY ---");
            sleep(20);
            return 2;
        }
    }"""
    new = """int main() {
    const bool ebpfSupported = android::base::GetBoolProperty("ro.kernel.ebpf.supported", true);
    if (!ebpfSupported || !android::bpf::isAtLeastKernelVersion(4, 9, 0)) {
        ALOGW("eBPF unsupported on this kernel/property; skipping bpfloader enforcement");
        if (!android::base::SetProperty("bpf.progs_loaded", "1")) {
            ALOGE("Failed to set bpf.progs_loaded property");
            return 1;
        }
        return 0;
    }

    // Load all ELF objects, create programs and maps, and pin them
    for (const auto location : locations) {
        createSysFsBpfSubDir(location.prefix);
        if (loadAllElfObjects(location.dir, location.prefix) != 0) {
            ALOGE("=== CRITICAL FAILURE LOADING BPF PROGRAMS FROM %s ===", location.dir);
            ALOGE("If this triggers reliably, you're probably missing kernel options or patches.");
            ALOGE("If this triggers randomly, you might be hitting some memory allocation "
                  "problems or startup script race.");
            ALOGE("--- DO NOT EXPECT SYSTEM TO BOOT SUCCESSFULLY ---");
            sleep(20);
            return 2;
        }
    }"""
    replace_once(target, old, new, "ro.kernel.ebpf.supported")


def patch_netd(root: Path) -> None:
    target = root / "system/netd/server/Controllers.cpp"
    old_inc = "#include <android-base/stringprintf.h>"
    new_inc = "#include <android-base/properties.h>\n#include <android-base/stringprintf.h>"
    replace_once(target, old_inc, new_inc, "<android-base/properties.h>")

    old_init = """    netdutils::Status tcStatus = trafficCtrl.start();
    if (!isOk(tcStatus)) {
        gLog.error("Failed to start trafficcontroller: (%s)", toString(tcStatus).c_str());
        gLog.error("CRITICAL: sleeping 60 seconds, netd exiting with failure, crash loop likely!");
        // The expected reason we get here is a major kernel or other code bug, as such
        // the probability that things will succeed on restart of netd is pretty small.
        // So, let's wait a minute to at least try to limit the log spam a little bit.
        sleep(60);
        exit(1);
    }"""
    new_init = """    netdutils::Status tcStatus = trafficCtrl.start();
    if (!isOk(tcStatus)) {
        if (!android::base::GetBoolProperty("ro.kernel.ebpf.supported", true)) {
            gLog.warn("Skipping TrafficController failure on non-eBPF kernel: (%s)",
                      toString(tcStatus).c_str());
        } else {
            gLog.error("Failed to start trafficcontroller: (%s)", toString(tcStatus).c_str());
            gLog.error("CRITICAL: sleeping 60 seconds, netd exiting with failure, crash loop likely!");
            // The expected reason we get here is a major kernel or other code bug, as such
            // the probability that things will succeed on restart of netd is pretty small.
            // So, let's wait a minute to at least try to limit the log spam a little bit.
            sleep(60);
            exit(1);
        }
    }"""
    replace_once(target, old_init, new_init, "ro.kernel.ebpf.supported")


def patch_libprocessgroup(root: Path) -> None:
    target = root / "system/core/libprocessgroup/setup/cgroup_map_write.cpp"
    old = """            result = mount("none", controller->path(), "cgroup2", MS_NODEV | MS_NOEXEC | MS_NOSUID,
                           nullptr);

            // selinux permissions change after mounting, so it's ok to change mode and owner now
            if (!ChangeDirModeAndOwner(controller->path(), descriptor.mode(), descriptor.uid(),
                                       descriptor.gid())) {
                LOG(ERROR) << "Failed to create directory for " << controller->name() << " cgroup";
                result = -1;
            }
        } else {
            if (!Mkdir(controller->path(), descriptor.mode(), descriptor.uid(), descriptor.gid())) {
                LOG(ERROR) << "Failed to create directory for " << controller->name() << " cgroup";
                return false;
            }

            if (controller->flags() & CGROUPRC_CONTROLLER_FLAG_NEEDS_ACTIVATION) {
                std::string str = std::string("+") + controller->name();
                std::string path = std::string(controller->path()) + "/cgroup.subtree_control";

                if (!base::WriteStringToFile(str, path)) {
                    LOG(ERROR) << "Failed to activate controller " << controller->name();
                    return false;
                }
            }
        }"""
    new = """            result = mount("none", controller->path(), "cgroup2", MS_NODEV | MS_NOEXEC | MS_NOSUID,
                           nullptr);
            if (result < 0 && errno == ENODEV) {
                LOG(WARNING) << "cgroup2 unsupported by kernel, skipping cgroup2 setup";
                return true;
            }

            // selinux permissions change after mounting, so it's ok to change mode and owner now
            if (!ChangeDirModeAndOwner(controller->path(), descriptor.mode(), descriptor.uid(),
                                       descriptor.gid())) {
                LOG(ERROR) << "Failed to create directory for " << controller->name() << " cgroup";
                result = -1;
            }
        } else {
            if (!Mkdir(controller->path(), descriptor.mode(), descriptor.uid(), descriptor.gid())) {
                LOG(ERROR) << "Failed to create directory for " << controller->name() << " cgroup";
                return false;
            }

            if (controller->flags() & CGROUPRC_CONTROLLER_FLAG_NEEDS_ACTIVATION) {
                std::string str = std::string("+") + controller->name();
                std::string path = std::string(controller->path()) + "/cgroup.subtree_control";

                if (access(path.c_str(), F_OK) != 0 && errno == ENOENT) {
                    LOG(WARNING) << "cgroup2 not mounted, skipping controller " << controller->name();
                    return true;
                }
                if (!base::WriteStringToFile(str, path)) {
                    LOG(ERROR) << "Failed to activate controller " << controller->name();
                    return false;
                }
            }
        }"""
    replace_once(target, old, new, "cgroup2 unsupported by kernel")


def patch_soong_debug_info(root: Path) -> None:
    """Use -gline-tables-only globally and in ART (keeps ARM CFI directives while saving disk)."""
    target = root / "build/soong/cc/config/global.go"
    old = '\t\t"-O2",\n\t\t"-g",\n\t\t"-fdebug-info-for-profiling",'
    new = '\t\t"-O2",\n\t\t"-gline-tables-only",'
    replace_once(target, old, new, '"-gline-tables-only"')

    art_bp = root / "art/build/Android.bp"
    old_art = '        "-fno-rtti",\n        "-ggdb3",\n        "-Wall",'
    new_art = '        "-fno-rtti",\n        "-gline-tables-only",\n        "-Wall",'
    replace_once(art_bp, old_art, new_art, '"-gline-tables-only"')


def patch_lineage_health(root: Path) -> None:
    """Prevent NPE in ChargingControlController when Lineage Health HAL is absent."""
    target = (
        root
        / "lineage-sdk/lineage/lib/main/java/org/lineageos/platform/internal/health/ChargingControlController.java"
    )
    old = """    public boolean isChargingModeSupported(int mode) {
        try {
            return (mChargingControl.getSupportedMode() & mode) != 0;"""
    new = """    public boolean isChargingModeSupported(int mode) {
        if (mChargingControl == null) {
            return false;
        }
        try {
            return (mChargingControl.getSupportedMode() & mode) != 0;"""
    replace_once(target, old, new, "if (mChargingControl == null)")


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    patch_bpfloader(root)
    patch_netd(root)
    patch_libprocessgroup(root)
    patch_soong_debug_info(root)
    patch_lineage_health(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
