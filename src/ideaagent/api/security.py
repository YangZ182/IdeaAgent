"""Framework-neutral API validation helpers."""

from __future__ import annotations

import secrets


class MissingSharedToken(RuntimeError):
    """Raised when a protected device API has no configured server token."""


class InvalidSharedToken(PermissionError):
    """Raised when a device supplies the wrong shared token."""


def validate_shared_token(expected: str | None, supplied: str) -> None:
    """Require a configured token and compare it without timing leakage."""
    if not expected:
        raise MissingSharedToken
    if not secrets.compare_digest(supplied, expected):
        raise InvalidSharedToken

