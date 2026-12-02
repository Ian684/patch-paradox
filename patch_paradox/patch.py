"""Transactional execution of the supported JSON Patch operation subset."""

from __future__ import annotations

import copy
import json
from typing import Any, Callable

from .config import (
    MAX_DEPTH,
    MAX_DOCUMENT_BYTES,
    MAX_NODES,
    ResourceLimitError,
    ScenarioError,
    validate_scenario,
)
from .pointer import (
    SemanticPatchError,
    add_tokens,
    parse_pointer,
    read_tokens,
    remove_tokens,
    replace_tokens,
)


class PatchFailure(SemanticPatchError):
    """Semantic failure with its stable patch and operation coordinates."""

    def __init__(self, patch: str, operation: int, code: str) -> None:
        self.patch = patch
        self.operation = operation
        super().__init__(code)


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _measure(value: Any, depth: int = 0) -> tuple[int, int]:
    if depth > MAX_DEPTH:
        raise ResourceLimitError("document exceeds the depth limit")
    count = 1
    if isinstance(value, dict):
        for item in value.values():
            item_count, _ = _measure(item, depth + 1)
            count += item_count
    elif isinstance(value, list):
        for item in value:
            item_count, _ = _measure(item, depth + 1)
            count += item_count
    if count > MAX_NODES:
        raise ResourceLimitError("document exceeds the node limit")
    try:
        size = len(canonical_json(value).encode("ascii"))
    except (TypeError, ValueError, RecursionError, UnicodeEncodeError) as exc:
        raise ResourceLimitError("document cannot be represented within resource limits") from exc
    if size > MAX_DOCUMENT_BYTES:
        raise ResourceLimitError("document exceeds the 256 KiB output limit")
    return count, size


def json_equal(left: Any, right: Any) -> bool:
    """JSON equality that never conflates booleans and integers."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(json_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(json_equal(a, b) for a, b in zip(left, right))
    return left == right


def _checked_patch(patch: Any, document: Any) -> tuple[Any, dict[str, Any]]:
    if not isinstance(patch, dict) or set(patch) != {"id", "ops"}:
        raise ScenarioError("patch must contain exactly id and ops")
    candidate = {
        "schema_version": 1,
        "id": "single",
        "document": document,
        "patches": [patch],
        "dependencies": [],
        "invariants": [],
    }
    validated = validate_scenario(candidate)
    return validated["document"], validated["patches"][0]


def _execute_patch(
    document: Any,
    patch: dict[str, Any],
    on_attempt: Callable[[], None] | None = None,
) -> Any:
    """Internal execution hook used by bounded exhaustive search."""
    working = copy.deepcopy(document)
    _measure(working)
    patch_id = patch["id"]
    for operation_index, operation in enumerate(patch["ops"]):
        if on_attempt is not None:
            on_attempt()
        try:
            op_name = operation["op"]
            path = parse_pointer(operation["path"])
            if op_name in {"add", "replace"}:
                new_value = copy.deepcopy(operation["value"])
                if op_name == "add":
                    working = add_tokens(working, path, new_value)
                else:
                    working = replace_tokens(working, path, new_value)
            elif op_name == "remove":
                working, _ = remove_tokens(working, path)
            elif op_name == "test":
                actual = read_tokens(working, path)
                if not json_equal(actual, operation["value"]):
                    raise SemanticPatchError("TEST_FAILED")
            elif op_name == "copy":
                source = read_tokens(working, parse_pointer(operation["from"]))
                working = add_tokens(working, path, copy.deepcopy(source))
            elif op_name == "move":
                source_path = parse_pointer(operation["from"])
                source = read_tokens(working, source_path)
                if len(path) > len(source_path) and path[: len(source_path)] == source_path:
                    raise SemanticPatchError("MOVE_DESCENDANT")
                if path == source_path:
                    _measure(working)
                    continue
                working, moved = remove_tokens(working, source_path)
                working = add_tokens(working, path, moved)
            else:  # Validation normally makes this unreachable.
                raise ScenarioError(f"unsupported operation: {op_name}")
            _measure(working)
        except SemanticPatchError as exc:
            raise PatchFailure(patch_id, operation_index, exc.code) from None
    return working


def apply_patch(document: Any, patch: Any) -> Any:
    """Apply one validated patch transactionally and return a defensive result."""
    checked_document, validated = _checked_patch(patch, document)
    return _execute_patch(checked_document, validated)
