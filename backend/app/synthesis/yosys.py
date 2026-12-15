"""Optional Yosys adapter.

The desk-level rule is simple: if the binary is absent, say so. Nothing in the
API invents synthesis numbers. When Yosys *is* installed the adapter runs it
with an explicit argument vector (never a shell string) inside a private
temporary directory, and only reports statistics that it parsed from the
netlist Yosys actually produced.

Statistics come from ``write_json`` (cell types and their real bit widths), not
from scraping the human-readable ``stat`` block: the textual block prints
*instance* counts ("1  $adff"), which would silently turn a 4-bit register into
1 flip-flop. If the JSON netlist cannot be produced, the report is an error --
it never falls back to guessed numbers.
"""

from __future__ import annotations

import json
import shutil
# Fixed argv, never a shell string.
import subprocess  # nosec B404
import tempfile
from pathlib import Path

from ..core.config import settings
from ..core.toolenv import tool_env
from ..models.ir import (
    Diagnostic,
    Module,
    Severity,
    SynthesisReport,
    SynthesisStats,
)
from . import netlist as netlist_ir
from . import sandbox

YOSYS_TIMEOUT = 30

# Cell types that are sequential. Yosys emits both generic ($adff, $sdffe) and
# gate-level ($_DFF_P_, $_SDFFE_PP0P_) names.
_FF_MARKERS = ("DFF", "SDFF", "ADFF")
_LATCH_MARKERS = ("DLATCH",)


def _binary() -> str | None:
    if settings.yosys_binary:
        return settings.yosys_binary if Path(settings.yosys_binary).exists() else None
    return shutil.which("yosys")


def unavailable(reason: str) -> SynthesisReport:
    return SynthesisReport(
        tool="yosys", available=False, status="unavailable", message=reason
    )


def run_yosys(top_module: str, files: list[tuple[str, str]]) -> SynthesisReport:
    """Run ``yosys`` on the submitted sources and parse the resulting netlist.

    Returns a report with ``status='error'`` on any failure; never raises.
    """
    # Preferred path: an isolated container. It needs no policy flag because the
    # untrusted RTL never reaches the host filesystem or network.
    if sandbox.available():
        return _run_sandboxed(top_module, files)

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
        lines = [
            f"read_verilog -sv {' '.join(sources)}",
            f"hierarchy -top {top_module}",
            "proc",
            "opt",
            "write_json netlist.json",
        ]
        script.write_text("\n".join(lines) + "\n", encoding="utf-8")

        try:
            # Yosys argv is fixed here, shell=False.
            proc = subprocess.run(  # nosec B603
                [binary, "-q", "-s", str(script.name)],
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=YOSYS_TIMEOUT,
                shell=False,
                env=tool_env(binary),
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

        netlist_path = workdir / "netlist.json"
        if proc.returncode != 0 or not netlist_path.exists():
            detail = (proc.stderr or proc.stdout or "yosys produced no netlist").strip()
            return SynthesisReport(
                tool="yosys", available=True, status="error",
                message=detail[:2000],
            )

        try:
            netlist = json.loads(netlist_path.read_text(encoding="utf-8"))
            stats = _stats_from_netlist(netlist, top_module)
        except (ValueError, KeyError, TypeError) as exc:
            return SynthesisReport(
                tool="yosys", available=True, status="error",
                message=f"could not read the netlist written by yosys: {exc}",
            )

        version = _parse_version(binary)
        modules, netlist_diags = _netlist_modules(netlist)
        return SynthesisReport(
            tool="yosys", version=version, available=True, status="ok",
            message=(
                f"gate-level statistics parsed from the yosys netlist "
                f"({stats.modules} module(s), {stats.flip_flops} FF bit(s))"
            ),
            stats=stats,
            netlist=modules,
            netlist_diagnostics=netlist_diags,
        )


def _run_sandboxed(top_module: str, files: list[tuple[str, str]]) -> SynthesisReport:
    """Run Yosys inside the podman sandbox and parse the netlist it wrote."""
    run = sandbox.run_yosys(top_module, files)
    if run.netlist is None:
        return SynthesisReport(
            tool="yosys",
            available=True,
            status="error",
            sandboxed=True,
            message=(run.error or run.output or "sandboxed yosys produced no netlist")[:2000],
        )
    try:
        stats = _stats_from_netlist(run.netlist, top_module)
    except (ValueError, KeyError, TypeError) as exc:
        return SynthesisReport(
            tool="yosys",
            available=True,
            status="error",
            sandboxed=True,
            message=f"could not read the netlist written in the sandbox: {exc}",
        )
    modules, netlist_diags = _netlist_modules(run.netlist)
    return SynthesisReport(
        tool="yosys",
        version=run.creator,
        available=True,
        status="ok",
        sandboxed=True,
        message=(
            "synthesis ran isolated (podman, --network none, read-only rootfs): "
            f"{stats.flip_flops} FF bit(s), {stats.gates} gate cell(s), "
            f"{stats.modules} module(s)"
        ),
        stats=stats,
        netlist=modules,
        netlist_diagnostics=netlist_diags,
    )


def _netlist_modules(netlist: dict) -> tuple[list[Module], list[Diagnostic]]:
    """Render the synthesized netlist without ever failing the report."""
    try:
        return netlist_ir.to_modules(netlist)
    except Exception as exc:  # pragma: no cover - defensive
        return [], [
            Diagnostic(
                severity=Severity.WARNING,
                code="SV1203",
                message=(
                    f"the synthesized netlist could not be converted to the IR: "
                    f"{exc}. Statistics above are still valid."
                ),
            )
        ]


def _parse_version(binary: str) -> str | None:
    try:
        # Version probe, shell=False.
        out = subprocess.run(  # nosec B603
            # Binary is resolved by the env check.
            [binary, "-V"],  # nosec B607
            capture_output=True, text=True, timeout=5, shell=False,
        )
        return (out.stdout or "").strip().splitlines()[0][:120]
    except Exception:
        return None


def _cell_width(cell: dict) -> int:
    """Width in bits of a cell, taken from its data ports (never guessed)."""
    connections = cell.get("connections") or {}
    for port in ("D", "A", "Y", "Q"):
        bits = connections.get(port)
        if isinstance(bits, list) and bits:
            return len(bits)
    params = cell.get("parameters") or {}
    raw = params.get("WIDTH")
    if isinstance(raw, str):
        try:
            return max(1, int(raw))
        except ValueError:
            # Yosys encodes wide parameters as binary strings, e.g. "00000100".
            if set(raw) <= {"0", "1"}:
                return max(1, int(raw, 2))
    if isinstance(raw, int):
        return max(1, raw)
    return 1


def _stats_from_netlist(netlist: dict, top_module: str) -> SynthesisStats:
    modules = netlist.get("modules") or {}
    if not isinstance(modules, dict) or not modules:
        raise ValueError("netlist has no modules")

    module = modules.get(top_module)
    if module is None:
        # hierarchy -top should leave exactly one module; pick it deterministically
        if len(modules) != 1:
            raise ValueError(
                f"top module {top_module!r} not present in netlist "
                f"(found: {', '.join(sorted(modules))})"
            )
        module = next(iter(modules.values()))

    flip_flops = 0
    latches = 0
    gates = 0
    multiplexers = 0

    for cell in (module.get("cells") or {}).values():
        cell_type = str(cell.get("type", ""))
        upper = cell_type.upper()
        width = _cell_width(cell)

        if any(marker in upper for marker in _LATCH_MARKERS):
            latches += width
        elif any(marker in upper for marker in _FF_MARKERS):
            flip_flops += width
        elif "MUX" in upper:
            multiplexers += 1
        else:
            gates += 1

    return SynthesisStats(
        flip_flops=flip_flops,
        latches=latches,
        gates=gates,
        multiplexers=multiplexers,
        modules=len(modules),
    )


def probe() -> dict:
    binary = _binary()
    box = sandbox.probe()
    return {
        "tool": "yosys",
        "available": binary is not None or box["ready"],
        "path": binary,
        "version": _parse_version(binary) if binary else None,
        "sandbox": box,
    }
