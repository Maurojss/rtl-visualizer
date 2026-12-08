"""Behavioural simulation with automatic stimulus (Phase A).

The desk distinguishes three independent sources of truth:

* structure from our elaborator   -> ``app.analyzers``
* structure from Yosys            -> ``app.synthesis``
* behaviour from Icarus Verilog   -> this package

None of them feeds the others; each reports its own status and its own
diagnostics.
"""

from .engine import simulate
from . import runner

__all__ = ["simulate", "runner"]
