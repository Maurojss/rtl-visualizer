#!/usr/bin/env python3
"""Build the zero-install Windows portable package.

The package contains:
  * CPython embeddable for Windows (python\\);
  * Windows wheels for the backend runtime, extracted into site-packages;
  * Yosys + Icarus Verilog from the pinned OSS CAD Suite release;
  * the built frontend (frontend/dist) and the examples.

Run on Windows or Linux (the wheels are downloaded for win_amd64 explicitly).
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Iterable

PYTHON_VERSION = "3.12.10"
OSS_TAG = "2026-12-15"
OSS_NAME = f"oss-cad-suite-windows-x64-{OSS_TAG.replace('-', '')}.tgz"
OSS_URL = (
    "https://github.com/YosysHQ/oss-cad-suite-build/releases/download/"
    f"{OSS_TAG}/{OSS_NAME}"
)

OSS_EXES = [
    "oss-cad-suite/bin/yosys.exe",
    "oss-cad-suite/bin/iverilog.exe",
    "oss-cad-suite/bin/vvp.exe",
    "oss-cad-suite/bin/libvvp-1.dll",
]
OSS_DLLS = [
    "libgcc_s_seh-1.dll",
    "libwinpthread-1.dll",
    "libstdc++-6.dll",
    "libffi-8.dll",
    "libreadline8.dll",
    "tcl86.dll",
    "zlib1.dll",
    "libtermcap-0.dll",
    "libbz2-1.dll",
]
OSS_PREFIXES = [
    "oss-cad-suite/lib/ivl/",
    "oss-cad-suite/share/yosys/",
]
# vhdlpp.exe (15 MB) and vhdl.tgt (5 MB) are VHDL tools; the desk only uses
# Verilog. Keep every VPI module, including vhdl_sys.vpi, because vvp loads
# them at startup.
OSS_SKIP = {"vhdlpp.exe", "vhdl.tgt"}

# Windows DLLs that ship with the OS (and are therefore not bundled).
SYSTEM_DLLS = {
    "advapi32.dll", "bcrypt.dll", "cfgmgr32.dll", "comctl32.dll", "comdlg32.dll",
    "crypt32.dll", "dbghelp.dll", "dnsapi.dll", "dwmapi.dll", "gdi32.dll",
    "imm32.dll", "iphlpapi.dll", "kernel32.dll", "mpr.dll", "msvcrt.dll",
    "netapi32.dll", "ntdll.dll", "ole32.dll", "oleaut32.dll", "powrprof.dll",
    "psapi.dll", "rpcrt4.dll", "secur32.dll", "setupapi.dll", "shell32.dll",
    "shlwapi.dll", "user32.dll", "userenv.dll", "uxtheme.dll", "version.dll",
    "winmm.dll", "winspool.drv", "wintrust.dll", "ws2_32.dll",
}


def _download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        print(f"using cached {target} ({target.stat().st_size / 1e6:.0f} MB)")
        return
    print(f"downloading {url}")
    tmp = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url) as response, tmp.open("wb") as out:
        shutil.copyfileobj(response, out, length=1024 * 1024)
    tmp.replace(target)
    print(f"downloaded {target} ({target.stat().st_size / 1e6:.0f} MB)")


def _extract_members(archive: Path, target: Path) -> None:
    def keep(name: str) -> bool:
        return name in OSS_EXES or any(
            name == f"oss-cad-suite/lib/{dll}" for dll in OSS_DLLS
        ) or any(name.startswith(prefix) for prefix in OSS_PREFIXES)

    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = [m for m in tar.getmembers() if keep(m.name)]
        if not members:
            raise SystemExit(f"no expected files found in {archive}")
        try:
            tar.extractall(target, members=members, filter="data")
        except TypeError:  # Python < 3.12
            tar.extractall(target, members=members)


def _install_wheels(root: Path, site_packages: Path, wheels: Path) -> None:
    if wheels.exists():
        shutil.rmtree(wheels)
    wheels.mkdir(parents=True)
    cmd = [
        sys.executable, "-m", "pip", "download", "-q", "-d", str(wheels),
        "--only-binary=:all:", "--platform", "win_amd64",
        "--python-version", "3.12", "--implementation", "cp", "--abi", "cp312",
        "-r", str(root / "backend" / "requirements-runtime.txt"),
    ]
    subprocess.run(cmd, check=True)
    site_packages.mkdir(parents=True, exist_ok=True)
    count = 0
    for wheel in sorted(wheels.glob("*.whl")):
        with zipfile.ZipFile(wheel) as z:
            z.extractall(site_packages)
        count += 1
    print(f"installed {count} wheels into {site_packages}")


def _pe_imports(path: Path) -> list[str]:
    """Read the DLL import table of a PE file without external tools."""
    data = path.read_bytes()
    if data[:2] != b"MZ":
        return []
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        return []
    coff = pe + 4
    sections = struct.unpack_from("<H", data, coff + 2)[0]
    optional_size = struct.unpack_from("<H", data, coff + 16)[0]
    optional = coff + 20
    magic = struct.unpack_from("<H", data, optional)[0]
    directories = optional + (96 if magic == 0x10B else 112)
    import_rva, _ = struct.unpack_from("<II", data, directories + 8)
    if import_rva == 0:
        return []

    table: list[tuple[int, int, int, int]] = []
    for index in range(sections):
        offset = optional + optional_size + index * 40
        virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from(
            "<IIII", data, offset + 8
        )
        table.append((virtual_address, max(virtual_size, raw_size), raw_pointer, raw_size))

    def offset_of(rva: int) -> int | None:
        for virtual_address, size, raw_pointer, raw_size in table:
            if virtual_address <= rva < virtual_address + size:
                delta = rva - virtual_address
                if delta >= raw_size:
                    return None
                return raw_pointer + delta
        return None

    imports: list[str] = []
    descriptor = offset_of(import_rva)
    while descriptor is not None:
        name_rva = struct.unpack_from("<I", data, descriptor + 12)[0]
        if name_rva == 0:
            break
        name_offset = offset_of(name_rva)
        if name_offset is None:
            break
        end = data.index(b"\0", name_offset)
        imports.append(data[name_offset:end].decode("ascii", "replace"))
        descriptor += 20
    return imports


def _check_tools(tools: Path) -> None:
    """Fail the build if a bundled PE imports a DLL that is not present."""
    binaries = [
        p for p in tools.rglob("*")
        if p.is_file() and p.suffix.lower() in {".exe", ".dll", ".vpi"}
    ]
    missing: dict[str, set[str]] = {}
    for binary in binaries:
        for dll in _pe_imports(binary):
            name = dll.lower()
            if name in SYSTEM_DLLS or name.startswith("api-ms-win-"):
                continue
            if not (tools / "bin" / dll).is_file() and not (binary.parent / dll).is_file():
                missing.setdefault(dll, set()).add(str(binary.relative_to(tools)))
    if missing:
        detail = "\n".join(
            f"  {dll}: {', '.join(sorted(owners))}" for dll, owners in sorted(missing.items())
        )
        raise SystemExit(f"missing DLL dependencies in portable tools:\n{detail}")


def _copy_tree(src: Path, dst: Path) -> None:
    shutil.copytree(
        src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )


def _copy_bat(src: Path, dst: Path) -> None:
    data = src.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    dst.write_bytes(data)


def build(args: argparse.Namespace) -> Path:
    root = args.root.resolve()
    out_dir = args.out.resolve()
    work = args.work.resolve()
    portable = work / "rtl-visualizer"
    if portable.exists():
        shutil.rmtree(portable)
    portable.mkdir(parents=True)

    if not (root / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("frontend/dist is missing; run: cd frontend && npm run build")

    # --- embeddable Python -------------------------------------------------
    py_zip = work / f"python-{args.python_version}-embed-amd64.zip"
    _download(
        f"https://www.python.org/ftp/python/{args.python_version}/"
        f"python-{args.python_version}-embed-amd64.zip",
        py_zip,
    )
    python_dir = portable / "python"
    with zipfile.ZipFile(py_zip) as z:
        z.extractall(python_dir)
    tag = "".join(args.python_version.split(".")[:2])  # 3.12 -> 312
    pth = python_dir / f"python{tag}._pth"
    pth.write_text(
        f"python{tag}.zip\n.\nLib\\site-packages\nimport site\n", encoding="utf-8"
    )
    _install_wheels(root, python_dir / "Lib" / "site-packages", work / "wheels")

    # --- EDA tools ---------------------------------------------------------
    oss_archive = args.oss_archive.resolve()
    _download(args.oss_url, oss_archive)
    oss_tmp = work / "oss"
    if oss_tmp.exists():
        shutil.rmtree(oss_tmp)
    print("extracting Yosys/Icarus subset...")
    _extract_members(oss_archive, oss_tmp)
    src = oss_tmp / "oss-cad-suite"
    tools = portable / "tools"
    (tools / "bin").mkdir(parents=True)
    (tools / "lib" / "ivl").mkdir(parents=True)
    (tools / "share" / "yosys").mkdir(parents=True)

    for exe in OSS_EXES:
        shutil.copy2(src / exe.removeprefix("oss-cad-suite/"), tools / "bin" / Path(exe).name)
    for dll in OSS_DLLS:
        shutil.copy2(src / "lib" / dll, tools / "bin" / dll)
    for item in (src / "lib" / "ivl").iterdir():
        if item.name in OSS_SKIP:
            continue
        if item.is_dir():
            _copy_tree(item, tools / "lib" / "ivl" / item.name)
        else:
            shutil.copy2(item, tools / "lib" / "ivl" / item.name)
    for item in (src / "share" / "yosys").iterdir():
        if item.is_file():
            shutil.copy2(item, tools / "share" / "yosys" / item.name)
        elif item.name == "include":
            _copy_tree(item, tools / "share" / "yosys" / "include")
    (tools / "README.txt").write_text(
        "Yosys (ISC) e Icarus Verilog (GPL v2+) portateis para Windows.\n"
        f"Fonte: OSS CAD Suite {OSS_TAG} - https://github.com/YosysHQ/oss-cad-suite-build\n",
        encoding="utf-8",
    )
    _check_tools(tools)

    # --- project files -----------------------------------------------------
    for name in ("desktop.py", "README-WINDOWS.txt", "README.md", "LICENSE"):
        shutil.copy2(root / name, portable / name)
    for name in ("iniciar.bat", "iniciar-desktop.bat"):
        _copy_bat(root / name, portable / name)
    (portable / "docs").mkdir()
    shutil.copy2(root / "docs" / "WINDOWS.md", portable / "docs" / "WINDOWS.md")
    _copy_tree(root / "backend" / "app", portable / "backend" / "app")
    (portable / "backend").mkdir(exist_ok=True)
    for name in (
        "requirements.txt",
        "requirements-runtime.txt",
        "requirements-desktop.txt",
        "requirements-build.txt",
    ):
        shutil.copy2(root / "backend" / name, portable / "backend" / name)
    _copy_tree(root / "frontend" / "dist", portable / "frontend" / "dist")
    _copy_tree(root / "examples", portable / "examples")

    # --- zip ---------------------------------------------------------------
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "rtl-visualizer-windows-portable.zip"
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(portable.rglob("*")):
            if path.is_file():
                z.write(path, f"rtl-visualizer/{path.relative_to(portable)}")
    print(f"portable package: {target} ({target.stat().st_size / 1e6:.1f} MB)")
    return target


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--work", type=Path, default=None)
    parser.add_argument("--python-version", default=PYTHON_VERSION)
    parser.add_argument("--oss-url", default=OSS_URL)
    parser.add_argument(
        "--oss-archive",
        type=Path,
        default=None,
        help="cached OSS CAD Suite archive (downloaded when missing)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    root = args.root.resolve()
    args.out = args.out or root / "dist-windows"
    args.work = args.work or root / "build-windows" / "portable"
    args.oss_archive = args.oss_archive or args.work / OSS_NAME
    build(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
