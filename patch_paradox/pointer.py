"""Strict JSON Pointer parsing and read traversal."""

from __future__ import annotations

from typing import Any

from .config import ScenarioError


class SemanticPatchError(Exception):
    """A replay failure identified by its stable semantic error category."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def parse_pointer(pointer: str) -> tuple[str, ...]:
    """Parse a pointer without URI decoding or Unicode normalization."""
    if not isinstance(pointer, str):
        raise ScenarioError("JSON Pointer must be a string")
    if len(pointer) > 1024:
        raise ScenarioError("JSON Pointer exceeds 1024 characters")
    if pointer == "":
        return ()
    if not pointer.startswith("/"):
        raise ScenarioError("nonempty JSON Pointer must start with '/'")
    raw_tokens = pointer[1:].split("/")
    if len(raw_tokens) > 32:
        raise ScenarioError("JSON Pointer exceeds 32 tokens")
    decoded: list[str] = []
    for token in raw_tokens:
        output: list[str] = []
        index = 0
        while index < len(token):
            char = token[index]
            if char != "~":
                output.append(char)
                index += 1
                continue
            if index + 1 >= len(token) or token[index + 1] not in "01":
                raise ScenarioError("invalid JSON Pointer tilde escape")
            output.append("~" if token[index + 1] == "0" else "/")
            index += 2
        decoded.append("".join(output))
    return tuple(decoded)


def _array_index(token: str, length: int, *, allow_end: bool = False, allow_dash: bool = False) -> int:
    if allow_dash and token == "-":
        return length
    if token == "0":
        index = 0
    elif not token or token[0] == "0" or any(char < "0" or char > "9" for char in token):
        raise SemanticPatchError("INDEX")
    else:
        # Array lengths are bounded; longer canonical decimal strings cannot fit.
        if len(token) > len(str(length)):
            raise SemanticPatchError("INDEX")
        index = int(token)
    if index > length or (index == length and not allow_end):
        raise SemanticPatchError("INDEX")
    return index


def read_tokens(document: Any, tokens: tuple[str, ...]) -> Any:
    """Read an existing location, raising the specified replay failure category."""
    value = document
    for token in tokens:
        if isinstance(value, dict):
            if token not in value:
                raise SemanticPatchError("MISSING")
            value = value[token]
        elif isinstance(value, list):
            value = value[_array_index(token, len(value))]
        else:
            raise SemanticPatchError("TYPE")
    return value


def parent_and_token(document: Any, tokens: tuple[str, ...]) -> tuple[Any, str]:
    if not tokens:
        raise ValueError("the root has no parent")
    parent = read_tokens(document, tokens[:-1])
    if not isinstance(parent, (dict, list)):
        raise SemanticPatchError("TYPE")
    return parent, tokens[-1]


def add_tokens(document: Any, tokens: tuple[str, ...], value: Any) -> Any:
    if not tokens:
        return value
    parent, token = parent_and_token(document, tokens)
    if isinstance(parent, dict):
        parent[token] = value
    else:
        index = _array_index(token, len(parent), allow_end=True, allow_dash=True)
        parent.insert(index, value)
    return document


def remove_tokens(document: Any, tokens: tuple[str, ...]) -> tuple[Any, Any]:
    if not tokens:
        raise ValueError("root removal is unsupported")
    parent, token = parent_and_token(document, tokens)
    if isinstance(parent, dict):
        if token not in parent:
            raise SemanticPatchError("MISSING")
        return document, parent.pop(token)
    index = _array_index(token, len(parent))
    return document, parent.pop(index)


def replace_tokens(document: Any, tokens: tuple[str, ...], value: Any) -> Any:
    if not tokens:
        return value
    parent, token = parent_and_token(document, tokens)
    if isinstance(parent, dict):
        if token not in parent:
            raise SemanticPatchError("MISSING")
        parent[token] = value
    else:
        index = _array_index(token, len(parent))
        parent[index] = value
    return document
