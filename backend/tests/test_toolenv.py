"""Local EDA tool environment helpers (must keep working on Windows)."""

from __future__ import annotations

import os
from pathlib import Path

from app.core.toolenv import sibling_binary, tool_env


def test_tool_env_prepends_tool_dir_and_preserves_environment(monkeypatch):
    monkeypatch.setenv("RTLV_TEST_KEEP", "yes")
    monkeypatch.setenv("PATH", "/usr/bin")
    env = tool_env("/opt/eda/bin/yosys")
    assert env["RTLV_TEST_KEEP"] == "yes"
    assert env["PATH"].split(os.pathsep)[0] == "/opt/eda/bin"


def test_sibling_binary_finds_vvp_next_to_iverilog(tmp_path: Path):
    binary = tmp_path / "iverilog"
    vvp = tmp_path / "vvp"
    binary.write_text("", encoding="utf-8")
    vvp.write_text("", encoding="utf-8")
    assert sibling_binary(str(binary), "vvp") == str(vvp)
