"""Final-document invariant evaluation."""

from __future__ import annotations

from typing import Any

from .pointer import SemanticPatchError, parse_pointer, read_tokens


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "unsupported"


def violations(document: Any, invariants: list[dict[str, Any]]) -> list[str]:
    """Return sorted IDs of rules not satisfied by this final document."""
    failed: list[str] = []
    for invariant in invariants:
        try:
            value = read_tokens(document, parse_pointer(invariant["path"]))
            exists = True
        except SemanticPatchError:
            value = None
            exists = False

        kind = invariant["kind"]
        if kind == "exists":
            valid = exists
        elif kind == "equals":
            from .patch import json_equal

            valid = exists and json_equal(value, invariant["value"])
        elif kind == "int_range":
            valid = (
                exists
                and isinstance(value, int)
                and not isinstance(value, bool)
                and invariant["min"] <= value <= invariant["max"]
            )
        else:
            valid = exists and _type_name(value) == invariant["value"]
        if not valid:
            failed.append(invariant["id"])
    return sorted(failed)
