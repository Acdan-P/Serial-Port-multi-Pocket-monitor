# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['pocketmon_v41_secure.py'],
    pathex=[],
    binaries=[],
    datas=[('CP210x_Windows_Drivers.zip', '.')],
    hiddenimports=['algorithm_payload', 'protected_algorithm_loader'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['algorithm_engine'],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PocketMon_v43',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PocketMon_v43',
)
