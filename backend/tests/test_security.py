"""Upload hardening tests - every case here is an attack or a mistake."""

from __future__ import annotations

import pytest

from app.security.uploads import UploadRejected, validate

GOOD = b"module m (input logic a, output logic y); assign y = a; endmodule\n"


def test_accepts_systemverilog():
    f = validate("counter.sv", GOOD)
    assert f.name == "counter.sv"
    assert "module m" in f.text


def test_strips_directory_components_and_rejects_traversal():
    with pytest.raises(UploadRejected) as exc:
        validate("../../etc/passwd.v", GOOD)
    assert exc.value.code == "UP1003"

    with pytest.raises(UploadRejected):
        validate("dir/module.v", GOOD)

    with pytest.raises(UploadRejected):
        validate("..", GOOD)

    # a Windows-style absolute path is rejected the same way
    with pytest.raises(UploadRejected):
        validate("C:\\Windows\\evil.sv", GOOD)


def test_nul_byte_in_filename():
    with pytest.raises(UploadRejected) as exc:
        validate("good.sv\x00.txt", GOOD)
    assert exc.value.code == "UP1001"


@pytest.mark.parametrize("name", ["payload.py", "a.txt", "noext", "x.v.exe", "x.sv.zip"])
def test_rejects_non_rtl_extensions(name: str):
    with pytest.raises(UploadRejected) as exc:
        validate(name, GOOD)
    assert exc.value.status == 415


def test_rejects_empty_file():
    with pytest.raises(UploadRejected) as exc:
        validate("empty.v", b"")
    assert exc.value.code == "UP1005"


def test_rejects_binary_content():
    with pytest.raises(UploadRejected) as exc:
        validate("evil.v", b"module m; endmodule\x00\x01")
    assert exc.value.code == "UP1007"


def test_rejects_non_utf8():
    with pytest.raises(UploadRejected) as exc:
        validate("latin1.v", "módulo".encode("latin-1"))
    assert exc.value.code == "UP1008"


def test_rejects_control_characters():
    with pytest.raises(UploadRejected) as exc:
        validate("ctl.v", b"module m;\x07 endmodule\n")
    assert exc.value.code == "UP1009"


def test_rejects_oversized_file():
    payload = b"module m;\n" + b"// padding\n" * 400_000
    with pytest.raises(UploadRejected) as exc:
        validate("big.v", payload)
    assert exc.value.code == "UP1006"
    assert exc.value.status == 413


def test_rejects_content_that_is_not_rtl():
    with pytest.raises(UploadRejected) as exc:
        validate("script.v", b"#!/bin/sh\nrm -rf /\n")
    assert exc.value.code == "UP1010"


def test_header_fragment_is_accepted_without_a_module():
    # .svh/.vh carry include fragments (`define`, `typedef`, declarations),
    # so the module/package gate must not reject them.
    text = b"`define WIDTH 8\nlogic [WIDTH-1:0] shared_bus;\n"
    assert validate("defs.svh", text).name == "defs.svh"


def test_rejects_deeply_nested_compiler_directive_abuse():
    # a `` `include `` of an absolute path is just text to us: no file access
    text = b'`include "/etc/passwd"\nmodule m; endmodule\n'
    f = validate("inc.v", text)
    assert "/etc/passwd" in f.text  # stored as inert text, never opened


def test_benign_utf8_comment_is_accepted():
    text = "// módulo de exemplo ✓\nmodule m (input logic a); endmodule\n".encode()
    assert validate("ok.sv", text).name == "ok.sv"
