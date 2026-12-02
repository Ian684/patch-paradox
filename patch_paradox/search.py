"""Exhaustive dependency-aware order analysis."""

from __future__ import annotations

import itertools
import json
from collections import defaultdict
from typing import Any, Iterator

from .config import (
    MAX_OPERATIONS,
    MAX_REPORT_BYTES,
    MAX_SEQUENCES,
    ResourceLimitError,
    ScenarioError,
    validate_scenario,
)
from .invariants import violations
from .patch import PatchFailure, _execute_patch, canonical_json


class _Budget:
    def __init__(self) -> None:
        self.sequences = 0
        self.operations = 0

    def sequence(self) -> None:
        self.sequences += 1
        if self.sequences > MAX_SEQUENCES:
            raise ResourceLimitError("order search exceeds the sequence evaluation limit")

    def operation(self) -> None:
        self.operations += 1
        if self.operations > MAX_OPERATIONS:
            raise ResourceLimitError("order search exceeds the operation attempt limit")


def _dependency_closure(scenario: dict[str, Any]) -> set[tuple[str, str]]:
    closure = {tuple(edge) for edge in scenario["dependencies"]}
    while True:
        expanded = closure | {
            (left, right)
            for left, middle in closure
            for middle2, right in closure
            if middle == middle2
        }
        if expanded == closure:
            return closure
        closure = expanded


def _topological_orders(
    ids: tuple[str, ...], closure: set[tuple[str, str]]
) -> Iterator[tuple[str, ...]]:
    predecessors: dict[str, set[str]] = {item: set() for item in ids}
    for before, after in closure:
        if before in predecessors and after in predecessors:
            predecessors[after].add(before)

    def visit(prefix: tuple[str, ...], remaining: tuple[str, ...]) -> Iterator[tuple[str, ...]]:
        if not remaining:
            yield prefix
            return
        placed = set(prefix)
        for candidate in remaining:
            if predecessors[candidate] <= placed:
                rest = tuple(item for item in remaining if item != candidate)
                yield from visit(prefix + (candidate,), rest)

    yield from visit((), ids)


def _run_order(
    scenario: dict[str, Any],
    order: tuple[str, ...],
    budget: _Budget,
) -> tuple[str, tuple[str, ...] | None]:
    budget.sequence()
    patches = {patch["id"]: patch for patch in scenario["patches"]}
    document = scenario["document"]
    try:
        for patch_id in order:
            document = _execute_patch(document, patches[patch_id], budget.operation)
    except PatchFailure as exc:
        failure_key = "F:" + json.dumps(
            [exc.patch, exc.operation, exc.code], ensure_ascii=True, separators=(",", ":")
        )
        return failure_key, None
    violation_ids = tuple(violations(document, scenario["invariants"]))
    return "S:" + canonical_json(document), violation_ids


def _make_outcome(key: str, violated: tuple[str, ...] | None) -> dict[str, Any]:
    if key.startswith("F:"):
        patch, operation, code = json.loads(key[2:])
        return {
            "status": "failure",
            "error": {"patch": patch, "operation": operation, "code": code},
        }
    return {
        "status": "success",
        "document": json.loads(key[2:]),
        "violations": list(violated or ()),
    }


def _witness(order: tuple[str, ...], key: str, violated: tuple[str, ...] | None) -> dict[str, Any]:
    return {"order": list(order), "outcome": _make_outcome(key, violated)}


def _summarize_subset(
    scenario: dict[str, Any],
    ids: tuple[str, ...],
    closure: set[tuple[str, str]],
    budget: _Budget,
) -> dict[str, Any]:
    order_count = 0
    first_order: tuple[str, ...] | None = None
    first_key: str | None = None
    first_violations: tuple[str, ...] | None = None
    second_order: tuple[str, ...] | None = None
    second_key: str | None = None
    second_violations: tuple[str, ...] | None = None
    for order in _topological_orders(ids, closure):
        order_count += 1
        key, violated = _run_order(scenario, order, budget)
        if first_order is None:
            first_order, first_key, first_violations = order, key, violated
        elif second_order is None and key != first_key:
            second_order, second_key, second_violations = order, key, violated
    if first_order is None:
        raise ResourceLimitError("dependency graph has no legal order")
    witnesses: list[dict[str, Any]] = []
    if second_order is not None:
        witnesses = [
            _witness(first_order, first_key or "", first_violations),
            _witness(second_order, second_key or "", second_violations),
        ]
    return {
        "order_count": order_count,
        "sensitive": second_order is not None,
        "witnesses": witnesses,
    }


def audit(value: Any) -> dict[str, Any]:
    """Audit every legal order of every nonempty patch subset exactly."""
    scenario = validate_scenario(value)
    sorted_ids = tuple(sorted(patch["id"] for patch in scenario["patches"]))
    closure = _dependency_closure(scenario)
    budget = _Budget()
    summaries: dict[tuple[str, ...], dict[str, Any]] = {}
    full_clusters: dict[str, dict[str, Any]] = {}
    success_count = failure_count = valid_count = 0
    valid_directions: dict[tuple[str, str], str | None] = {}
    full_order_count = 0

    for size in range(1, len(sorted_ids) + 1):
        for subset in itertools.combinations(sorted_ids, size):
            if size != len(sorted_ids):
                summaries[subset] = _summarize_subset(scenario, subset, closure, budget)
                continue
            order_count = 0
            first_order: tuple[str, ...] | None = None
            first_key: str | None = None
            first_violations: tuple[str, ...] | None = None
            second_order: tuple[str, ...] | None = None
            second_key: str | None = None
            second_violations: tuple[str, ...] | None = None
            for order in _topological_orders(subset, closure):
                order_count += 1
                full_order_count += 1
                key, violated = _run_order(scenario, order, budget)
                if first_order is None:
                    first_order, first_key, first_violations = order, key, violated
                elif second_order is None and key != first_key:
                    second_order, second_key, second_violations = order, key, violated

                cluster = full_clusters.get(key)
                if cluster is None:
                    cluster = {
                        "count": 0,
                        "first_order": list(order),
                        "key": key,
                        "violations": violated,
                    }
                    full_clusters[key] = cluster
                cluster["count"] += 1

                if key.startswith("F:"):
                    failure_count += 1
                else:
                    success_count += 1
                    if not violated:
                        valid_count += 1
                        positions = {patch_id: index for index, patch_id in enumerate(order)}
                        for left_index, left in enumerate(sorted_ids):
                            for right in sorted_ids[left_index + 1 :]:
                                direction = left if positions[left] < positions[right] else right
                                pair = (left, right)
                                previous = valid_directions.get(pair, direction)
                                if pair not in valid_directions:
                                    valid_directions[pair] = direction
                                elif previous != direction:
                                    valid_directions[pair] = None

            if first_order is None:
                raise ResourceLimitError("dependency graph has no legal full order")
            full_witnesses: list[dict[str, Any]] = []
            if second_order is not None:
                full_witnesses = [
                    _witness(first_order, first_key or "", first_violations),
                    _witness(second_order, second_key or "", second_violations),
                ]
            summaries[subset] = {
                "order_count": order_count,
                "sensitive": second_order is not None,
                "witnesses": full_witnesses,
            }

    pair_reports = []
    for left_index, left in enumerate(sorted_ids):
        for right in sorted_ids[left_index + 1 :]:
            summary = summaries[(left, right)]
            pair_reports.append(
                {
                    "ids": [left, right],
                    "order_count": summary["order_count"],
                    "order_sensitive": summary["sensitive"],
                    "witnesses": summary["witnesses"],
                }
            )

    minimal_sets = []
    sensitive_subsets = [subset for subset, result in summaries.items() if result["sensitive"]]
    for subset in sorted(sensitive_subsets, key=lambda ids: (len(ids), ids)):
        if any(
            len(other) < len(subset)
            and set(other) < set(subset)
            and summaries[other]["sensitive"]
            for other in sensitive_subsets
        ):
            continue
        minimal_sets.append(
            {
                "ids": list(subset),
                "order_count": summaries[subset]["order_count"],
                "witnesses": summaries[subset]["witnesses"],
            }
        )

    clusters = []
    for index, cluster in enumerate(
        sorted(full_clusters.values(), key=lambda item: tuple(item["first_order"])), start=1
    ):
        clusters.append(
            {
                "id": f"O{index}",
                "count": cluster["count"],
                "first_order": cluster["first_order"],
                "outcome": _make_outcome(cluster["key"], cluster["violations"]),
            }
        )

    order_sensitive = len(full_clusters) > 1
    all_one_document = len(full_clusters) == 1
    safe = (
        full_order_count > 0
        and failure_count == 0
        and valid_count == full_order_count
        and all_one_document
    )
    required_precedence = []
    if valid_count:
        for (left, right), direction in sorted(valid_directions.items()):
            if direction is not None:
                other = right if direction == left else left
                required_precedence.append([direction, other])

    report = {
        "schema_version": 1,
        "mode": "audit",
        "scenario": scenario["id"],
        "patch_ids": list(sorted_ids),
        "base_violations": violations(scenario["document"], scenario["invariants"]),
        "order_count": full_order_count,
        "success_count": success_count,
        "failure_count": failure_count,
        "valid_count": valid_count,
        "order_sensitive": order_sensitive,
        "safe": safe,
        "clusters": clusters,
        "witnesses": summaries[sorted_ids]["witnesses"],
        "pairs": pair_reports,
        "minimal_sets": minimal_sets,
        "required_precedence": sorted(required_precedence),
    }
    if len(canonical_json(report).encode("ascii")) > MAX_REPORT_BYTES:
        raise ResourceLimitError("audit report exceeds the 4 MiB limit")
    return report


def replay(value: Any, order: Any) -> dict[str, Any]:
    """Replay one explicit legal order and return its structured result."""
    scenario = validate_scenario(value)
    if not isinstance(order, (list, tuple)) or any(not isinstance(item, str) for item in order):
        raise ScenarioError("replay order must be a sequence of patch IDs")
    expected = {patch["id"] for patch in scenario["patches"]}
    if len(order) != len(expected) or set(order) != expected:
        raise ScenarioError("replay order must contain every patch ID exactly once")
    positions = {patch_id: index for index, patch_id in enumerate(order)}
    for before, after in scenario["dependencies"]:
        if positions[before] >= positions[after]:
            raise ScenarioError("replay order violates dependencies")
    budget = _Budget()
    key, violated = _run_order(scenario, tuple(order), budget)
    outcome = _make_outcome(key, violated)
    safe = outcome["status"] == "success" and not outcome["violations"]
    return {
        "schema_version": 1,
        "mode": "replay",
        "scenario": scenario["id"],
        "order": list(order),
        "outcome": outcome,
        "safe": safe,
    }
