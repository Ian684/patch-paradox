# Patch Paradox

Patch Paradox is an offline auditor for order-sensitive JSON Patch batches. It exhaustively replays whole patches in every dependency-legal order and reports distinct outcomes, minimal sensitive patch sets, invariant failures, and reproducible witnesses. It uses only Python 3.10+ and the standard library.

It does **not** apply changes to files, access the network, run scenario code, or attempt to resolve conflicts. It analyzes whole-patch reorderings only—not interleavings within patches, Git merge behavior, deployments, or arbitrary program correctness. An `order_sensitive: false` result is not necessarily safe: every order may fail identically or produce the same document while violating an invariant.

## Run it

From the repository root:

```console
python -m patch_paradox --help
python -m patch_paradox audit examples/timeout.json
python -m patch_paradox audit examples/higher-order.json --format json
python -m patch_paradox replay examples/timeout.json --order B,A,C
python -m patch_paradox audit examples/timeout.json --format csv
```

The default report is readable text. `--format` accepts `text`, `json`, `csv`, `html`, or `dot`. Reports go to stdout; redirect them if needed. The program never writes to the scenario or creates report files. Outputs are deterministic UTF-8 with one final line feed.

### Exit status

| Status | Meaning |
| --- | --- |
| `0` | Audit is safe, or replay succeeds and satisfies every invariant. |
| `1` | Audit is unsafe, or replay fails semantically / violates an invariant. |
| `2` | Invalid arguments or input, resource limit, or workload error. |

For example, `python -m patch_paradox audit examples/timeout.json` reports six legal orders, three invariant-valid outcomes, the sensitive pair `A/B`, and observed valid-order precedence `B before A`. It exits `1` because not every legal order is valid and produces the same document. `python -m patch_paradox replay examples/timeout.json --order B,A,C` is a valid replay and exits `0`.

The `higher-order` fixture is an important counterexample: every pair is insensitive when replayed from the base document, yet the complete three-patch set is order-sensitive. Patch Paradox explores complete sets regardless of pairwise results and reports `{A, B, C}` as a minimal sensitive set.

## Scenario format

A scenario is one UTF-8 JSON file, optionally with a BOM. Its top-level keys are exactly `schema_version`, `id`, `document`, `patches`, `dependencies`, and `invariants`. Patch operations remain in their listed order; only complete patches are permuted.

```json
{
  "schema_version": 1,
  "id": "service-config",
  "document": {"timeout": 30, "logging": false},
  "patches": [
    {"id": "raise-timeout", "ops": [
      {"op": "replace", "path": "/timeout", "value": 60}
    ]},
    {"id": "enable-logs", "ops": [
      {"op": "replace", "path": "/logging", "value": true}
    ]}
  ],
  "dependencies": [["enable-logs", "raise-timeout"]],
  "invariants": [
    {"id": "timeout-range", "kind": "int_range", "path": "/timeout", "min": 10, "max": 120},
    {"id": "logging-present", "kind": "exists", "path": "/logging"}
  ]
}
```

The supported operation names are `add`, `remove`, `replace`, `move`, `copy`, and `test`. Each operation uses an RFC 6901-style pointer; pointer parsing and replay follow the documented strict subset in [the specification](docs/SPEC.md). The supported invariant kinds are `exists`, `equals`, `int_range`, and `type` (`null`, `boolean`, `integer`, `string`, `array`, or `object`). A dependency `[before, after]` requires `before` to occur earlier. For a selected subset, the analyzer retains transitive precedence even if an intermediate patch is omitted.

Input limits are enforced before search: 256 KiB, 10,000 JSON nodes, depth 32, at most seven patches and ten operations per patch. The full audit enumerates all legal orders of every nonempty subset. It is bounded to 14,000 sequence evaluations, 1,000,000 operation attempts, and a 4 MiB report. Exceeding a limit is an error, never a partial or “safe” result.

## Reading reports

- **Clusters** group identical final documents or identical failure tuples. Their counts sum to the legal full-order count.
- **Witnesses** are the lexicographically first legal orders with distinct outcomes and can be copied into `replay` to reproduce them.
- **Pair sensitivity** is measured by replaying the pair alone from the original base, under the induced dependencies. One legal pair order is not evidence of commutativity.
- **Minimal sets** are inclusion-minimal sensitive subsets. They are found by checking every proper subset; sensitivity is not assumed to be monotonic.
- **Observed precedence** lists pair directions shared by every full order that succeeds and satisfies all invariants. It is observational—not proof of causation or a recommendation to reorder patches.
- **Base violations** are shown separately. Invariants are evaluated only after a successful complete sequence.

JSON is the complete machine-readable report. CSV is intentionally a cluster summary. HTML is a self-contained accessible static report with escaped input and an expandable JSON report. DOT contains restricted patch IDs and can be rendered by Graphviz. The text report and this README explain the tool's limitations.

## Python API

```python
from patch_paradox import audit, load_scenario, replay, render

scenario = load_scenario("examples/timeout.json")
report = audit(scenario)
print(render(report, "json"))
replayed = replay(scenario, ["B", "A", "C"])
```

`validate_scenario(value)` returns a defensive copy. `apply_patch(document, patch)` returns a new document and never mutates its inputs. `audit`, `replay`, `load_scenario`, or validation raise `ScenarioError` for invalid input and `ResourceLimitError` for a resource/workload limit. A semantic patch failure raises `PatchFailure`, a `SemanticPatchError` with stable `patch`, zero-based `operation`, and `code` attributes. Audit and replay instead return structured semantic failure outcomes.

Imports have no side effects. The library uses no third-party dependencies and makes no network requests. See [the normative specification](docs/SPEC.md), [acceptance catalogue](docs/ACCEPTANCE.md), and [implementation report](docs/IMPLEMENTATION_REPORT.md) for precise behavior, tests, and delivery status.

## Development

```console
python -m compileall -q patch_paradox tests
python -m unittest discover -v
```

GitHub Actions runs those checks on Ubuntu, Windows, and macOS with Python 3.10 and 3.13.
