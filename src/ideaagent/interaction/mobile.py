"""Pure helpers for the mobile IMU session protocol."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import uuid4


def session_view(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": session["id"],
        "result": session["result"],
        "clarification_batch_id": session.get("clarification_batch_id"),
        "active": session["active"],
        "prompt_ready": session["prompt_ready"],
        "prompt_opened": session["prompt_opened"],
        "last_seq": session["last_seq"],
        "inference": session["detector"].last_result,
        "expires_at": None,
    }


def new_session(
    result_id: str,
    clarification_batch_id: str | None,
    now: float,
    detector_factory: Callable[[], Any],
) -> dict[str, Any]:
    """Create a session bound to one meeting result and clarification batch."""
    return {
        "id": str(uuid4()),
        "result": result_id,
        "clarification_batch_id": clarification_batch_id,
        "started_at": now,
        "last_received_at": 0.0,
        "last_seq": -1,
        "active": True,
        "prompt_ready": False,
        "prompt_opened": False,
        "detector": detector_factory(),
    }


def should_replace_session(session: dict[str, Any] | None, result_id: str) -> bool:
    if session is None:
        return True
    return session["result"] != result_id or not (session["active"] or session["prompt_ready"])

