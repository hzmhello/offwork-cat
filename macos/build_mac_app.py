"""Build native macOS OffWorkCat.app, DMG, and ZIP packages on macOS.

Must be executed on macOS (or GitHub Actions macos-latest runner).
Produces:
- dist_mac/OffWorkCat.app (ad-hoc signed, LSUIElement menu bar desktop pet)
- dist_mac/OffWorkCat-v<version>-macOS-<arch>.dmg
- dist_mac/OffWorkCat-v<version>-macOS-<arch>.zip
"""

from __future__ import annotations

import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import traceback

VERSION = "1.0.3"
APP_NAME = "OffWorkCat"
DISPLAY_NAME = "灵魂喵伴"
BUNDLE_ID = "com.hzmhello.offworkcat"
MIN_MACOS = "12.0"

ROOT = Path(__file__).resolve().parent.parent
MAC_DIR = ROOT / "macos"
ASSETS_DIR = ROOT / "assets"
CUSTOM_DIR = ROOT / "custom"
WORK_DIR = MAC_DIR / "_build"
DIST_DIR = ROOT / "dist_mac"


def _run(cmd: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)


def _make_icns(src_png: Path, out_icns: Path) -> None:
    iconset = WORK_DIR / "AppIcon.iconset"
    if iconset.exists():
        shutil.rmtree(iconset)
    iconset.mkdir(parents=True, exist_ok=True)
    sizes = [16, 32, 128, 256, 512]
    for sz in sizes:
        _run(["sips", "-z", str(sz), str(sz), str(src_png), "--out", str(iconset / f"icon_{sz}x{sz}.png")])
        sz2 = sz * 2
        _run(["sips", "-z", str(sz2), str(sz2), str(src_png), "--out", str(iconset / f"icon_{sz}x{sz}@2x.png")])
    _run(["iconutil", "-c", "icns", str(iconset), "-o", str(out_icns)])


def _collect_data_args() -> list[str]:
    args: list[str] = []
    for fp in sorted(ASSETS_DIR.rglob("*")):
        if not fp.is_file():
            continue
        if any(part.startswith("_backup_") for part in fp.parts):
            continue
        rel_dir = fp.parent.relative_to(ROOT).as_posix()
        args.extend(["--add-data", f"{fp}{os.pathsep}{rel_dir}"])
    if CUSTOM_DIR.is_dir():
        for fp in sorted((CUSTOM_DIR / "personas").rglob("*")) if (CUSTOM_DIR / "personas").is_dir() else []:
            if not fp.is_file() or fp.name == "last_error.json" or ".bak" in fp.name:
                continue
            rel_dir = fp.parent.relative_to(ROOT).as_posix()
            args.extend(["--add-data", f"{fp}{os.pathsep}{rel_dir}"])
    return args


def _patch_info_plist(app_bundle: Path) -> None:
    plist_path = app_bundle / "Contents" / "Info.plist"
    with plist_path.open("rb") as fh:
        data = plistlib.load(fh)
    data["CFBundleDisplayName"] = DISPLAY_NAME
    data["CFBundleName"] = DISPLAY_NAME
    data["CFBundleIdentifier"] = BUNDLE_ID
    data["CFBundleShortVersionString"] = VERSION
    data["CFBundleVersion"] = VERSION
    data["LSMinimumSystemVersion"] = MIN_MACOS
    data["LSUIElement"] = True
    data["NSHighResolutionCapable"] = True
    data["NSHumanReadableCopyright"] = "Copyright (c) 2026 hzmhello. MIT License."
    with plist_path.open("wb") as fh:
        plistlib.dump(data, fh)


def _create_dmg(app_bundle: Path, out_dmg: Path) -> None:
    stage = WORK_DIR / "dmg_stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    # Use ditto to preserve bundle symlinks and permissions
    _run(["ditto", str(app_bundle), str(stage / app_bundle.name)])
    os.symlink("/Applications", str(stage / "Applications"))
    if out_dmg.exists():
        out_dmg.unlink()
    _run([
        "hdiutil", "create",
        "-volname", "OffWorkCat",
        "-srcfolder", str(stage),
        "-ov", "-format", "UDZO",
        str(out_dmg),
    ])


def main() -> int:
    if sys.platform != "darwin":
        raise RuntimeError("build_mac_app.py must be executed on macOS (or GitHub Actions macos-latest).")

    arch = platform.machine().lower()
    arch_tag = "arm64" if arch in ("arm64", "aarch64") else "x86_64"

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    icns_path = WORK_DIR / "AppIcon.icns"
    _make_icns(ASSETS_DIR / "app_icon.png", icns_path)

    pyi_cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir", "--windowed",
        "--name", APP_NAME,
        "--icon", str(icns_path),
        "--osx-bundle-identifier", BUNDLE_ID,
        "--paths", str(ROOT),
        "--distpath", str(DIST_DIR),
        "--workpath", str(WORK_DIR / "pyi_work"),
        "--specpath", str(WORK_DIR / "pyi_spec"),
        "--hidden-import", "offwork_cat",
        "--hidden-import", "offwork_cat_custom",
        "--hidden-import", "offwork_cat_life",
        "--hidden-import", "AppKit",
        "--hidden-import", "Foundation",
        "--hidden-import", "Quartz",
        "--hidden-import", "PyObjCTools.AppHelper",
        "--hidden-import", "objc",
        "--exclude-module", "tkinter",
        *_collect_data_args(),
        str(MAC_DIR / "offwork_cat_mac.py"),
    ]
    _run(pyi_cmd, cwd=ROOT)

    app_bundle = DIST_DIR / f"{APP_NAME}.app"
    if not app_bundle.is_dir():
        raise FileNotFoundError(f"Expected app bundle missing: {app_bundle}")

    _patch_info_plist(app_bundle)

    # Ad-hoc sign so Apple Silicon executes cleanly without invalid code signatures
    _run(["codesign", "--force", "--deep", "--sign", "-", str(app_bundle)])
    _run(["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app_bundle)])

    dmg_path = DIST_DIR / f"OffWorkCat-v{VERSION}-macOS-{arch_tag}.dmg"
    zip_path = DIST_DIR / f"OffWorkCat-v{VERSION}-macOS-{arch_tag}.zip"
    if zip_path.exists():
        zip_path.unlink()

    _create_dmg(app_bundle, dmg_path)
    _run(["ditto", "-c", "-k", "--keepParent", str(app_bundle), str(zip_path)])

    print(f"Built app: {app_bundle}")
    print(f"Built DMG: {dmg_path} ({dmg_path.stat().st_size:,} bytes)")
    print(f"Built ZIP: {zip_path} ({zip_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    rc = 0
    try:
        rc = main()
    except Exception:
        traceback.print_exc()
        rc = 1
    sys.exit(rc)
