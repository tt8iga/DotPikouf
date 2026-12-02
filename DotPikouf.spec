# -*- mode: python ; coding: utf-8 -*-

from pathlib import PureWindowsPath


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('licenses/Microsoft-Distributable-Code.txt', 'licenses')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['av', 'numpy', 'ssl', '_ssl', '_hashlib'],
    noarchive=False,
    optimize=0,
)
# Windows supplies UCRT. The user installs VC++ Runtime directly from Microsoft.
a.binaries = [
    entry for entry in a.binaries
    if not (
        (name := PureWindowsPath(entry[0]).name.lower()).startswith(
            ('vcruntime', 'msvcp', 'concrt', 'api-ms-win-', 'ext-ms-win-')
        ) or name == 'ucrtbase.dll'
    )
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='DotPikouf',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='assets/windows-version.txt',
    icon=['assets/dotpikouf.ico'],
)
