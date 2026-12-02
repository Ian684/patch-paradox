"""Scenario parsing, validation, and shared resource bounds."""

from __future__ import annotations

import copy
import json
import os
import re
import stat
from typing import Any

MAX_INPUT_BYTES = 256 * 1024
MAX_DOCUMENT_BYTES = 256 * 1024
MAX_REPORT_BYTES = 4 * 1024 * 1024
MAX_NODES = 10_000
MAX_DEPTH = 32
MAX_OPERATIONS = 1_000_000
MAX_SEQUENCES = 14_000
MAX_INTEGER = 9_007_199_254_740_991
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}\Z", re.ASCII)


class ScenarioError(ValueError):
    """Invalid input scenario or input file."""


class ResourceLimitError(ScenarioError):
    """A documented workload or output bound was exceeded."""


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ScenarioError(f"duplicate object key: {key!r}")
        result[key] = value
    return result


def _reject_float(value: str) -> Any:
    raise ScenarioError(f"floating-point number is not supported: {value}")


def _reject_constant(value: str) -> Any:
    raise ScenarioError(f"non-finite number is not supported: {value}")


def _check_json_value(value: Any, *, depth: int = 0, count: list[int] | None = None) -> None:
    if count is None:
        count = [0]
    count[0] += 1
    if count[0] > MAX_NODES:
        raise ResourceLimitError("scenario exceeds the JSON node limit")
    if depth > MAX_DEPTH:
        raise ResourceLimitError("scenario exceeds the JSON depth limit")
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, int):
        if not -MAX_INTEGER <= value <= MAX_INTEGER:
            raise ScenarioError("integer is outside the supported exact range")
        return
    if isinstance(value, float):
        raise ScenarioError("floating-point values are not supported")
    if isinstance(value, str):
        _check_string(value)
        return
    if isinstance(value, list):
        for item in value:
            _check_json_value(item, depth=depth + 1, count=count)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ScenarioError("JSON object keys must be strings")
            _check_string(key)
            _check_json_value(item, depth=depth + 1, count=count)
        return
    raise ScenarioError(f"unsupported JSON value: {type(value).__name__}")


def _check_string(value: str) -> None:
    if len(value) > 4096:
        raise ResourceLimitError("string exceeds 4096 Unicode code points")
    try:
        value.encode("utf-8", "strict")
    except UnicodeEncodeError as exc:
        raise ScenarioError("unpaired surrogate is not supported") from exc


def _exact_keys(value: Any, required: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != required:
        raise ScenarioError(f"{label} must contain exactly: {', '.join(sorted(required))}")
    return value


def _identifier(value: Any, label: str) -> str:
    if not isinstance(value, str) or IDENTIFIER.fullmatch(value) is None:
        raise ScenarioError(f"{label} must be an ASCII identifier")
    return value


def _integer(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ScenarioError(f"{label} must be an integer")
    if not -MAX_INTEGER <= value <= MAX_INTEGER:
        raise ScenarioError(f"{label} is outside the supported exact range")
    return value


def validate_scenario(value: Any) -> dict[str, Any]:
    """Validate a scenario and return a fully defensive, JSON-only copy."""
    _check_json_value(value)
    try:
        compact_size = len(
            json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        )
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise ScenarioError(f"scenario is not supported JSON: {exc}") from exc
    if compact_size > MAX_INPUT_BYTES:
        raise ResourceLimitError("scenario exceeds the 256 KiB input limit")
    scenario = _exact_keys(
        value,
        {"schema_version", "id", "document", "patches", "dependencies", "invariants"},
        "scenario",
    )
    if _integer(scenario["schema_version"], "schema_version") != 1:
        raise ScenarioError("schema_version must be 1")
    _identifier(scenario["id"], "scenario id")

    patches = scenario["patches"]
    if not isinstance(patches, list) or not 1 <= len(patches) <= 7:
        raise ScenarioError("patches must contain between 1 and 7 entries")
    patch_ids: set[str] = set()
    for patch_index, patch in enumerate(patches):
        _exact_keys(patch, {"id", "ops"}, f"patch {patch_index}")
        patch_id = _identifier(patch["id"], f"patch {patch_index} id")
        if patch_id in patch_ids:
            raise ScenarioError(f"duplicate patch id: {patch_id}")
        patch_ids.add(patch_id)
        ops = patch["ops"]
        if not isinstance(ops, list) or not 1 <= len(ops) <= 10:
            raise ScenarioError(f"patch {patch_id} must have between 1 and 10 operations")
        for op_index, operation in enumerate(ops):
            if not isinstance(operation, dict):
                raise ScenarioError(f"operation {patch_id}[{op_index}] must be an object")
            op_name = operation.get("op")
            if not isinstance(op_name, str):
                raise ScenarioError(f"unknown operation in {patch_id}[{op_index}]")
            fields = {
                "add": {"op", "path", "value"},
                "replace": {"op", "path", "value"},
                "test": {"op", "path", "value"},
                "remove": {"op", "path"},
                "copy": {"op", "path", "from"},
                "move": {"op", "path", "from"},
            }.get(op_name)
            if fields is None:
                raise ScenarioError(f"unknown operation in {patch_id}[{op_index}]")
            _exact_keys(operation, fields, f"operation {patch_id}[{op_index}]")
            from .pointer import parse_pointer

            path = operation["path"]
            if not isinstance(path, str):
                raise ScenarioError("operation path must be a string")
            path_tokens = parse_pointer(path)
            from_tokens = None
            if "from" in operation:
                if not isinstance(operation["from"], str):
                    raise ScenarioError("operation from must be a string")
                from_tokens = parse_pointer(operation["from"])
            if op_name == "remove" and not path_tokens:
                raise ScenarioError("removing the document root is unsupported")
            if op_name == "move" and from_tokens == () and path_tokens:
                raise ScenarioError("moving the root to a nonroot path is unsupported")

    dependencies = scenario["dependencies"]
    if not isinstance(dependencies, list) or len(dependencies) > 21:
        raise ScenarioError("dependencies must contain at most 21 pairs")
    edges: set[tuple[str, str]] = set()
    for edge in dependencies:
        if not isinstance(edge, list) or len(edge) != 2:
            raise ScenarioError("each dependency must be a two-item array")
        before, after = edge
        if (
            not isinstance(before, str)
            or not isinstance(after, str)
            or before not in patch_ids
            or after not in patch_ids
        ):
            raise ScenarioError("dependency references an unknown patch")
        if before == after or (before, after) in edges:
            raise ScenarioError("dependency self-edges and duplicates are not allowed")
        edges.add((before, after))
    closure = set(edges)
    while True:
        expanded = closure | {
            (left, right)
            for left, middle in closure
            for middle2, right in closure
            if middle == middle2
        }
        if expanded == closure:
            break
        closure = expanded
    if any(left == right for left, right in closure):
        raise ScenarioError("dependency graph must be acyclic")

    invariants = scenario["invariants"]
    if not isinstance(invariants, list) or len(invariants) > 16:
        raise ScenarioError("invariants must contain at most 16 entries")
    invariant_ids: set[str] = set()
    for index, invariant in enumerate(invariants):
        if not isinstance(invariant, dict):
            raise ScenarioError(f"invariant {index} must be an object")
        kind = invariant.get("kind")
        if not isinstance(kind, str):
            raise ScenarioError(f"unknown invariant kind at index {index}")
        fields = {
            "exists": {"id", "path", "kind"},
            "equals": {"id", "path", "kind", "value"},
            "int_range": {"id", "path", "kind", "min", "max"},
            "type": {"id", "path", "kind", "value"},
        }.get(kind)
        if fields is None:
            raise ScenarioError(f"unknown invariant kind at index {index}")
        _exact_keys(invariant, fields, f"invariant {index}")
        invariant_id = _identifier(invariant["id"], f"invariant {index} id")
        if invariant_id in invariant_ids:
            raise ScenarioError(f"duplicate invariant id: {invariant_id}")
        invariant_ids.add(invariant_id)
        if not isinstance(invariant["path"], str):
            raise ScenarioError("invariant path must be a string")
        parse_pointer(invariant["path"])
        if kind == "int_range":
            minimum = _integer(invariant["min"], "invariant min")
            maximum = _integer(invariant["max"], "invariant max")
            if minimum > maximum:
                raise ScenarioError("invariant range min must not exceed max")
        if kind == "type" and (
            not isinstance(invariant["value"], str)
            or invariant["value"] not in {
            "null", "boolean", "integer", "string", "array", "object"
            }
        ):
            raise ScenarioError("invariant type value is unsupported")

    return copy.deepcopy({key: value for key, value in scenario.items()})


def load_scenario(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load one bounded regular UTF-8 JSON scenario, accepting an optional BOM."""
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            raise ScenarioError("scenario path must be a regular file")
        with open(path, "rb") as stream:
            data = stream.read(MAX_INPUT_BYTES + 1)
    except ScenarioError:
        raise
    except OSError as exc:
        raise ScenarioError(f"cannot read scenario: {exc.strerror or 'I/O error'}") from exc
    if len(data) > MAX_INPUT_BYTES:
        raise ResourceLimitError("scenario exceeds the 256 KiB input limit")
    try:
        text = data.decode("utf-8-sig", "strict")
        parsed = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
            parse_int=int,
        )
    except ScenarioError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise ScenarioError(f"invalid UTF-8 JSON: {exc}") from exc
    return validate_scenario(parsed)
