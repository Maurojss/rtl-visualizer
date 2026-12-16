#!/usr/bin/env python3
"""End-to-end smoke test for a portable RTL Visualizer package.

Starts the API with the package's own Python, analyzes ``counter.sv`` (must
produce a real Yosys netlist) and simulates it (must produce an Icarus VCD).
This is the test that catches missing Windows DLLs/VPI modules before release.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _multipart(files: list[tuple[str, bytes]], fields: dict[str, str]) -> tuple[bytes, str]:
    boundary = "----rtlv" + uuid.uuid4().hex
    lines: list[bytes] = []
    for name, value in fields.items():
        lines += [
            f"--{boundary}".encode(),
            f'Content-Disposition: form-data; name="{name}"'.encode(),
            b"",
            value.encode(),
        ]
    for filename, data in files:
        lines += [
            f"--{boundary}".encode(),
            f'Content-Disposition: form-data; name="files"; filename="{filename}"'.encode(),
            b"Content-Type: text/plain",
            b"",
            data,
        ]
    lines.append(f"--{boundary}--".encode())
    lines.append(b"")
    return b"\r\n".join(lines), f"multipart/form-data; boundary={boundary}"


def _call(url: str, files: list[tuple[str, bytes]], fields: dict[str, str]) -> dict:
    body, content_type = _multipart(files, fields)
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": content_type}, method="POST"
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=90) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:2000]
        raise SystemExit(f"HTTP {exc.code} from {url}:\n{detail}") from None


def _wait_health(base: str, process: subprocess.Popen[str], timeout: float = 45.0) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise SystemExit(f"server exited early (code {process.returncode}):\n{output}")
        try:
            with opener.open(base + "/api/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise SystemExit("server did not become ready in time")


def _server_env(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["RTLV_ALLOW_UNSANDBOXED_SYNTHESIS"] = "1"
    env["RTLV_ALLOW_UNSANDBOXED_SIMULATION"] = "1"
    tools_bin = root / "tools" / "bin"
    yosys = tools_bin / "yosys.exe"
    iverilog = tools_bin / "iverilog.exe"
    if yosys.is_file():
        env["RTLV_YOSYS_BIN"] = str(yosys)
    if iverilog.is_file():
        env["RTLV_IVERILOG_BIN"] = str(iverilog)
    if tools_bin.is_dir():
        env["PATH"] = str(tools_bin) + os.pathsep + env.get("PATH", "")
    return env


def run(root: Path, python: str) -> None:
    root = root.resolve()
    source = (root / "examples" / "counter" / "counter.sv").read_bytes()
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    cmd = [
        python, "-m", "uvicorn", "app.main:app",
        "--app-dir", str(root / "backend"),
        "--host", "127.0.0.1", "--port", str(port),
        "--log-level", "warning",
    ]
    process = subprocess.Popen(
        cmd,
        cwd=root,
        env=_server_env(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_health(base, process)
        files = [("counter.sv", source)]

        analysis = _call(
            base + "/api/analyze",
            files,
            {
                "project_name": "windows-smoke",
                "top_module": "counter",
                "run_synthesis": "true",
            },
        )
        synthesis = analysis.get("synthesis") or {}
        if synthesis.get("status") != "ok":
            raise SystemExit(
                "synthesis did not run: "
                f"{synthesis.get('status')} - {synthesis.get('message')}"
            )
        cells = sum(len(m.get("components", [])) for m in synthesis.get("netlist", []))
        if cells == 0:
            raise SystemExit("synthesis reported ok but produced an empty netlist")
        print(f"analyze: ok, {cells} netlist component(s), {synthesis.get('message')}")

        simulation = _call(
            base + "/api/simulate",
            files,
            {
                "project_name": "windows-smoke",
                "top_module": "counter",
                "cycles": "8",
                "seed": "1",
            },
        )
        if simulation.get("status") != "ok":
            raise SystemExit(
                "simulation did not run: "
                f"{simulation.get('status')} - {simulation.get('message')}"
            )
        edges = simulation.get("sample_times_ns") or []
        signals = simulation.get("signals") or []
        if not edges or not signals:
            raise SystemExit("simulation reported ok without waveform samples")
        print(
            f"simulate: ok, {len(edges)} edge(s), {len(signals)} signal(s), "
            f"{simulation.get('version')}"
        )
    finally:
        process.terminate()
        try:
            output, _ = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            output, _ = process.communicate()
        if process.returncode not in (0, -15, 1, 3221225786):
            print(output, file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Python executable of the package (python\\python.exe in the zip)",
    )
    args = parser.parse_args()
    run(args.root, args.python)
    print("smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
