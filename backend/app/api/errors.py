"""Serializable error bodies for validation failures.

Pydantic's ``ValidationError.errors()`` puts the *original exception object* in each error's ``ctx``
when a validator raised one — e.g. ``ctx: {"error": ValueError("levels ['medium'] are not valid …")}``.
Handing that straight to ``HTTPException(detail=...)`` looks fine until FastAPI serializes the
response, at which point it dies with ``TypeError: Object of type ValueError is not JSON
serializable`` — and the caller receives a **500** instead of the 422 the code plainly intended.
The endpoint comment at the raise site said "bad input is a synchronous 422 rather than a
silently-failed job"; it was a 500.

One shared helper rather than the fix repeated at each raise site: there were two sites with the
identical bug, and a third would have reintroduced it.

``ctx`` is dropped rather than coerced. Everything a caller can act on is already in ``msg`` (which
carries the ValueError's own text), so stringifying the exception would only duplicate it — and any
other ``ctx`` value is constraint metadata already spelled out in ``msg`` too. The docs ``url`` goes
as noise. ``loc``, ``msg``, ``type`` and ``input`` stay: they are what identifies which field failed
and why, and all four are JSON by construction since the input came in as JSON.
"""

from __future__ import annotations

from fastapi import HTTPException
from pydantic import ValidationError


def validation_detail(exc: ValidationError) -> list[dict]:
    """A JSON-serializable ``detail`` for a 422 raised from a pydantic ValidationError."""
    return exc.errors(include_url=False, include_context=False)


class CodedError(HTTPException):
    """An HTTP error with a stable machine-readable ``error_code`` next to the human ``detail`` (2026-11-06). A client
    matches ``error_code``, never ``detail`` text (the same rule as NoPersonalLicenseError, which keeps its own
    handler); ``app.main`` registers one handler for this class."""

    def __init__(self, status_code: int, error_code: str, detail: str, headers: dict[str, str] | None = None,
                 extra: dict | None = None):
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.error_code = error_code
        self.extra = extra or {}  # 7c: a few plain fields the screen shows (for example the titles a condition uses)
