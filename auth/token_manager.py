"""Ephemeral in-memory token wrapper. Tokens are never persisted, logged or
placed in Streamlit session state."""
from __future__ import annotations


class EphemeralToken:
    """Holds an access token only for the duration of one request sequence."""

    __slots__ = ("_value",)

    def __init__(self, value: str):
        self._value = value

    def __repr__(self) -> str:  # never leak via logs / tracebacks
        return "<EphemeralToken redacted>"

    __str__ = __repr__

    def header(self) -> dict[str, str]:
        if not self._value:
            raise RuntimeError("Token already cleared.")
        return {"Authorization": f"Bearer {self._value}"}

    def clear(self) -> None:
        self._value = ""

    def __enter__(self) -> "EphemeralToken":
        return self

    def __exit__(self, *exc) -> None:
        self.clear()
