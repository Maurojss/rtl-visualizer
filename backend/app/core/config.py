"""Runtime configuration. All limits are explicit so they can be tested."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

ALLOWED_EXTENSIONS: frozenset[str] = frozenset({".v", ".sv", ".vh", ".svh"})

MAX_FILE_BYTES = 2 * 1024 * 1024          # 2 MiB per file
MAX_REQUEST_BYTES = 6 * 1024 * 1024       # 6 MiB per request
MAX_FILES_PER_REQUEST = 32
MAX_MODULES = 200
MAX_SOURCE_LINES = 20_000
MAX_INSTANCE_DEPTH = 16

ANALYSIS_TIMEOUT_SECONDS = 20


@dataclass(frozen=True)
class Settings:
    allowed_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            o.strip()
            for o in os.getenv(
                "RTLV_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if o.strip()
        )
    )
    max_file_bytes: int = int(os.getenv("RTLV_MAX_FILE_BYTES", MAX_FILE_BYTES))
    max_request_bytes: int = int(
        os.getenv("RTLV_MAX_REQUEST_BYTES", MAX_REQUEST_BYTES)
    )
    max_files: int = int(os.getenv("RTLV_MAX_FILES", MAX_FILES_PER_REQUEST))
    max_modules: int = int(os.getenv("RTLV_MAX_MODULES", MAX_MODULES))
    max_source_lines: int = int(os.getenv("RTLV_MAX_SOURCE_LINES", MAX_SOURCE_LINES))
    yosys_binary: str | None = os.getenv("RTLV_YOSYS_BIN") or None
    # Running a third-party binary on untrusted input without a container is
    # exactly what the security rules forbid, so it is opt-in.
    allow_unsandboxed_synthesis: bool = (
        os.getenv("RTLV_ALLOW_UNSANDBOXED_SYNTHESIS", "0") == "1"
    )
    # Container image used for isolated synthesis. Built from
    # docker/Dockerfile.sandbox; the adapter never builds it at runtime.
    sandbox_image: str = os.getenv("RTLV_SANDBOX_IMAGE", "rtlv-yosys:0.1")
    analysis_timeout_seconds: float = float(
        os.getenv("RTLV_ANALYSIS_TIMEOUT", "20")
    )

    # --- simulation ------------------------------------------------------- #
    iverilog_binary: str | None = os.getenv("RTLV_IVERILOG_BIN") or None
    # Same rule as synthesis: executing a simulator on untrusted RTL without a
    # container is opt-in, for a trusted local toolbox.
    allow_unsandboxed_simulation: bool = (
        os.getenv("RTLV_ALLOW_UNSANDBOXED_SIMULATION", "0") == "1"
    )
    simulation_image: str = os.getenv("RTLV_SIM_IMAGE", "rtlv-sim:0.1")
    simulation_timeout_seconds: float = float(os.getenv("RTLV_SIM_TIMEOUT", "25"))
    max_vcd_bytes: int = int(os.getenv("RTLV_MAX_VCD_BYTES", 8 * 1024 * 1024))


settings = Settings()
