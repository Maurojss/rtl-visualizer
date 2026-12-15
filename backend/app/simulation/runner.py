"""Run Icarus Verilog, isolated when possible.

The same policy as synthesis applies, for a stronger reason: Verilog is
Turing-complete. A submission can loop forever, allocate unboundedly, pollute a
terminal or read a file through ``$fopen``. Therefore:

* preferred path: the ``rtlv-sim`` container, no network, read-only root,
  all capabilities dropped, non-root, pids/memory limits;
* local binary: only when ``RTLV_ALLOW_UNSANDBOXED_SIMULATION=1``, for a trusted
  toolbox;
* the VCD is capped before parsing, so a runaway dump cannot exhaust the API.

Nothing here guesses a waveform. If the tool is absent, the report says so.
"""

from __future__ import annotations

import shutil
# Fixed argv, never a shell string.
import subprocess  # nosec B404
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..core.config import settings
from ..core.toolenv import sibling_binary, tool_env

COMPILE_TIMEOUT = 20
RUN_TIMEOUT = 20
OUTPUT_LIMIT = 4000

# Mirrors the hardening used by ../synthesis/sandbox.py on purpose: both
# containers must be equally locked down, and a review of one is a review of
# the other.
HARDENING = [
    "--network", "none",
    "--read-only",
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
    "--pids-limit", "64",
]


@dataclass
class SimRun:
    returncode: int = -1
    vcd: str | None = None
    version: str | None = None
    sandboxed: bool = False
    error: str | None = None
    output: str = ""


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


def _binary() -> str | None:
    if settings.iverilog_binary:
        return (
            settings.iverilog_binary
            if Path(settings.iverilog_binary).exists()
            else None
        )
    return shutil.which("iverilog")


def available() -> bool:
    """True when a policy-allowed backend exists."""
    if image_present(settings.simulation_image):
        return True
    return _binary() is not None and settings.allow_unsandboxed_simulation


def probe() -> dict:
    podman = _podman()
    return {
        "tool": "iverilog",
        "available": available(),
        "podman": podman is not None,
        "image": settings.simulation_image,
        "image_present": image_present(settings.simulation_image),
        "local_binary": _binary(),
        "unsandboxed_allowed": settings.allow_unsandboxed_simulation,
    }


def run(sources: list[tuple[str, str]], bench: str) -> SimRun:
    """Compile and run the bench against the sources; never raises."""
    if image_present(settings.simulation_image):
        return _run_sandboxed(sources, bench)
    binary = _binary()
    if binary is None:
        return SimRun(
            error=(
                "Icarus Verilog is not installed and the sandbox image "
                f"'{settings.simulation_image}' is not available"
            )
        )
    if not settings.allow_unsandboxed_simulation:
        return SimRun(
            error=(
                "Icarus Verilog is installed but simulation is disabled: running "
                "a simulator on untrusted RTL without container isolation is "
                "blocked by policy (RTLV_ALLOW_UNSANDBOXED_SIMULATION=1 for a "
                "trusted, isolated host)"
            )
        )
    return _run_local(binary, sources, bench)


def _write_sources(
    folder: Path, sources: list[tuple[str, str]], bench: str
) -> list[str]:
    names: list[str] = []
    for index, (name, text) in enumerate(sources):
        suffix = Path(name).suffix or ".v"
        target = folder / f"src{index}{suffix}"
        target.write_text(text, encoding="utf-8")
        target.chmod(0o644)
        names.append(target.name)
    bench_path = folder / "tb.sv"
    bench_path.write_text(bench, encoding="utf-8")
    bench_path.chmod(0o644)
    return names


def _read_vcd(path: Path) -> tuple[str | None, str | None]:
    if not path.exists():
        return None, "the simulator produced no waves.vcd"
    size = path.stat().st_size
    if size > settings.max_vcd_bytes:
        return None, (
            f"the waveform is {size} bytes, above the "
            f"{settings.max_vcd_bytes}-byte limit; reduce the cycle count"
        )
    try:
        return path.read_text(encoding="utf-8", errors="replace"), None
    except OSError as exc:
        return None, f"could not read waves.vcd: {exc}"


def _version_line(text: str) -> str | None:
    for line in text.splitlines():
        if "Icarus Verilog" in line:
            return line.strip()[:120]
    return None


def _run_local(binary: str, sources: list[tuple[str, str]], bench: str) -> SimRun:
    with tempfile.TemporaryDirectory(prefix="rtlv-sim-") as tmp:
        work = Path(tmp)
        names = _write_sources(work, sources, bench)
        env = tool_env(binary)
        compile_command = [binary, "-g2012", "-o", "sim.vvp", "tb.sv", *names]
        try:
            # Iverilog argv is fixed here, shell=False.
            compiled = subprocess.run(  # nosec B603
                compile_command,
                cwd=work,
                capture_output=True,
                text=True,
                timeout=COMPILE_TIMEOUT,
                shell=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return SimRun(error=f"iverilog exceeded {COMPILE_TIMEOUT}s")
        except OSError as exc:
            return SimRun(error=f"could not start iverilog: {exc}")

        if compiled.returncode != 0:
            detail = (compiled.stderr or compiled.stdout or "compilation failed")
            return SimRun(
                returncode=compiled.returncode,
                output=detail[:OUTPUT_LIMIT],
                error="the generated testbench or the sources did not compile",
            )

        try:
            # Vvp comes from the checked Icarus install, shell=False.
            simulated = subprocess.run(  # nosec B603 B607
                [sibling_binary(binary, "vvp"), "-n", "sim.vvp"],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=RUN_TIMEOUT,
                shell=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return SimRun(error=f"the simulation exceeded {RUN_TIMEOUT}s")
        except OSError as exc:
            return SimRun(error=f"could not start vvp: {exc}")

        if simulated.returncode != 0:
            detail = (simulated.stderr or simulated.stdout or "simulation failed")
            return SimRun(
                returncode=simulated.returncode,
                output=detail[:OUTPUT_LIMIT],
                error="the simulation aborted",
            )

        vcd, problem = _read_vcd(work / "waves.vcd")
        if vcd is None:
            return SimRun(
                returncode=simulated.returncode,
                output=(simulated.stdout or "")[:OUTPUT_LIMIT],
                error=problem,
            )
        return SimRun(
            returncode=0,
            vcd=vcd,
            version=_version_line(_binary_version(binary)),
            output=(simulated.stdout or "")[:OUTPUT_LIMIT],
        )


def _binary_version(binary: str) -> str:
    try:
        # Version probe, shell=False.
        proc = subprocess.run(  # nosec B603
            [binary, "-V"], capture_output=True, text=True, timeout=5, shell=False
        )
        return (proc.stdout or "") + (proc.stderr or "")
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _run_sandboxed(sources: list[tuple[str, str]], bench: str) -> SimRun:
    podman = _podman()
    if podman is None:
        return SimRun(error="podman is not available")

    with tempfile.TemporaryDirectory(prefix="rtlv-sbx-sim-") as tmp:
        work = Path(tmp)
        src = work / "src"
        out = work / "out"
        src.mkdir()
        out.mkdir()
        out.chmod(0o777)
        work.chmod(0o755)
        src.chmod(0o755)

        names = _write_sources(src, sources, bench)
        inputs = " ".join(f"/work/src/{name}" for name in names)
        script = src / "run.sh"
        script.write_text(
            "\n".join(
                [
                    "set -e",
                    "cd /work/out",
                    f"/usr/bin/iverilog -g2012 -o sim.vvp /work/src/tb.sv {inputs}",
                    "/usr/bin/iverilog -V 2>&1 | head -n 1 > version.txt || true",
                    "/usr/bin/vvp -n sim.vvp",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        script.chmod(0o644)

        command = [
            podman, "run", "--rm",
            *HARDENING,
            "--memory", "256m",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",  # tmpfs inside the container, not a host path
            "-v", f"{src}:/work/src:ro",
            "-v", f"{out}:/work/out:rw",
            settings.simulation_image,
            "/bin/sh", "/work/src/run.sh",
        ]

        try:
            # Podman argv is fixed here, shell=False.
            proc = subprocess.run(  # nosec B603
                command, capture_output=True, text=True,
                timeout=settings.simulation_timeout_seconds, shell=False,
            )
        except subprocess.TimeoutExpired:
            return SimRun(
                error=(
                    "the sandboxed simulation exceeded "
                    f"{settings.simulation_timeout_seconds}s"
                )
            )
        except OSError as exc:
            return SimRun(error=f"could not start podman: {exc}")

        detail = (proc.stderr or proc.stdout or "").strip()
        if proc.returncode != 0:
            return SimRun(
                returncode=proc.returncode,
                output=detail[:OUTPUT_LIMIT],
                error="the generated testbench or the sources did not compile or run",
            )

        vcd, problem = _read_vcd(out / "waves.vcd")
        if vcd is None:
            return SimRun(
                returncode=proc.returncode,
                output=detail[:OUTPUT_LIMIT],
                error=problem,
            )

        version = None
        version_file = out / "version.txt"
        if version_file.exists():
            version = _version_line(version_file.read_text(
                encoding="utf-8", errors="replace"
            ))

        return SimRun(
            returncode=0,
            vcd=vcd,
            version=version,
            sandboxed=True,
            output=detail[:OUTPUT_LIMIT],
        )
