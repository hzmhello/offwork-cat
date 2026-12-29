# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

block_cipher = None

# Exclude local backup folder from bundled assets while keeping it safely on disk.
spec_root = Path(SPECPATH)
asset_datas = []
assets_root = spec_root / 'assets'
for fp in sorted(assets_root.rglob('*')):
    if not fp.is_file():
        continue
    if any(part.startswith('_backup_') for part in fp.parts):
        continue
    rel_parent = fp.parent.relative_to(spec_root).as_posix()
    asset_datas.append((str(fp), rel_parent))
if not asset_datas:
    raise RuntimeError(f"No asset files found under {assets_root}")

custom_root = spec_root / 'custom' / 'personas'
if custom_root.is_dir():
    for fp in sorted(custom_root.rglob('*')):
        if not fp.is_file() or fp.name == 'last_error.json' or '.bak' in fp.name:
            continue
        rel_parent = fp.parent.relative_to(spec_root).as_posix()
        asset_datas.append((str(fp), rel_parent))


a = Analysis(
    ['offwork_cat.py'],
    pathex=[],
    binaries=[],
    datas=asset_datas,
    hiddenimports=['offwork_cat_custom', 'offwork_cat_life'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='灵魂喵伴',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(spec_root / 'assets' / 'app_icon.ico'),
)
