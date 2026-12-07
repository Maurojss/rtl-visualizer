"""Optional Yosys adapter.

The desk-level rule is simple: if the binary is absent, say so. Nothing in the
API invents synthesis numbers. When Yosys *is* installed the adapter runs it
with an explicit argument vector (never a shell string) inside a private
temporary directory, and only reports statistics that it parsed from Yosys
output.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..core.config import settings
from ..models.ir import SynthesisReport, SynthesisStats

YOSYS_TIMEOUT = 30


def _binary() -> str | None:
    if settings.yosys_binary:
        return settings.yosys_binary if Path(settings.yosys_binary).exists() else None
    return shutil.which("yosys")


def unavailable(reason: str) -> SynthesisReport:
    return SynthesisReport(
        tool="yosys", available=False, status="unavailable", message=reason
    )


def run_yosys(top_module: str, files: list[tuple[str, str]]) -> SynthesisReport:
    """Run ``yosys`` on the submitted sources and parse its statistic output.

    Returns a report with ``status='error'`` on any failure; never raises.
    """
    binary = _binary()
    if binary is None:
        return unavailable(
            "Yosys is not installed on this host, so no gate-level netlist was "
            "produced. The RTL structural view below comes from the built-in "
            "elaborator, not from synthesis."
        )

    if not settings.allow_unsandboxed_synthesis:
        return SynthesisReport(
            tool="yosys",
            available=True,
            status="unavailable",
            message=(
                "Yosys is installed but synthesis is disabled: running an EDA "
                "binary on untrusted RTL without container isolation is blocked by "
                "policy. Enable it only inside the sandbox image "
                "(RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1 for a trusted, isolated host)."
            ),
        )

    with tempfile.TemporaryDirectory(prefix="rtlv-yosys-") as tmp:
        workdir = Path(tmp)
        sources: list[str] = []
        for index, (name, text) in enumerate(files):
            safe = workdir / f"src{index}{Path(name).suffix or '.v'}"
            safe.write_text(text, encoding="utf-8")
            sources.append(safe.name)

        script = workdir / "run.ys"
        # read_verilog -sv handles the subset; hierarchy -top selects the DUT
        lines = [f"read_verilog -sv {' '.join(sources)}", f"hierarchy -top {top_module}",
                 "proc", "opt", "stat"]
        script.write_text("\n".join(lines) + "\n", encoding="utf-8")

        try:
            proc = subprocess.run(
                [binary, "-q", "-s", str(script.name)],
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=YOSYS_TIMEOUT,
                shell=False,
                env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
            )
        except subprocess.TimeoutExpired:
            return SynthesisReport(
                tool="yosys", available=True, status="error",
                message=f"yosys exceeded {YOSYS_TIMEOUT}s",
            )
        except OSError as exc:
            return SynthesisReport(
                tool="yosys", available=False, status="error",
                message=f"could not start yosys: {exc}",
            )

        if proc.returncode != 0:
            return SynthesisReport(
                tool="yosys", available=True, status="error",
                message=(proc.stderr or proc.stdout or "yosys failed").strip()[:2000],
            )

        stats = _parse_stat(proc.stdout + proc.stderr)
        version = _parse_version(binary)
        return SynthesisReport(
            tool="yosys", version=version, available=True, status="ok",
            message="gate-level statistics parsed from yosys 'stat'",
            stats=stats,
        )


def _parse_version(binary: str) -> str | None:
    try:
        out = subprocess.run(
            [binary, "-V"], capture_output=True, text=True, timeout=5, shell=False
        )
        return (out.stdout or "").strip().splitlines()[0][:120]
    except Exception:
        return None


def _parse_stat(text: str) -> SynthesisStats:
    """Extract the cell counters from the last '=== design hierarchy ===' block."""
    cells: dict[str, int] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or "=" in stripped[:3]:
            continue
        parts = stripped.split()
        if len(parts) < 2 or not parts[-1].isdigit():
            continue
        name = parts[-2]
        if name.startswith("$") or name.startswith("$_"):
            cells[name] = int(parts[-1])

    ff = sum(v for k, v in cells.items() if "DFF" in k.upper() or "SDFF" in k.upper())
    latches = sum(v for k, v in cells.items() if "DLATCH" in k.upper())
    mux = sum(v for k, v in cells.items() if "MUX" in k.upper())
    gates = sum(
        v for k, v in cells.items()
        if k.startswith("$_") and "DFF" not in k.upper()
    )
    return SynthesisStats(flip_flops=ff, latches=latches, gates=gates,
                          multiplexers=mux)


def probe() -> dict:
    binary = _binary()
    return {
        "tool": "yosys",
        "available": binary is not None,
        "path": binary,
        "version": _parse_version(binary) if binary else None,
    }
