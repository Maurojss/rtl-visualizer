"""Sandboxed synthesis through podman.

The API container/host never executes a third-party binary on untrusted RTL
without isolation. This module runs Yosys inside a disposable container with:

- no network (``--network none``);
- read-only root filesystem, sources mounted read-only, only the output dir
  writable;
- all capabilities dropped, ``no-new-privileges``;
- non-root user from the image (uid 10001);
- memory and pid limits, and a wall-clock timeout on the host side.

If podman or the image is missing, :func:`available` is false and the caller
falls back to the documented policy (synthesis stays disabled).
"""

from __future__ import annotations

import shutil
# Fixed argv, never a shell string.
import subprocess  # nosec B404
import tempfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from ..core.config import settings

PODMAN_TIMEOUT = 60


def _podman() -> str | None:
    return shutil.which("podman")


@lru_cache(maxsize=4)
def image_present(image: str) -> bool:
    podman = _podman()
    if podman is None:
        return False
    try:
        # Fixed argv, shell=False.
        proc = subprocess.run(  # nosec B603
            [podman, "image", "exists", image],
            capture_output=True, text=True, timeout=10, shell=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def available() -> bool:
    return image_present(settings.sandbox_image)


def probe() -> dict:
    podman = _podman()
    return {
        "tool": "podman",
        "available": podman is not None,
        "image": settings.sandbox_image,
        "image_present": image_present(settings.sandbox_image),
        "ready": available(),
    }


@dataclass
class SandboxRun:
    returncode: int
    output: str = ""
    netlist: dict | None = None
    creator: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)


def run_yosys(top_module: str, files: list[tuple[str, str]]) -> SandboxRun:
    """Run Yosys inside the sandbox image and return the produced netlist."""
    podman = _podman()
    if podman is None or not image_present(settings.sandbox_image):
        return SandboxRun(returncode=-1, error="sandbox image is not available")

    with tempfile.TemporaryDirectory(prefix="rtlv-sbx-") as tmp:
        work = Path(tmp)
        src = work / "src"
        out = work / "out"
        src.mkdir()
        out.mkdir()
        # The container user is not our uid: it only needs to write here.
        out.chmod(0o777)
        work.chmod(0o755)
        src.chmod(0o755)

        sources: list[str] = []
        for index, (name, text) in enumerate(files):
            suffix = Path(name).suffix or ".v"
            target = src / f"src{index}{suffix}"
            target.write_text(text, encoding="utf-8")
            target.chmod(0o644)
            sources.append(f"/work/src/{target.name}")

        script = src / "run.ys"
        script.write_text(
            "\n".join(
                [
                    f"read_verilog -sv {' '.join(sources)}",
                    f"hierarchy -top {top_module}",
                    "proc",
                    "opt",
                    "write_json /work/out/netlist.json",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        script.chmod(0o644)

        command = [
            podman, "run", "--rm",
            "--network", "none",
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", "64",
            "--memory", "512m",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=32m",  # tmpfs inside the container, not a host path
            "-v", f"{src}:/work/src:ro",
            "-v", f"{out}:/work/out:rw",
            settings.sandbox_image,
            "-q", "-s", "/work/src/run.ys",
        ]

        try:
            # Podman argv is fixed here, shell=False.
            proc = subprocess.run(  # nosec B603
                command, capture_output=True, text=True,
                timeout=PODMAN_TIMEOUT, shell=False,
            )
        except subprocess.TimeoutExpired:
            return SandboxRun(
                returncode=-1, error=f"sandboxed yosys exceeded {PODMAN_TIMEOUT}s"
            )
        except OSError as exc:
            return SandboxRun(returncode=-1, error=f"could not start podman: {exc}")

        netlist_path = out / "netlist.json"
        if proc.returncode != 0 or not netlist_path.exists():
            detail = (proc.stderr or proc.stdout or "no netlist produced").strip()
            return SandboxRun(returncode=proc.returncode, output=detail[:2000])

        import json

        try:
            data = json.loads(netlist_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            return SandboxRun(
                returncode=proc.returncode,
                error=f"could not read sandboxed netlist: {exc}",
            )

        return SandboxRun(
            returncode=0,
            output=(proc.stdout or "")[:2000],
            netlist=data,
            creator=data.get("creator"),
        )
