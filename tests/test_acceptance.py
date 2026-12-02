"""Named acceptance tests mapped one-to-one to docs/ACCEPTANCE.md."""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch as mock_patch

from patch_paradox import (
    PatchFailure,
    ResourceLimitError,
    ScenarioError,
    apply_patch,
    audit,
    load_scenario,
    render,
    replay,
    validate_scenario,
)
from patch_paradox.config import MAX_INPUT_BYTES, MAX_NODES
from patch_paradox.pointer import SemanticPatchError, parse_pointer, read_tokens

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
_UNSET = object()


def scenario(
    patches: list[dict] | None = None,
    document: object = _UNSET,
    dependencies: list[list[str]] | None = None,
    invariants: list[dict] | None = None,
    name: str = "case",
) -> dict:
    return {
        "schema_version": 1,
        "id": name,
        "document": {} if document is _UNSET else document,
        "patches": patches if patches is not None else [
            {"id": "A", "ops": [{"op": "add", "path": "/x", "value": 1}]}
        ],
        "dependencies": dependencies if dependencies is not None else [],
        "invariants": invariants if invariants is not None else [],
    }


def op(name: str, path: str = "/x", **fields: object) -> dict:
    return {"op": name, "path": path, **fields}


def run_patch(document: object, operations: list[dict]) -> object:
    return apply_patch(document, {"id": "P", "ops": operations})


class Acceptance(unittest.TestCase):
    def assertInvalid(self, value: object) -> None:
        with self.assertRaises(ScenarioError):
            validate_scenario(value)

    def assertPatchCode(self, code: str, document: object, operations: list[dict]) -> None:
        with self.assertRaises(PatchFailure) as caught:
            run_patch(document, operations)
        self.assertEqual(caught.exception.code, code)

    def test_A001_bom_and_unicode_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scenario.json"
            path.write_bytes(b"\xef\xbb\xbf" + json.dumps(scenario(document={"\u00e9": "e\u0301"}), ensure_ascii=False).encode())
            loaded = load_scenario(path)
            self.assertEqual(loaded["document"], {"\u00e9": "e\u0301"})

    def test_A002_malformed_utf8_and_json_reject(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for content in (b"\xff", b"{"):
                path.write_bytes(content)
                with self.assertRaises(ScenarioError):
                    load_scenario(path)

    def test_A003_duplicate_keys_reject_at_every_depth(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            valid = json.dumps(scenario())
            for text in ('{"a":1,"a":2}', valid.replace('"document": {}', '"document": {"x":1,"x":2}')):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ScenarioError):
                    load_scenario(path)

    def test_A004_float_exponent_and_nonfinite_reject(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for token in ("1.5", "1e2", "NaN", "Infinity"):
                path.write_text(
                    '{"schema_version":1,"id":"x","document":{"x":' + token
                    + '},"patches":[{"id":"A","ops":[{"op":"test","path":"","value":null}]}],'
                    '"dependencies":[],"invariants":[]}',
                    encoding="utf-8",
                )
                with self.assertRaises(ScenarioError):
                    load_scenario(path)

    def test_A005_integer_exact_bounds(self) -> None:
        bound = 9_007_199_254_740_991
        self.assertEqual(validate_scenario(scenario(document=bound))["document"], bound)
        self.assertInvalid(scenario(document=bound + 1))
        self.assertInvalid(scenario(document=-bound - 1))

    def test_A006_boolean_is_not_integer_schema_value(self) -> None:
        value = scenario(invariants=[{"id": "range", "kind": "int_range", "path": "/x", "min": True, "max": 2}])
        self.assertInvalid(value)
        value["schema_version"] = True
        self.assertInvalid(value)

    def test_A007_exact_top_level_and_version(self) -> None:
        value = scenario()
        value["unexpected"] = 1
        self.assertInvalid(value)
        value = scenario()
        value["schema_version"] = 2
        self.assertInvalid(value)
        value = scenario()
        del value["invariants"]
        self.assertInvalid(value)

    def test_A008_identifier_rules_duplicates_and_case(self) -> None:
        valid = scenario([
            {"id": "A", "ops": [op("add", "/a", value=1)]},
            {"id": "a", "ops": [op("add", "/b", value=1)]},
        ])
        self.assertEqual(len(validate_scenario(valid)["patches"]), 2)
        for bad in ("1bad", "x" * 33, "é", "a.b"):
            invalid = scenario()
            invalid["id"] = bad
            self.assertInvalid(invalid)
        self.assertInvalid(scenario([valid["patches"][0], copy.deepcopy(valid["patches"][0])]))

    def test_A009_patch_cardinality_bounds(self) -> None:
        patch = {"id": "A", "ops": [op("add", "/x", value=1)]}
        self.assertEqual(len(validate_scenario(scenario([patch] * 1))["patches"]), 1)
        seven = [{"id": chr(65 + i), "ops": [op("add", f"/{i}", value=i)]} for i in range(7)]
        self.assertEqual(len(validate_scenario(scenario(seven))["patches"]), 7)
        for patches in ([], seven + [{"id": "H", "ops": [op("add", "/h", value=1)]}]):
            self.assertInvalid(scenario(patches))

    def test_A010_operation_cardinality_bounds(self) -> None:
        self.assertEqual(len(validate_scenario(scenario([{"id": "A", "ops": [op("test", "", value={})]}]))["patches"][0]["ops"]), 1)
        ten = [op("test", "", value={}) for _ in range(10)]
        self.assertEqual(len(validate_scenario(scenario([{"id": "A", "ops": ten}]))["patches"][0]["ops"]), 10)
        for ops in ([], ten + [op("test", "", value={})]):
            self.assertInvalid(scenario([{"id": "A", "ops": ops}]))

    def test_A011_operation_exact_shapes_and_names(self) -> None:
        valid_ops = [
            op("add", "/x", value=1), op("remove"), op("replace", "/x", value=1),
            op("test", "/x", value=1), op("copy", "/x", **{"from": "/y"}),
            op("move", "/x", **{"from": "/y"}),
        ]
        for valid in valid_ops:
            validate_scenario(scenario([{"id": "A", "ops": [valid]}]))
        for invalid in (
            op("remove", "/x", extra=True), op("replace", "/x"),
            op("add", "/x", value=1, extra=True), op("unknown", "/x"),
            {"op": "copy", "path": "/x"},
        ):
            self.assertInvalid(scenario([{"id": "A", "ops": [invalid]}]))

    def test_A012_dependency_pair_shape_duplicates_and_self_edge(self) -> None:
        patches = [
            {"id": item, "ops": [op("add", f"/{item}", value=1)]} for item in "AB"
        ]
        for edges in (([["A"]]), [["A", "A"]], [["A", "B"], ["A", "B"]]):
            self.assertInvalid(scenario(patches, dependencies=edges))
        self.assertEqual(audit(scenario(patches, dependencies=[["A", "B"]]))["order_count"], 1)

    def test_A013_unknown_dependency_endpoint_rejects(self) -> None:
        self.assertInvalid(scenario(dependencies=[["A", "missing"]]))

    def test_A014_dependency_cycles_reject(self) -> None:
        patches = [{"id": item, "ops": [op("add", f"/{item}", value=1)]} for item in "ABC"]
        self.assertInvalid(scenario(patches, dependencies=[["A", "B"], ["B", "C"], ["C", "A"]]))

    def test_A015_invariant_ids_and_exact_fields(self) -> None:
        base = {"id": "exists", "path": "/x", "kind": "exists"}
        self.assertEqual(validate_scenario(scenario(invariants=[base]))["invariants"], [base])
        self.assertInvalid(scenario(invariants=[base, base]))
        self.assertInvalid(scenario(invariants=[{**base, "extra": 1}]))
        self.assertInvalid(scenario(invariants=[{"id": "bad id", "path": "/x", "kind": "exists"}]))

    def test_A016_invariant_kind_and_type_enum(self) -> None:
        for kind in ("exists", "equals", "int_range", "type"):
            fields = {
                "exists": {},
                "equals": {"value": None},
                "int_range": {"min": 0, "max": 1},
                "type": {"value": "object"},
            }[kind]
            validate_scenario(scenario(invariants=[{"id": "i", "kind": kind, "path": "", **fields}]))
        self.assertInvalid(scenario(invariants=[{"id": "i", "kind": "type", "path": "", "value": "number"}]))
        self.assertInvalid(scenario(invariants=[{"id": "i", "kind": "missing", "path": ""}]))

    def test_A017_range_endpoints_are_integer_and_ordered(self) -> None:
        inv = {"id": "r", "path": "/x", "kind": "int_range", "min": 1, "max": 0}
        self.assertInvalid(scenario(invariants=[inv]))
        self.assertInvalid(scenario(invariants=[{**inv, "max": True}]))

    def test_A018_string_key_surrogate_and_depth_limits(self) -> None:
        self.assertInvalid(scenario(document={"x" * 4097: 0}))
        self.assertInvalid(scenario(document="\ud800"))
        validate_scenario(scenario(name="A" * 32))
        nested: object = 0
        for _ in range(33):
            nested = [nested]
        with self.assertRaises(ResourceLimitError):
            validate_scenario(scenario(document=nested))
        self.assertInvalid(scenario(name="x" * 33))

    def test_A019_node_and_input_byte_limits(self) -> None:
        with self.assertRaises(ResourceLimitError):
            validate_scenario(scenario(document=[None] * MAX_NODES))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "large.json"
            path.write_bytes(b" " * (MAX_INPUT_BYTES + 1))
            with self.assertRaises(ResourceLimitError):
                load_scenario(path)

    def test_A020_regular_file_missing_and_directory_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ScenarioError):
                load_scenario(directory)
            with self.assertRaises(ScenarioError):
                load_scenario(Path(directory) / "missing.json")
            file_path = Path(directory) / "read-denied.json"
            file_path.write_text("{}", encoding="utf-8")
            with mock_patch("builtins.open", side_effect=PermissionError("denied")):
                with self.assertRaises(ScenarioError):
                    load_scenario(file_path)

    def test_A021_validation_and_patch_are_defensive(self) -> None:
        original = scenario(document={"x": {"y": 1}})
        validated = validate_scenario(original)
        validated["document"]["x"]["y"] = 2
        self.assertEqual(original["document"]["x"]["y"], 1)
        doc = {"x": [1]}
        result = run_patch(doc, [op("add", "/x/-", value={"y": 2})])
        result["x"][1]["y"] = 3
        self.assertEqual(doc, {"x": [1]})

    def test_A022_root_remove_and_root_to_child_move_reject(self) -> None:
        for operation in (op("remove", ""), op("move", "/x", **{"from": ""})):
            self.assertInvalid(scenario([{"id": "A", "ops": [operation]}]))

    def test_A023_empty_pointer_reads_root(self) -> None:
        value = {"x": 1}
        self.assertEqual(read_tokens(value, parse_pointer("")), value)

    def test_A024_empty_object_key_is_reachable(self) -> None:
        self.assertEqual(read_tokens({"": 7}, parse_pointer("/")), 7)

    def test_A025_multiple_empty_tokens_are_distinct(self) -> None:
        self.assertEqual(read_tokens({"": {"": 4}}, parse_pointer("//")), 4)

    def test_A026_slash_and_tilde_escapes(self) -> None:
        self.assertEqual(parse_pointer("/a~1b/~0x"), ("a/b", "~x"))
        self.assertEqual(read_tokens({"a/b": {"~x": 9}}, parse_pointer("/a~1b/~0x")), 9)

    def test_A027_tilde_zero_one_decodes_left_to_right(self) -> None:
        self.assertEqual(parse_pointer("/~01"), ("~1",))
        self.assertEqual(read_tokens({"~1": "literal"}, parse_pointer("/~01")), "literal")

    def test_A028_malformed_tilde_and_missing_slash_reject(self) -> None:
        for pointer in ("x", "/~", "/~2"):
            with self.assertRaises(ScenarioError):
                parse_pointer(pointer)

    def test_A029_percent_and_unicode_keys_are_literal(self) -> None:
        value = {"%2F": 1, "é": 2}
        self.assertEqual(read_tokens(value, parse_pointer("/%2F")), 1)
        self.assertEqual(read_tokens(value, parse_pointer("/é")), 2)

    def test_A030_object_numeric_key_is_not_an_index(self) -> None:
        self.assertEqual(read_tokens({"01": 8}, parse_pointer("/01")), 8)

    def test_A031_object_dash_key_reads_and_modifies_normally(self) -> None:
        self.assertEqual(run_patch({"-": 1}, [op("replace", "/-", value=2)]), {"-": 2})

    def test_A032_array_zero_and_last_index_are_valid(self) -> None:
        self.assertEqual(read_tokens(["a", "b"], parse_pointer("/0")), "a")
        self.assertEqual(read_tokens(["a", "b"], parse_pointer("/1")), "b")

    def test_A033_noncanonical_and_unicode_array_indexes_reject(self) -> None:
        for token in ("00", "-1", "+1", " 1", "١"):
            with self.subTest(token=token), self.assertRaises(SemanticPatchError) as caught:
                read_tokens(["a", "b"], (token,))
            self.assertEqual(caught.exception.code, "INDEX")

    def test_A034_array_bounds_and_huge_decimal_fail_index(self) -> None:
        for token in ("2", "999999999999999999999999999999999999999999"):
            with self.subTest(token=token), self.assertRaises(SemanticPatchError) as caught:
                read_tokens(["a"], (token,))
            self.assertEqual(caught.exception.code, "INDEX")

    def test_A035_dash_is_only_array_add_destination(self) -> None:
        self.assertEqual(run_patch([1], [op("add", "/-", value=2)]), [1, 2])
        self.assertPatchCode("INDEX", [1], [op("replace", "/-", value=2)])
        self.assertEqual(run_patch({}, [op("add", "/-", value=2)]), {"-": 2})

    def test_A036_missing_parent_and_scalar_traversal_categories(self) -> None:
        self.assertPatchCode("MISSING", {}, [op("add", "/missing/x", value=1)])
        self.assertPatchCode("TYPE", {"x": 1}, [op("add", "/x/y", value=1)])

    def test_A037_null_location_is_distinct_from_missing(self) -> None:
        self.assertEqual(read_tokens({"x": None}, ("x",)), None)
        self.assertPatchCode("MISSING", {}, [op("test", "/x", value=None)])

    def test_A038_pointer_length_and_token_boundaries(self) -> None:
        self.assertEqual(len(parse_pointer("/" + "x" * 1023)), 1)
        with self.assertRaises(ScenarioError):
            parse_pointer("/" + "x" * 1024)
        self.assertEqual(len(parse_pointer("/" + "/".join(["x"] * 32))), 32)
        with self.assertRaises(ScenarioError):
            parse_pointer("/" + "/".join(["x"] * 33))

    def test_A039_object_add_creates_and_overwrites(self) -> None:
        self.assertEqual(run_patch({}, [op("add", "/x", value=1)]), {"x": 1})
        self.assertEqual(run_patch({"x": 1}, [op("add", "/x", value=2)]), {"x": 2})

    def test_A040_array_add_inserts_and_appends(self) -> None:
        result = run_patch([1, 3], [op("add", "/1", value=2), op("add", "/2", value=4), op("add", "/-", value=5)])
        self.assertEqual(result, [1, 2, 4, 3, 5])

    def test_A041_root_add_replaces_any_json_value(self) -> None:
        self.assertEqual(run_patch({"x": 1}, [op("add", "", value="root")]), "root")
        self.assertIsNone(run_patch(1, [op("add", "", value=None)]))

    def test_A042_remove_object_and_shift_array(self) -> None:
        self.assertEqual(run_patch({"x": 1, "y": 2}, [op("remove", "/x")]), {"y": 2})
        self.assertEqual(run_patch(["a", "b", "c"], [op("remove", "/1")]), ["a", "c"])

    def test_A043_remove_missing_member_is_missing(self) -> None:
        self.assertPatchCode("MISSING", {}, [op("remove", "/x")])

    def test_A044_replace_object_and_array_locations(self) -> None:
        self.assertEqual(run_patch({"x": 1}, [op("replace", "/x", value=2)]), {"x": 2})
        self.assertEqual(run_patch([1], [op("replace", "/0", value=2)]), [2])

    def test_A045_replace_missing_never_creates(self) -> None:
        self.assertPatchCode("MISSING", {}, [op("replace", "/x", value=1)])

    def test_A046_root_replace_and_test(self) -> None:
        self.assertEqual(run_patch(1, [op("test", "", value=1), op("replace", "", value=None)]), None)

    def test_A047_test_object_order_irrelevant_array_order_significant(self) -> None:
        self.assertEqual(run_patch({"a": 1, "b": 2}, [op("test", "", value={"b": 2, "a": 1})]), {"a": 1, "b": 2})
        self.assertPatchCode("TEST_FAILED", [1, 2], [op("test", "", value=[2, 1])])

    def test_A048_test_distinguishes_boolean_and_integer_recursively(self) -> None:
        self.assertPatchCode("TEST_FAILED", {"a": True}, [op("test", "", value={"a": 1})])
        self.assertPatchCode("TEST_FAILED", [False], [op("test", "", value=[0])])

    def test_A049_test_null_existing_and_missing_locations(self) -> None:
        self.assertEqual(run_patch({"x": None}, [op("test", "/x", value=None)]), {"x": None})
        self.assertPatchCode("MISSING", {}, [op("test", "/x", value=None)])

    def test_A050_copy_is_deep_and_source_is_unchanged(self) -> None:
        original = {"source": {"nested": [1]}}
        result = run_patch(original, [
            {"op": "copy", "from": "/source", "path": "/copy"},
            op("replace", "/copy/nested/0", value=9),
        ])
        self.assertEqual(original, {"source": {"nested": [1]}})
        self.assertEqual(result, {"source": {"nested": [1]}, "copy": {"nested": [9]}})

    def test_A051_copy_root_and_copy_to_root(self) -> None:
        self.assertEqual(run_patch({"x": 1}, [{"op": "copy", "from": "", "path": "/copy"}]), {"x": 1, "copy": {"x": 1}})
        self.assertEqual(run_patch({"x": 1}, [{"op": "copy", "from": "/x", "path": ""}]), 1)

    def test_A052_copy_to_array_index_and_dash(self) -> None:
        result = run_patch([1, 3], [{"op": "copy", "from": "/0", "path": "/1"}, {"op": "copy", "from": "/0", "path": "/-"}])
        self.assertEqual(result, [1, 1, 3, 1])

    def test_A053_move_object_member_removes_source(self) -> None:
        result = run_patch({"x": {"n": 1}}, [{"op": "move", "from": "/x", "path": "/y"}])
        self.assertEqual(result, {"y": {"n": 1}})

    def test_A054_move_array_destination_is_after_removal(self) -> None:
        result = run_patch(["a", "b", "c"], [{"op": "move", "from": "/0", "path": "/2"}])
        self.assertEqual(result, ["b", "c", "a"])

    def test_A055_move_to_array_dash_appends(self) -> None:
        self.assertEqual(run_patch([1, 2], [{"op": "move", "from": "/0", "path": "/-"}]), [2, 1])

    def test_A056_move_nonroot_to_root(self) -> None:
        self.assertEqual(run_patch({"x": 2}, [{"op": "move", "from": "/x", "path": ""}]), 2)

    def test_A057_move_same_existing_path_is_noop(self) -> None:
        self.assertEqual(run_patch({"x": 1}, [{"op": "move", "from": "/x", "path": "/x"}]), {"x": 1})
        self.assertPatchCode("MISSING", {}, [{"op": "move", "from": "/x", "path": "/x"}])

    def test_A058_move_descendant_uses_decoded_token_prefix(self) -> None:
        self.assertPatchCode("MOVE_DESCENDANT", {"a/b": {"child": 1}}, [{"op": "move", "from": "/a~1b", "path": "/a~1b/child"}])
        self.assertEqual(run_patch({"a": 1, "ab": 2}, [{"op": "move", "from": "/a", "path": "/ab"}]), {"ab": 1})

    def test_A059_copy_source_error_precedes_destination_error(self) -> None:
        self.assertPatchCode("MISSING", {}, [{"op": "copy", "from": "/missing", "path": "/bad/x"}])

    def test_A060_move_resolves_source_then_descendant_then_destination(self) -> None:
        self.assertPatchCode("MISSING", {}, [{"op": "move", "from": "/missing", "path": "/missing/child"}])
        self.assertPatchCode("MOVE_DESCENDANT", {"x": {}}, [{"op": "move", "from": "/x", "path": "/x/y"}])
        self.assertPatchCode("TYPE", {"x": 1, "dest": 0}, [{"op": "move", "from": "/x", "path": "/dest/y"}])

    def test_A061_patch_failure_rolls_back_prior_operations(self) -> None:
        document = {"x": 0, "y": 0}
        with self.assertRaises(PatchFailure):
            run_patch(document, [op("replace", "/x", value=1), op("test", "/y", value=9)])
        self.assertEqual(document, {"x": 0, "y": 0})

    def test_A062_move_destination_failure_rolls_back_removal(self) -> None:
        document = {"x": 1, "dest": 0}
        with self.assertRaises(PatchFailure) as caught:
            run_patch(document, [{"op": "move", "from": "/x", "path": "/dest/child"}])
        self.assertEqual(caught.exception.code, "TYPE")
        self.assertEqual(document, {"x": 1, "dest": 0})

    def test_A063_sequence_stops_at_first_failure_without_partial_document(self) -> None:
        report = audit(scenario([
            {"id": "A", "ops": [op("replace", "/x", value=1)]},
            {"id": "B", "ops": [op("test", "/x", value=9), op("replace", "/x", value=2)]},
        ], document={"x": 0}))
        self.assertEqual(report["clusters"][0]["outcome"]["error"], {"patch": "B", "operation": 0, "code": "TEST_FAILED"})
        self.assertNotIn("document", report["clusters"][0]["outcome"])

    def test_A064_operations_keep_patch_internal_order(self) -> None:
        result = run_patch({"x": 0}, [op("replace", "/x", value=1), op("replace", "/x", value=2)])
        self.assertEqual(result, {"x": 2})

    def test_A065_document_growth_is_checked_after_each_operation(self) -> None:
        with mock_patch("patch_paradox.patch.MAX_NODES", 2):
            with self.assertRaises(ResourceLimitError):
                run_patch({"x": 1}, [op("add", "/y", value=2)])
        with mock_patch("patch_paradox.patch.MAX_DEPTH", 1):
            with self.assertRaises(ResourceLimitError):
                run_patch({"x": 0}, [op("replace", "/x", value={"nested": 1})])
        with mock_patch("patch_paradox.patch.MAX_DOCUMENT_BYTES", 10):
            with self.assertRaises(ResourceLimitError):
                run_patch({}, [op("add", "/x", value="long-enough-to-overflow")])

    def test_A066_audit_resource_exhaustion_aborts(self) -> None:
        value = scenario(document={"x": 1}, patches=[{"id": "A", "ops": [op("add", "/y", value=2)]}])
        with mock_patch("patch_paradox.patch.MAX_NODES", 2):
            with self.assertRaises(ResourceLimitError):
                audit(value)

    def test_A067_exists_accepts_null_but_rejects_missing(self) -> None:
        invariant = {"id": "present", "kind": "exists", "path": "/x"}
        patch = {"id": "A", "ops": [op("test", "", value={"x": None})]}
        good = audit(scenario([patch], document={"x": None}, invariants=[invariant]))
        bad = audit(scenario([{"id": "A", "ops": [op("test", "", value={})]}], document={}, invariants=[invariant]))
        self.assertEqual(good["valid_count"], 1)
        self.assertEqual(bad["valid_count"], 0)

    def test_A068_equals_uses_typed_deep_equality(self) -> None:
        invariant = {"id": "same", "kind": "equals", "path": "/x", "value": {"n": True}}
        good_doc = {"x": {"n": True}}
        bad_doc = {"x": {"n": 1}}
        good = audit(scenario([{"id": "A", "ops": [op("test", "", value=good_doc)]}], document=good_doc, invariants=[invariant]))
        bad = audit(scenario([{"id": "A", "ops": [op("test", "", value=bad_doc)]}], document=bad_doc, invariants=[invariant]))
        self.assertEqual(good["valid_count"], 1)
        self.assertEqual(bad["valid_count"], 0)

    def test_A069_integer_range_is_inclusive_and_rejects_bool_missing(self) -> None:
        invariant = {"id": "r", "kind": "int_range", "path": "/n", "min": 2, "max": 4}
        self.assertEqual(audit(scenario(document={"n": 2}, invariants=[invariant]))["valid_count"], 1)
        self.assertEqual(audit(scenario(document={"n": 4}, invariants=[invariant]))["valid_count"], 1)
        for document in ({"n": True}, {}):
            self.assertEqual(audit(scenario(document=document, invariants=[invariant]))["valid_count"], 0)

    def test_A070_all_six_invariant_types(self) -> None:
        cases = [
            ("null", None), ("boolean", True), ("integer", 0), ("string", "x"),
            ("array", []), ("object", {}),
        ]
        for kind, value in cases:
            invariant = {"id": "kind", "kind": "type", "path": "/x", "value": kind}
            document = {"x": value}
            report = audit(scenario([{"id": "A", "ops": [op("test", "", value=document)]}], document=document, invariants=[invariant]))
            self.assertEqual(report["valid_count"], 1, kind)
            wrong = audit(scenario([{"id": "A", "ops": [op("test", "", value=document)]}], document=document, invariants=[{**invariant, "value": "object" if kind != "object" else "array"}]))
            self.assertEqual(wrong["valid_count"], 0, kind)

    def test_A071_invariants_sorted_and_only_final_state_checked(self) -> None:
        patches = [{"id": "A", "ops": [op("replace", "/x", value=0), op("replace", "/x", value=1)]}]
        rules = [
            {"id": "z_rule", "kind": "equals", "path": "/x", "value": 0},
            {"id": "a_rule", "kind": "equals", "path": "/x", "value": 9},
        ]
        result = replay(scenario(patches, document={"x": 2}, invariants=rules), ["A"])
        self.assertFalse(result["safe"])
        self.assertEqual(result["outcome"]["violations"], ["a_rule", "z_rule"])

    def test_A072_base_violations_do_not_prevent_repair(self) -> None:
        inv = {"id": "has_x", "kind": "exists", "path": "/x"}
        result = audit(scenario(document={}, invariants=[inv]))
        self.assertEqual(result["base_violations"], ["has_x"])
        self.assertEqual(result["valid_count"], 1)

    def _assert_golden(self, name: str) -> dict:
        scenario_value = json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
        expected = json.loads((EXAMPLES / f"{name}.expected.json").read_text(encoding="utf-8"))
        result = audit(scenario_value)
        self.assertEqual(result, expected)
        return result

    def test_A073_timeout_full_golden_report(self) -> None:
        report = self._assert_golden("timeout")
        self.assertEqual((report["order_count"], report["valid_count"]), (6, 3))

    def test_A074_array_shift_full_golden_report(self) -> None:
        self._assert_golden("array-shift")

    def test_A075_dependency_full_golden_report(self) -> None:
        self._assert_golden("dependency")

    def test_A076_contextual_full_golden_report(self) -> None:
        self._assert_golden("contextual")

    def test_A077_guarded_full_golden_report(self) -> None:
        self._assert_golden("guarded")

    def test_A078_higher_order_golden_has_insensitive_pairs(self) -> None:
        report = self._assert_golden("higher-order")
        self.assertTrue(report["order_sensitive"])
        self.assertTrue(all(not pair["order_sensitive"] for pair in report["pairs"]))

    def test_A079_single_patch_success_has_no_pair_or_minimal_set(self) -> None:
        report = audit(scenario())
        self.assertTrue(report["safe"])
        self.assertEqual(report["pairs"], [])
        self.assertEqual(report["minimal_sets"], [])

    def test_A080_single_patch_failure_is_unsafe_not_sensitive(self) -> None:
        report = audit(scenario([{"id": "A", "ops": [op("remove", "/missing")]}]))
        self.assertFalse(report["safe"])
        self.assertFalse(report["order_sensitive"])

    def test_A081_distinct_success_documents_form_distinct_clusters(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("replace", "/x", value=1)]},
            {"id": "B", "ops": [op("replace", "/x", value=2)]},
        ], document={"x": 0})
        self.assertEqual(len(audit(value)["clusters"]), 2)

    def test_A082_canonical_object_order_merges_clusters(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("replace", "", value={"a": 1, "b": 2})]},
            {"id": "B", "ops": [op("replace", "", value={"b": 2, "a": 1})]},
        ], document={})
        report = audit(value)
        self.assertEqual(len(report["clusters"]), 1)
        self.assertEqual(report["order_count"], 2)

    def test_A083_success_and_failure_outcomes_are_distinct(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("replace", "/x", value=1)]},
            {"id": "B", "ops": [op("test", "/x", value=0)]},
        ], document={"x": 0})
        report = audit(value)
        self.assertEqual((report["success_count"], report["failure_count"]), (1, 1))
        self.assertTrue(report["order_sensitive"])

    def test_A084_distinct_failure_tuples_are_distinct_outcomes(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("remove", "/x")]},
            {"id": "B", "ops": [op("remove", "/y")]},
        ], document={})
        report = audit(value)
        self.assertEqual(report["failure_count"], 2)
        self.assertEqual(len(report["clusters"]), 2)
        self.assertTrue(report["order_sensitive"])

    def test_A085_identical_failure_tuple_is_unsafe_but_not_sensitive(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("remove", "/missing")]},
            {"id": "B", "ops": [op("test", "", value={})]},
        ], document={})
        report = audit(value)
        self.assertEqual(report["failure_count"], 2)
        self.assertFalse(report["order_sensitive"])
        self.assertFalse(report["safe"])

    def test_A086_equal_success_with_failed_invariant_is_not_sensitive(self) -> None:
        invariant = {"id": "required", "kind": "exists", "path": "/missing"}
        value = scenario([{"id": "A", "ops": [op("test", "", value={})]}], document={}, invariants=[invariant])
        report = audit(value)
        self.assertFalse(report["order_sensitive"])
        self.assertFalse(report["safe"])
        self.assertEqual(report["valid_count"], 0)

    def test_A087_different_valid_documents_are_still_unsafe(self) -> None:
        invariant = {"id": "integer", "kind": "type", "path": "/x", "value": "integer"}
        value = scenario([
            {"id": "A", "ops": [op("replace", "/x", value=1)]},
            {"id": "B", "ops": [op("replace", "/x", value=2)]},
        ], document={"x": 0}, invariants=[invariant])
        report = audit(value)
        self.assertEqual(report["valid_count"], 2)
        self.assertFalse(report["safe"])

    def test_A088_all_topological_orders_are_enumerated_once(self) -> None:
        patches = [{"id": item, "ops": [op("test", "", value={})]} for item in "ABC"]
        report = audit(scenario(patches, dependencies=[["A", "C"]]))
        self.assertEqual(report["order_count"], 3)
        self.assertEqual(sum(cluster["count"] for cluster in report["clusters"]), 3)

    def test_A089_transitive_precedence_survives_subset_omission(self) -> None:
        patches = [{"id": item, "ops": [op("test", "", value={})]} for item in "ABC"]
        report = audit(scenario(patches, dependencies=[["A", "B"], ["B", "C"]]))
        pair_ac = next(pair for pair in report["pairs"] if pair["ids"] == ["A", "C"])
        self.assertEqual(pair_ac["order_count"], 1)

    def test_A090_single_legal_pair_order_is_not_commutativity_evidence(self) -> None:
        value = scenario(
            [{"id": "A", "ops": [op("test", "", value={})]}, {"id": "B", "ops": [op("test", "", value={})]}],
            dependencies=[["A", "B"]],
        )
        pair = audit(value)["pairs"][0]
        self.assertEqual(pair["order_count"], 1)
        self.assertFalse(pair["order_sensitive"])
        self.assertEqual(pair["witnesses"], [])

    def test_A091_witnesses_are_first_lexicographic_distinct_orders(self) -> None:
        report = self._assert_golden("timeout")
        self.assertEqual([witness["order"] for witness in report["witnesses"]], [["A", "B", "C"], ["B", "A", "C"]])

    def test_A092_minimality_excludes_sensitive_non_immediate_subsets(self) -> None:
        base = json.loads((EXAMPLES / "higher-order.json").read_text(encoding="utf-8"))
        base["document"]["w"] = 0
        base["patches"].append({"id": "D", "ops": [op("test", "/w", value=0)]})
        report = audit(base)
        self.assertEqual([item["ids"] for item in report["minimal_sets"]], [["A", "B", "C"]])
        self.assertNotIn(["A", "B", "C", "D"], [item["ids"] for item in report["minimal_sets"]])

    def test_A093_all_independent_minimal_pairs_are_sorted(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("replace", "/x", value=1)]},
            {"id": "B", "ops": [op("replace", "/x", value=2)]},
            {"id": "C", "ops": [op("replace", "/y", value=1)]},
            {"id": "D", "ops": [op("replace", "/y", value=2)]},
        ], document={"x": 0, "y": 0})
        self.assertEqual([item["ids"] for item in audit(value)["minimal_sets"]], [["A", "B"], ["C", "D"]])

    def test_A094_full_order_is_checked_even_when_pairs_are_insensitive(self) -> None:
        report = audit(json.loads((EXAMPLES / "higher-order.json").read_text(encoding="utf-8")))
        self.assertTrue(all(not pair["order_sensitive"] for pair in report["pairs"]))
        self.assertTrue(report["order_sensitive"])

    def test_A095_required_precedence_is_unanimous_across_valid_orders(self) -> None:
        report = self._assert_golden("timeout")
        self.assertIn(["B", "A"], report["required_precedence"])

    def test_A096_no_valid_full_order_has_no_required_precedence(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("test", "/x", value=1)]},
            {"id": "B", "ops": [op("test", "/y", value=1)]},
        ], document={})
        report = audit(value)
        self.assertEqual(report["valid_count"], 0)
        self.assertEqual(report["required_precedence"], [])

    def test_A097_nonunanimous_pair_direction_is_omitted(self) -> None:
        report = self._assert_golden("timeout")
        self.assertFalse(any("C" in pair for pair in report["required_precedence"]))

    def test_A098_clusters_are_ordered_by_first_order_and_counts_sum(self) -> None:
        report = self._assert_golden("contextual")
        first_orders = [tuple(cluster["first_order"]) for cluster in report["clusters"]]
        self.assertEqual(first_orders, sorted(first_orders))
        self.assertEqual(sum(cluster["count"] for cluster in report["clusters"]), report["order_count"])

    def test_A099_seven_patches_enumerate_all_5040_full_orders(self) -> None:
        patches = [{"id": chr(65 + i), "ops": [op("test", "", value={})]} for i in range(7)]
        self.assertEqual(audit(scenario(patches))["order_count"], 5040)

    def test_A100_all_nonempty_subset_order_count_is_bounded(self) -> None:
        patches = [{"id": chr(65 + i), "ops": [op("test", "", value={})]} for i in range(7)]
        from patch_paradox import search

        calls = 0
        original = search._run_order

        def counted(value, order, budget):
            nonlocal calls
            calls += 1
            return original(value, order, budget)

        with mock_patch("patch_paradox.search._run_order", side_effect=counted):
            report = audit(scenario(patches))
        self.assertLessEqual(report["order_count"], 5040)
        self.assertEqual(sum(math_factorial(k) * math_comb(7, k) for k in range(1, 8)), 13_699)
        self.assertEqual(calls, 13_699)

    def test_A101_replay_rejects_missing_duplicate_unknown_and_illegal_ids(self) -> None:
        value = scenario([
            {"id": "A", "ops": [op("test", "", value={})]},
            {"id": "B", "ops": [op("test", "", value={})]},
        ], dependencies=[["A", "B"]])
        for order in (["A"], ["A", "A"], ["A", "C"], ["B", "A"]):
            with self.subTest(order=order), self.assertRaises(ScenarioError):
                replay(value, order)

    def test_A102_replay_matches_audit_for_every_legal_order(self) -> None:
        value = json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8"))
        report = audit(value)
        for order in itertools.permutations(report["patch_ids"]):
            replayed = replay(value, order)
            matching = next(
                cluster["outcome"] for cluster in report["clusters"]
                if cluster["outcome"] == replayed["outcome"]
            )
            self.assertEqual(replayed["outcome"], matching)

    def _cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "patch_paradox", *args],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_A103_cli_audit_exit_codes_reflect_safety(self) -> None:
        safe = self._cli("audit", "examples/dependency.json", "--format", "json")
        unsafe = self._cli("audit", "examples/timeout.json", "--format", "json")
        self.assertEqual(safe.returncode, 0)
        self.assertEqual(unsafe.returncode, 1)

    def test_A104_cli_replay_safe_and_invariant_failure_exit_codes(self) -> None:
        safe = self._cli("replay", "examples/timeout.json", "--order", "B,A,C", "--format", "json")
        invalid = self._cli("replay", "examples/timeout.json", "--order", "A,B,C", "--format", "json")
        self.assertEqual(safe.returncode, 0)
        self.assertEqual(invalid.returncode, 1)

    def test_A105_cli_replay_semantic_failure_is_structured_stdout(self) -> None:
        result = self._cli("replay", "examples/guarded.json", "--order", "A,B", "--format", "json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertEqual(report["outcome"]["error"], {"patch": "B", "operation": 1, "code": "TEST_FAILED"})

    def test_A106_cli_input_error_has_no_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("{", encoding="utf-8")
            result = self._cli("audit", str(path), "--format", "json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("patch-paradox:", result.stderr)

    def test_A107_cli_help_and_version(self) -> None:
        help_result = self._cli("--help")
        version_result = self._cli("--version")
        self.assertEqual(help_result.returncode, 0)
        self.assertEqual(version_result.stdout, "patch-paradox 0.1.0\n")
        self.assertEqual(version_result.returncode, 0)

    def test_A108_invalid_cli_commands_flags_formats_and_order(self) -> None:
        for args in (
            ("wat",), ("audit", "examples/timeout.json", "--bad"),
            ("audit", "examples/timeout.json", "--format", "xml"),
            ("replay", "examples/timeout.json"),
        ):
            result = self._cli(*args)
            self.assertEqual(result.returncode, 2, args)
            self.assertEqual(result.stdout, "", args)

    def test_A109_all_six_golden_json_reports_are_exact(self) -> None:
        names = ("timeout", "array-shift", "dependency", "contextual", "guarded", "higher-order")
        for name in names:
            result = self._cli("audit", f"examples/{name}.json", "--format", "json")
            self.assertIn(result.returncode, (0, 1), name)
            actual = json.loads(result.stdout)
            expected = json.loads((EXAMPLES / f"{name}.expected.json").read_text(encoding="utf-8"))
            self.assertEqual(actual, expected, name)

    def test_A110_timeout_csv_matches_golden_bytes(self) -> None:
        report = audit(json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8")))
        expected = (EXAMPLES / "timeout.expected.csv").read_bytes()
        self.assertEqual(render(report, "csv").encode("utf-8"), expected)

    def test_A111_csv_failure_fields_and_replay_row(self) -> None:
        value = scenario([{"id": "A", "ops": [op("remove", "/missing")]}])
        report = replay(value, ["A"])
        rows = list(__import__("csv").reader(render(report, "csv").splitlines()))
        self.assertEqual(rows[1], ["O1", "1", "A", "failure", "false", "", "A", "0", "MISSING"])

    def test_A112_text_report_includes_analysis_and_limitations(self) -> None:
        text = render(audit(json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8"))), "text")
        for part in ("Orders: 6", "Witness orders", "Pair sensitivity", "Minimal sensitive sets", "Limitations"):
            self.assertIn(part, text)

    def test_A113_html_escapes_hostile_strings_and_contains_json(self) -> None:
        hostile = "<script>alert('x')</script> & \"quoted\""
        report = audit(scenario(
            [{"id": "A", "ops": [op("test", "", value={"x": hostile})]}],
            document={"x": hostile},
        ))
        output = render(report, "html")
        self.assertIn("&lt;script&gt;", output)
        self.assertNotIn(hostile, output)
        self.assertIn("&quot;", output)
        from html import escape

        full_json = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2)
        self.assertIn(escape(full_json, quote=True), output)

    def test_A114_html_is_static_and_uses_native_details(self) -> None:
        output = render(audit(json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8"))), "html").lower()
        self.assertIn("<details>", output)
        self.assertNotIn("<script", output)
        self.assertNotIn("src=", output)
        self.assertNotIn("onclick", output)
        self.assertNotIn("onerror", output)
        self.assertNotIn("data:", output)

    def test_A115_dot_shows_precedence_and_pair_edges_deterministically(self) -> None:
        output = render(audit(json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8"))), "dot")
        self.assertIn('"B" -> "A" [label="valid-order precedence"]', output)
        self.assertIn('[dir=none, label="order sensitive"]', output)
        self.assertIn("base-specific", output)

    def test_A116_dot_replay_is_ordered_chain(self) -> None:
        output = render(replay(json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8")), ["B", "A", "C"]), "dot")
        self.assertIn('"B" -> "A";', output)
        self.assertIn('"A" -> "C";', output)

    def test_A117_all_renderers_have_one_final_lf_and_are_repeatable(self) -> None:
        report = audit(json.loads((EXAMPLES / "timeout.json").read_text(encoding="utf-8")))
        for kind in ("text", "json", "csv", "html", "dot"):
            first = render(report, kind)
            self.assertTrue(first.endswith("\n"), kind)
            self.assertFalse(first.endswith("\n\n"), kind)
            self.assertEqual(first, render(report, kind), kind)
            first.encode("utf-8")

    def test_A118_rendering_does_not_mutate_report_or_input_file(self) -> None:
        path = EXAMPLES / "timeout.json"
        original_bytes = path.read_bytes()
        value = json.loads(original_bytes)
        report = audit(value)
        before = copy.deepcopy(report)
        for kind in ("text", "json", "csv", "html", "dot"):
            render(report, kind)
        self.assertEqual(report, before)
        self.assertEqual(path.read_bytes(), original_bytes)

    def test_A119_import_is_silent_and_does_not_open_files_or_network(self) -> None:
        script = (
            "import builtins, socket; "
            "builtins.open=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('open')); "
            "socket.create_connection=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('network')); "
            "import patch_paradox"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_A120_immutable_manifest_verifies_all_originals(self) -> None:
        manifest = (ROOT / "docs/IMMUTABLE_SHA256.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(manifest), 16)
        for line in manifest:
            digest, relative = line.split("  ", 1)
            actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
            self.assertEqual(actual, digest, relative)

    def test_A121_seeded_independent_oracle_checks_200_scenarios(self) -> None:
        generator = random.Random(12_104)
        for case_index in range(200):
            count = generator.randint(1, 4)
            ids = [chr(65 + index) for index in range(count)]
            base = {"x": generator.randrange(3), "y": generator.randrange(3)}
            patches = []
            for patch_id in ids:
                path = "/" + generator.choice(("x", "y"))
                if generator.random() < 0.35:
                    operation = op("test", path, value=generator.randrange(3))
                else:
                    operation = op("replace", path, value=generator.randrange(3))
                patches.append({"id": patch_id, "ops": [operation]})
            value = scenario(patches, document=base, name=f"oracle-{case_index}")
            report = audit(value)
            independent = {}
            for order in itertools.permutations(ids):
                state = dict(base)
                expected_outcome = None
                for patch_id in order:
                    operation = next(patch["ops"][0] for patch in patches if patch["id"] == patch_id)
                    key = operation["path"][1:]
                    if operation["op"] == "test" and (
                        type(state[key]) is not type(operation["value"])
                        or state[key] != operation["value"]
                    ):
                        expected_outcome = {
                            "status": "failure",
                            "error": {"patch": patch_id, "operation": 0, "code": "TEST_FAILED"},
                        }
                        break
                    if operation["op"] == "replace":
                        state[key] = operation["value"]
                if expected_outcome is None:
                    expected_outcome = {"status": "success", "document": state, "violations": []}
                key = json.dumps(expected_outcome, sort_keys=True, separators=(",", ":"))
                group = independent.setdefault(key, {"count": 0, "first": list(order), "outcome": expected_outcome})
                group["count"] += 1
                self.assertEqual(replay(value, order)["outcome"], expected_outcome, f"case {case_index}, {order}")
            expected_clusters = sorted(independent.values(), key=lambda item: tuple(item["first"]))
            actual_projection = [
                {"count": cluster["count"], "first": cluster["first_order"], "outcome": cluster["outcome"]}
                for cluster in report["clusters"]
            ]
            self.assertEqual(actual_projection, expected_clusters, f"case {case_index}")

    def test_A122_independent_exhaustive_subset_oracle_checks_100_cases(self) -> None:
        generator = random.Random(12_205)
        ids = ("A", "B", "C")
        for case_index in range(100):
            base = {"x": generator.randrange(2), "y": generator.randrange(2)}
            patches = [
                {"id": patch_id, "ops": [op("replace", "/" + generator.choice(("x", "y")), value=generator.randrange(3))]}
                for patch_id in ids
            ]
            value = scenario(patches, document=base, name=f"subset-oracle-{case_index}")
            observed: dict[tuple[str, ...], bool] = {}
            for size in range(1, 4):
                for subset in itertools.combinations(ids, size):
                    outcomes = set()
                    for order in itertools.permutations(subset):
                        state = dict(base)
                        for patch_id in order:
                            operation = next(patch["ops"][0] for patch in patches if patch["id"] == patch_id)
                            state[operation["path"][1:]] = operation["value"]
                        outcomes.add(json.dumps(state, sort_keys=True, separators=(",", ":")))
                    observed[subset] = len(outcomes) > 1
            expected_minimal = [
                subset for subset, sensitive in observed.items()
                if sensitive and not any(
                    observed[other]
                    for other in observed
                    if len(other) < len(subset) and set(other) < set(subset)
                )
            ]
            expected_minimal.sort(key=lambda subset: (len(subset), subset))
            report = audit(value)
            actual_minimal = [tuple(item["ids"]) for item in report["minimal_sets"]]
            self.assertEqual(actual_minimal, expected_minimal, f"case {case_index}")

    def test_A123_reordering_input_patches_and_dependencies_is_stable(self) -> None:
        patches = [{"id": item, "ops": [op("test", "", value={})]} for item in "ABC"]
        value = scenario(patches, dependencies=[["A", "B"], ["A", "C"]])
        reversed_value = copy.deepcopy(value)
        reversed_value["patches"].reverse()
        reversed_value["dependencies"].reverse()
        self.assertEqual(audit(value), audit(reversed_value))

    def test_A124_audit_and_replay_leave_source_bytes_unchanged(self) -> None:
        original = (EXAMPLES / "higher-order.json").read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scenario.json"
            path.write_bytes(original)
            loaded = load_scenario(path)
            audit(loaded)
            replay(loaded, ["A", "B", "C"])
            self.assertEqual(path.read_bytes(), original)


def math_factorial(value: int) -> int:
    result = 1
    for number in range(2, value + 1):
        result *= number
    return result


def math_comb(n: int, k: int) -> int:
    return math_factorial(n) // (math_factorial(k) * math_factorial(n - k))


if __name__ == "__main__":
    unittest.main()
