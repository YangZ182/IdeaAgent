"""Small contracts shared by the research pipeline and its orchestrators."""

from __future__ import annotations

from collections.abc import Callable


ProgressCallback = Callable[[str, str], None]


def emit_progress(callback: ProgressCallback | None, phase: str, message: str) -> None:
    """Report progress when an orchestrator supplied a meeting-scoped sink."""
    if callback is not None:
        callback(phase, message)

