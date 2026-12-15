"""API contract tests (FastAPI TestClient)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.ir import IR_VERSION

client = TestClient(app)
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def counter_bytes() -> bytes:
    return (EXAMPLES / "counter" / "counter.sv").read_bytes()


def test_built_frontend_is_served_from_root_when_present():
    from app.core.paths import frontend_dist

    if frontend_dist() is None:
        pytest.skip("frontend/dist not built")
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert '<div id="root">' in r.text
    assert client.get("/api/health").json()["status"] == "ok"


def test_health_reports_limits_and_tool_availability():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["limits"]["max_files"] >= 1
    assert "yosys" in body["tools"]
    assert isinstance(body["tools"]["yosys"]["available"], bool)
    assert "simulation" in body["tools"]
    assert isinstance(body["tools"]["simulation"]["available"], bool)
    assert "slang" in body["tools"]
    assert isinstance(body["tools"]["slang"]["available"], bool)
    assert "sandbox" in body["tools"]["yosys"]


def test_examples_are_listed_and_served():
    listing = client.get("/api/examples").json()["examples"]
    names = {e["name"] for e in listing}
    assert {"counter", "fsm", "register_8bit"} <= names

    r = client.get("/api/examples/counter")
    assert r.status_code == 200
    assert "counter.sv" in r.json()["files"]


def test_example_lookup_rejects_bad_names():
    assert client.get("/api/examples/..%2F..%2Fetc").status_code in (400, 404)


def test_analyze_counter_end_to_end():
    r = client.post(
        "/api/analyze",
        files={"files": ("counter.sv", counter_bytes(), "text/plain")},
        data={"project_name": "counter-demo", "top_module": "counter"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["project"]["top_module"] == "counter"
    assert body["project"]["name"] == "counter-demo"
    assert body["ir_version"] == IR_VERSION

    (module,) = body["modules"]
    (reg,) = module["registers"]
    assert reg["name"] == "count"
    assert reg["width"] == 4
    assert reg["ff_type"] == "DFFR"
    assert reg["reset"]["type"] == "asynchronous"
    assert body["rtl_stats"]["flip_flops"] == 4
    assert body["synthesis"]["status"] in ("unavailable", "ok")


def test_analyze_rejects_wrong_extension():
    r = client.post(
        "/api/analyze", files={"files": ("payload.py", b"print(1)", "text/x-python")}
    )
    assert r.status_code == 415
    assert r.json()["detail"]["code"] == "UP1004"


def test_analyze_rejects_empty_upload():
    r = client.post("/api/analyze", files={"files": ("empty.sv", b"", "text/plain")})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "UP1005"


def test_analyze_rejects_unknown_top_module_with_diagnostic():
    r = client.post(
        "/api/analyze",
        files={"files": ("counter.sv", counter_bytes(), "text/plain")},
        data={"top_module": "not_here"},
    )
    assert r.status_code == 200
    codes = {d["code"] for d in r.json()["diagnostics"]}
    assert "SV2102" in codes


def test_analyze_reports_syntax_errors_without_500():
    broken = b"module x (input logic a); assign a = ; endmodule\n"
    r = client.post(
        "/api/analyze", files={"files": ("broken.sv", broken, "text/plain")}
    )
    assert r.status_code == 200
    assert any(d["code"] == "SV1002" for d in r.json()["diagnostics"])


def test_two_file_hierarchy_over_http():
    root = EXAMPLES / "hierarchical"
    files = [
        ("files", (p.name, p.read_bytes(), "text/plain"))
        for p in sorted(root.glob("*.sv"))
    ]
    r = client.post("/api/analyze", files=files, data={"top_module": "top"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert {m["name"] for m in body["modules"]} == {"alu", "top"}
    assert not [d for d in body["diagnostics"] if d["severity"] == "error"]


def test_security_headers_present():
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_request_over_content_length_limit_is_rejected_early():
    r = client.post(
        "/api/analyze",
        content=b"x",
        headers={
            "content-type": "multipart/form-data; boundary=x",
            "content-length": str(10 * 1024 * 1024),
        },
    )
    assert r.status_code == 413


@pytest.mark.parametrize(
    "name",
    ["a.sv", "b.v", "c.vh", "d.svh"],
)
def test_allowed_extensions_are_accepted(name: str):
    body = b"module m (input logic a, output logic y); assign y = a; endmodule\n"
    r = client.post("/api/analyze", files={"files": (name, body, "text/plain")})
    assert r.status_code == 200


def test_simulate_rejects_out_of_range_cycles():
    r = client.post(
        "/api/simulate",
        files={"files": ("counter.sv", counter_bytes(), "text/plain")},
        data={"cycles": "100000"},
    )
    assert r.status_code == 422


def test_simulate_returns_a_trace_or_an_honest_unavailable():
    r = client.post(
        "/api/simulate",
        files={"files": ("mux.sv", (EXAMPLES / "mux" / "mux.sv").read_bytes(), "text/plain")},
        data={"cycles": "8", "seed": "3", "project_name": "mux-sim"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] in {"ok", "unavailable"}
    assert body["tool"] == "iverilog"
    if body["status"] == "ok":
        assert body["stimulus"] == "auto"
        assert body["seed"] == 3
        assert len(body["sample_times_ns"]) >= 8
        names = {s["name"] for s in body["signals"]}
        assert {"a", "b", "sel", "y"} <= names
        assert body["testbench"].startswith("`timescale")
    else:
        assert body["message"]
