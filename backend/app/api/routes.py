"""HTTP API. Thin layer: validation, limits, orchestration, error mapping."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from ..analyzers import slang_frontend
from ..analyzers.engine import AnalysisLimitError, analyze_sources
from ..core.config import settings
from ..security.ratelimit import limiter
from ..security.uploads import UploadRejected, validate
from ..simulation import engine as simulation_engine
from ..simulation import runner as simulation_runner
from ..synthesis import yosys

router = APIRouter(prefix="/api", tags=["rtl"])

REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLES_DIR = REPO_ROOT / "examples"
API_VERSION = "0.1.0"


def _examples() -> list[dict]:
    items: list[dict] = []
    if not EXAMPLES_DIR.is_dir():
        return items
    for entry in sorted(EXAMPLES_DIR.iterdir()):
        if not entry.is_dir():
            continue
        manifest = entry / "example.json"
        files = sorted(p.name for p in entry.iterdir() if p.suffix in (".v", ".sv"))
        if not files:
            continue
        meta = {"name": entry.name, "top_module": None, "files": files,
                "description": ""}
        if manifest.exists():
            try:
                meta.update(json.loads(manifest.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                pass
        meta["files"] = files
        items.append(meta)
    return items


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "rtl-visualizer",
        "version": API_VERSION,
        "limits": {
            "max_file_bytes": settings.max_file_bytes,
            "max_request_bytes": settings.max_request_bytes,
            "max_files": settings.max_files,
            "max_modules": settings.max_modules,
            "max_source_lines": settings.max_source_lines,
        },
        "tools": {
            "yosys": yosys.probe(),
            "slang": slang_frontend.probe(),
            "simulation": simulation_runner.probe(),
        },
    }


@router.get("/examples")
async def list_examples() -> dict:
    return {"examples": _examples()}


@router.get("/examples/{name}")
async def get_example(name: str) -> dict:
    if not name.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="invalid example name")
    folder = EXAMPLES_DIR / name
    if not folder.is_dir():
        raise HTTPException(status_code=404, detail="example not found")
    files = {}
    for path in sorted(folder.iterdir()):
        if path.suffix in (".v", ".sv"):
            files[path.name] = path.read_text(encoding="utf-8")
    if not files:
        raise HTTPException(status_code=404, detail="example has no sources")
    return {"name": name, "files": files}


@router.post("/analyze")
async def analyze(
    request: Request,
    files: list[UploadFile] = File(...),
    top_module: str | None = Form(default=None),
    run_synthesis: bool = Form(default=True),
    project_name: str = Form(default="untitled"),
) -> dict:
    limiter.check(_client_key(request))

    if not files:
        raise HTTPException(status_code=400, detail="no files uploaded")
    if len(files) > settings.max_files:
        raise HTTPException(
            status_code=413,
            detail=f"too many files ({len(files)} > {settings.max_files})",
        )

    accepted = []
    total = 0
    for upload in files:
        try:
            data = await upload.read(settings.max_file_bytes + 1)
        except Exception:
            raise HTTPException(status_code=400, detail="could not read upload")
        total += len(data)
        if total > settings.max_request_bytes:
            raise HTTPException(status_code=413, detail="request body too large")
        try:
            accepted.append(validate(upload.filename or "", data))
        except UploadRejected as exc:
            raise HTTPException(
                status_code=exc.status,
                detail={"code": exc.code, "message": exc.message},
            ) from None
        finally:
            await upload.close()

    safe_name = "".join(c for c in project_name[:64] if c.isprintable()) or "untitled"

    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(
                analyze_sources,
                [(f.name, f.text) for f in accepted],
                safe_name,
                top_module,
                run_synthesis,
            ),
            timeout=settings.analysis_timeout_seconds,
        )
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="analysis timed out") from None
    except AnalysisLimitError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from None

    return json.loads(result.model_dump_json())


@router.post("/simulate")
async def simulate(
    request: Request,
    files: list[UploadFile] = File(...),
    top_module: str | None = Form(default=None),
    cycles: int = Form(default=24),
    seed: int = Form(default=1),
    project_name: str = Form(default="untitled"),
) -> dict:
    """Simulate the sources with automatic stimulus and return a VCD trace."""
    limiter.check(_client_key(request))

    if not files:
        raise HTTPException(status_code=400, detail="no files uploaded")
    if len(files) > settings.max_files:
        raise HTTPException(
            status_code=413,
            detail=f"too many files ({len(files)} > {settings.max_files})",
        )
    if not 2 <= cycles <= 128:
        raise HTTPException(
            status_code=422, detail="cycles must be between 2 and 128"
        )
    if not 0 <= seed <= 2**31 - 1:
        raise HTTPException(status_code=422, detail="seed is out of range")

    accepted = []
    total = 0
    for upload in files:
        try:
            data = await upload.read(settings.max_file_bytes + 1)
        except Exception:
            raise HTTPException(status_code=400, detail="could not read upload")
        total += len(data)
        if total > settings.max_request_bytes:
            raise HTTPException(status_code=413, detail="request body too large")
        try:
            accepted.append(validate(upload.filename or "", data))
        except UploadRejected as exc:
            raise HTTPException(
                status_code=exc.status,
                detail={"code": exc.code, "message": exc.message},
            ) from None
        finally:
            await upload.close()

    safe_name = "".join(
        c for c in project_name[:64] if c.isprintable()
    ) or "untitled"

    try:
        report = await asyncio.wait_for(
            asyncio.to_thread(
                simulation_engine.simulate,
                [(f.name, f.text) for f in accepted],
                safe_name,
                top_module,
                cycles,
                seed,
            ),
            timeout=settings.simulation_timeout_seconds + 10,
        )
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="simulation timed out") from None

    return json.loads(report.model_dump_json())


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]
