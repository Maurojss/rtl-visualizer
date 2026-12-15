"""Upload validation. Everything here assumes the file is hostile."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from ..core.config import ALLOWED_EXTENSIONS, settings


class UploadRejected(Exception):
    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class SourceFile:
    name: str      # display name, basename only
    text: str      # decoded, validated source


_PRINTABLE_CONTROLS = {"\n", "\r", "\t", "\f", "\v"}


def _basename(raw: str) -> str:
    """Strip any directory component from a client-supplied filename."""
    if "\x00" in raw:
        raise UploadRejected("UP1001", "filename contains a NUL byte")
    name = PureWindowsPath(PurePosixPath(raw).name).name
    if name in ("", ".", ".."):
        raise UploadRejected("UP1002", "invalid filename")
    if name != raw:
        raise UploadRejected(
            "UP1003", "path components are not allowed in filenames"
        )
    return name


_HEADER_SUFFIXES = frozenset({".vh", ".svh"})


def validate(raw_name: str, data: bytes) -> SourceFile:
    name = _basename(raw_name)

    suffix = PurePosixPath(name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise UploadRejected(
            "UP1004",
            f"'{name}': unsupported extension. Allowed: "
            f"{', '.join(sorted(ALLOWED_EXTENSIONS))}",
            415,
        )

    if len(data) == 0:
        raise UploadRejected("UP1005", f"'{name}': file is empty")

    if len(data) > settings.max_file_bytes:
        raise UploadRejected(
            "UP1006",
            f"'{name}': file exceeds {settings.max_file_bytes} bytes",
            413,
        )

    if b"\x00" in data:
        raise UploadRejected("UP1007", f"'{name}': binary content (NUL byte) rejected")

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise UploadRejected(
            "UP1008", f"'{name}': not valid UTF-8 text", 415
        ) from None

    if text.startswith("\ufeff"):
        text = text[1:]

    for ch in text:
        if ch in _PRINTABLE_CONTROLS:
            continue
        if unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs"):
            raise UploadRejected(
                "UP1009", f"'{name}': contains non-text control characters"
            )

    # Headers are include fragments: they legitimately carry only `define`,
    # `typedef` or declarations, with no module/package construct. The parser
    # still reports what it cannot interpret.
    if suffix not in _HEADER_SUFFIXES and not _looks_like_rtl(text):
        raise UploadRejected(
            "UP1010",
            f"'{name}': content does not look like Verilog/SystemVerilog "
            "(no module/package construct found)",
            422,
        )

    if len(text.splitlines()) > settings.max_source_lines:
        raise UploadRejected(
            "UP1011", f"'{name}': exceeds {settings.max_source_lines} lines", 413
        )

    return SourceFile(name=name, text=text)


_MODULE_RE = re.compile(r"(?m)^\s*(?:macro)?module\s+[A-Za-z_]")
_UNIT_RE = re.compile(r"(?m)^\s*(?:package|interface)\s+[A-Za-z_]")


def _looks_like_rtl(text: str) -> bool:
    """Cheap content gate - it never stands in for the parser."""
    return bool(_MODULE_RE.search(text) or _UNIT_RE.search(text))
