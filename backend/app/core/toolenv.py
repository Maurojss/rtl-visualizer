"""Environment helpers for local EDA binaries (Linux and Windows)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path


def tool_env(binary: str) -> dict[str, str]:
    """Copy the current environment and prepend the tool's own directory to PATH.

    Replacing PATH with a hardcoded POSIX value breaks Windows (DLL lookup,
    SystemRoot, etc.) and hides sibling tools such as ``vvp.exe`` next to
    ``iverilog.exe``.
    """
    env = os.environ.copy()
    tool_dir = str(Path(binary).resolve().parent)
    key = "PATH" if "PATH" in env or "Path" not in env else "Path"
    current = env.get(key, "")
    env[key] = tool_dir + (os.pathsep + current if current else "")
    return env


def sibling_binary(binary: str, name: str) -> str:
    """Resolve ``name`` next to ``binary`` first (e.g. vvp beside iverilog)."""
    exe = name + (".exe" if os.name == "nt" else "")
    candidate = Path(binary).resolve().with_name(exe)
    if candidate.exists():
        return str(candidate)
    return shutil.which(name) or exe
