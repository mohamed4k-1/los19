#!/usr/bin/env python3
"""Package separate CI partition releases into lineageos-19.1-karatep.zip for TWRP."""

import json
import os
import shutil
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

SPARSE_MAGIC = b"\x3a\xff\x26\xed"

UPDATE_BINARY = """#!/sbin/sh

OUTFD=$2
ZIP=$3

ui_print() {
    if [ -n "$OUTFD" ] && [ -e "/proc/self/fd/$OUTFD" ]; then
        echo "ui_print $1" > "/proc/self/fd/$OUTFD"
        echo "ui_print" > "/proc/self/fd/$OUTFD"
    else
        echo "$1"
    fi
}

abort() {
    ui_print "ERROR: $1"
    exit 1
}

ui_print "========================================="
ui_print " LineageOS 19.1 (__DEVICE__) TWRP Flasher"
ui_print "========================================="

if [ -d /dev/block/bootdevice/by-name ]; then
    BY_NAME=/dev/block/bootdevice/by-name
else
    BY_NAME=$(find /dev/block/platform -type d -name "by-name" 2>/dev/null | head -n 1)
fi

[ -n "$BY_NAME" ] || abort "Could not locate by-name block directory"
[ -e "$BY_NAME/boot" ] || abort "Missing boot block device: $BY_NAME/boot"
[ -e "$BY_NAME/preload" ] || abort "Missing vendor(preload) block device: $BY_NAME/preload"
[ -e "$BY_NAME/system" ] || abort "Missing system block device: $BY_NAME/system"

ui_print "- Unmounting target partitions..."
for mp in /system /system_root /vendor /preload /boot; do
    umount "$mp" 2>/dev/null || umount -l "$mp" 2>/dev/null || true
done

ui_print "- Flashing boot image..."
unzip -p "$ZIP" boot.img > "$BY_NAME/boot" || abort "Failed to flash boot.img"

ui_print "- Flashing vendor image (preload)..."
(unzip -p "$ZIP" vendor.raw.gz | gzip -dc > "$BY_NAME/preload") || abort "Failed to flash vendor"

ui_print "- Flashing system image..."
(unzip -p "$ZIP" system.raw.gz | gzip -dc > "$BY_NAME/system") || abort "Failed to flash system"

ui_print "- Syncing storage..."
sync

ui_print "========================================="
ui_print " Done! Reboot to System when ready."
ui_print "========================================="
exit 0
"""


def api_get_json(url: str, token: str) -> object:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "karatep-twrp-packager",
        },
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def has_any_asset(rel: dict, names: list[str]) -> bool:
    asset_names = {a.get("name") for a in rel.get("assets", [])}
    return any(n in asset_names for n in names)


def find_release(releases: list, device: str, kind: str, asset_names: list[str], run_id: str) -> dict:
    # GitHub /releases order reflects tag commit date rather than publish time,
    # so sort newest-published first and skip packaged TWRP zip releases.
    ordered = sorted(
        (
            r for r in releases
            if r.get("tag_name", "").startswith(f"{device}-")
            and not r.get("tag_name", "").startswith(f"{device}-twrp-")
            and has_any_asset(r, asset_names)
        ),
        key=lambda r: r.get("published_at") or r.get("created_at") or "",
        reverse=True,
    )
    if run_id:
        for rel in ordered:
            tag = rel.get("tag_name", "")
            if tag == f"{device}-{kind}-{run_id}" or tag.endswith(f"-{run_id}"):
                return rel
        raise RuntimeError(f"Release for {device} with {asset_names} not found for run_id={run_id}")

    if ordered:
        return ordered[0]
    raise RuntimeError(f"No release with assets {asset_names} found")


def download_asset(rel: dict, names: list[str], dest_dir: Path, repo: str, token: str) -> Path:
    assets = {a["name"]: a for a in rel.get("assets", [])}
    for name in names:
        if name in assets:
            out = dest_dir / name
            print(f"Downloading {rel['tag_name']}/{name} ({assets[name]['size']} bytes)...")
            subprocess.run(
                [
                    "gh",
                    "release",
                    "download",
                    rel["tag_name"],
                    "--repo",
                    repo,
                    "--pattern",
                    name,
                    "--dir",
                    str(dest_dir),
                    "--clobber",
                ],
                check=True,
                env={**os.environ, "GH_TOKEN": token},
            )
            return out
    raise RuntimeError(f"None of {names} found in release {rel['tag_name']}")


def prepare_raw_gz(img_path: Path, out_gz: Path) -> None:
    if img_path.suffix == ".gz":
        raw_src = img_path.with_suffix("")
        subprocess.run(["gzip", "-df", str(img_path)], check=True)
        img_path = raw_src

    with img_path.open("rb") as f:
        magic = f.read(4)

    raw_path = img_path.with_suffix(".raw")
    if magic == SPARSE_MAGIC:
        print(f"Converting sparse image {img_path.name} -> {raw_path.name}...")
        subprocess.run(["simg2img", str(img_path), str(raw_path)], check=True)
        img_path.unlink()
    else:
        print(f"{img_path.name} is already raw ext4, renaming to {raw_path.name}...")
        img_path.rename(raw_path)

    print(f"Compressing {raw_path.name} -> {out_gz.name}...")
    with out_gz.open("wb") as fout:
        subprocess.run(["gzip", "-6", "-c", str(raw_path)], stdout=fout, check=True)
    raw_path.unlink()


def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GH_TOKEN"]
    work_dir = Path(sys.argv[1]).resolve()
    out_zip = Path(sys.argv[2]).resolve()

    device = os.environ.get("DEVICE_CODENAME", "karatep").strip() or "karatep"
    boot_id = os.environ.get("BOOT_RUN_ID", "").strip()
    vendor_id = os.environ.get("VENDOR_RUN_ID", "").strip()
    system_id = os.environ.get("SYSTEM_RUN_ID", "").strip()

    releases = api_get_json(f"https://api.github.com/repos/{repo}/releases?per_page=50", token)
    if not isinstance(releases, list):
        raise RuntimeError(f"Unexpected releases response: {releases}")

    boot_rel = find_release(releases, device, "bootimage", ["boot.img"], boot_id)
    vendor_rel = find_release(releases, device, "vendorimage", ["vendor.img", "vendor.img.gz"], vendor_id)
    system_rel = find_release(releases, device, "systemimage", ["system.img", "system.img.gz"], system_id)

    summary = (
        f"Packaged from:\n"
        f"- boot: `{boot_rel['tag_name']}`\n"
        f"- vendor: `{vendor_rel['tag_name']}`\n"
        f"- system: `{system_rel['tag_name']}`\n"
    )
    (work_dir / "release_notes.txt").write_text(summary, encoding="utf-8")
    print(summary)

    stage = work_dir / "stage"
    meta = stage / "META-INF/com/google/android"
    meta.mkdir(parents=True, exist_ok=True)

    upd_bin = meta / "update-binary"
    upd_bin.write_text(UPDATE_BINARY.replace("__DEVICE__", device), encoding="utf-8")
    upd_bin.chmod(upd_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    (meta / "updater-script").write_text("# Dummy file; flashing handled by update-binary\n", encoding="utf-8")

    boot_dl = download_asset(boot_rel, ["boot.img"], stage, repo, token)
    if boot_dl.name != "boot.img":
        shutil.move(boot_dl, stage / "boot.img")

    dl_tmp = work_dir / "dl"
    dl_tmp.mkdir(parents=True, exist_ok=True)

    vendor_dl = download_asset(vendor_rel, ["vendor.img", "vendor.img.gz"], dl_tmp, repo, token)
    prepare_raw_gz(vendor_dl, stage / "vendor.raw.gz")

    system_dl = download_asset(system_rel, ["system.img", "system.img.gz"], dl_tmp, repo, token)
    prepare_raw_gz(system_dl, stage / "system.raw.gz")

    shutil.rmtree(dl_tmp)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    if out_zip.exists():
        out_zip.unlink()

    print(f"Creating {out_zip.name} (store mode)...")
    subprocess.run(
        ["zip", "-r", "-0", str(out_zip), "META-INF", "boot.img", "vendor.raw.gz", "system.raw.gz"],
        cwd=stage,
        check=True,
    )
    subprocess.run(["ls", "-lh", str(out_zip)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
