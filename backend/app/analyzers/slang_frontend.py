"""Optional independent SystemVerilog frontend (slang, via ``pyslang``).

The built-in elaborator is the source of the IR. This module adds a *second
opinion*: slang parses the same files and reports the diagnostics it finds. It
never feeds the IR and never invents structure -- it only says whether an
independent, widely used frontend accepts the source, and where it complains.

That is useful in both directions:

- if slang rejects what we accepted, we have a false negative worth fixing;
- if slang accepts and we reject, the construct is legal SystemVerilog that our
  subset does not cover yet, and the message should say so.
"""

from __future__ import annotations

from types import SimpleNamespace

from ..models.ir import Diagnostic, IndependentCheck, Severity

TOOL = "slang"
MAX_DIAGNOSTICS = 40

_API: SimpleNamespace | None | bool = None  # False = tried and failed


def _api() -> SimpleNamespace | None:
    """Import pyslang lazily and cache the result."""
    global _API
    if _API is False:
        return None
    if _API is None:
        try:
            import pyslang
            from pyslang.ast import Compilation
            from pyslang.syntax import SyntaxTree
        except Exception:  # ImportError or a broken native extension
            _API = False
            return None
        version = getattr(pyslang, "__version__", None)
        _API = SimpleNamespace(
            pyslang=pyslang, Compilation=Compilation, SyntaxTree=SyntaxTree,
            version=version,
        )
    return _API


def probe() -> dict:
    api = _api()
    return {
        "tool": TOOL,
        "available": api is not None,
        "version": api.version if api else None,
    }


def _compile(files: list[tuple[str, str]]):
    """Compile every file into one Compilation sharing a SourceManager."""
    api = _api()
    if api is None:
        return None, None, None
    source_manager = api.pyslang.SourceManager()
    compilation = api.Compilation()
    for name, text in files:
        tree = api.SyntaxTree.fromText(text, source_manager, name)
        compilation.addSyntaxTree(tree)
    return api, source_manager, compilation


def _location(diag, source_manager) -> tuple[str | None, int | None, int | None]:
    """File/line/column for a diagnostic, or all ``None`` when unavailable.

    A diagnostic without location is normal (some slang errors are global) and
    must not abort the whole check, so the failure is folded into the return
    value instead of being swallowed at the call site.
    """
    try:
        location = diag.location
        return (
            source_manager.getFileName(location) or None,
            int(source_manager.getLineNumber(location)) or None,
            int(source_manager.getColumnNumber(location)) or None,
        )
    except Exception:
        return None, None, None


def check_sources(files: list[tuple[str, str]]) -> IndependentCheck:
    """Parse the sources with slang and report its diagnostics."""
    api = _api()
    if api is None:
        return IndependentCheck(
            tool=TOOL,
            available=False,
            status="unavailable",
            message=(
                "pyslang is not installed, so no independent frontend check was "
                "performed. Install it with: pip install pyslang"
            ),
        )

    try:
        api, source_manager, compilation = _compile(files)
        diagnostics = compilation.getAllDiagnostics()
        engine = api.pyslang.DiagnosticEngine(source_manager)
    except Exception as exc:  # a native crash must not take the request down
        return IndependentCheck(
            tool=TOOL,
            version=api.version,
            available=True,
            status="error",
            message=f"slang could not process the sources: {exc}",
        )

    found: list[Diagnostic] = []
    errors = warnings = 0
    for index in range(len(diagnostics)):
        if len(found) >= MAX_DIAGNOSTICS:
            break
        diag = diagnostics[index]
        is_error = bool(diag.isError())
        if is_error:
            errors += 1
        else:
            warnings += 1

        file_name, line, column = _location(diag, source_manager)

        try:
            message = engine.formatMessage(diag)
        except Exception:
            message = str(diag.code)

        found.append(
            Diagnostic(
                severity=Severity.ERROR if is_error else Severity.WARNING,
                code="SV1100" if is_error else "SV1101",
                message=f"slang: {message}",
                file=file_name,
                line=line,
                column=column,
            )
        )

    status = "error" if errors else "ok"
    summary = f"slang {api.version or ''}".strip()
    summary += f": {errors} error(s), {warnings} warning(s)"
    return IndependentCheck(
        tool=TOOL,
        version=api.version,
        available=True,
        status=status,
        message=summary,
        diagnostics=found,
    )


def module_summary(files: list[tuple[str, str]]) -> dict | None:
    """Module names and top-level port widths as slang sees them.

    Used by the cross-check tests; returns ``None`` when pyslang is absent.
    """
    api = _api()
    if api is None:
        return None
    try:
        _, _, compilation = _compile(files)
        names = sorted(definition.name for definition in compilation.getDefinitions())
        tops = list(compilation.getRoot().topInstances)
        top_name = tops[0].name if tops else None
        ports: dict[str, int] = {}
        if tops:
            for port in tops[0].body.portList:
                ports[port.name] = int(port.type.bitWidth)
        return {"modules": names, "top": top_name, "ports": ports}
    except Exception:
        return None
