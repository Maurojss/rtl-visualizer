# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the RTL Visualizer Windows desktop app (onedir)."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

# SPECPATH is the directory containing this .spec file
# (<repo>/scripts/windows), so the repo root is one level above scripts/.
root = Path(SPECPATH).resolve().parents[1]
backend = root / "backend"
if str(backend) not in sys.path:
    sys.path.insert(0, str(backend))

hiddenimports = collect_submodules("uvicorn") + collect_submodules("app")
for package in ("webview", "clr_loader", "pythonnet"):
    try:
        hiddenimports += collect_submodules(package)
    except Exception:
        pass

a = Analysis(
    [str(root / "desktop.py")],
    pathex=[str(root), str(backend)],
    binaries=[],
    datas=[
        (str(root / "frontend" / "dist"), "frontend/dist"),
        (str(root / "examples"), "examples"),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RTLVisualizer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="RTLVisualizer",
)
