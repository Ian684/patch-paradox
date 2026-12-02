# AGENTS.md — Patch Paradox v0.1.0

## Mission and acceptance contract
Implement a finished offline developer tool that discovers order-sensitive JSON Patch batches. Outcome quality, simplicity and useful results matter; no line-count or token targets as pass/fail criteria. Approximate scope 3,500–6,000 lines including tests; less is fine when complete. All 124 mandatory named acceptance tests, six CI environments, and exact immutable fixtures required. This file is self-contained: embedded documents below are verbatim; if only AGENTS.md is provided, materialize the listed supporting files from fenced blocks (one terminal LF, UTF-8, LF) and verify the manifest. If ZIP is provided use archive originals. Never edit expected outputs to make tests pass.

## Workflow (one branch and one PR)
1. Inspect current repository only. If ZIP-only starter, safely extract expected files into repo root without executing archive contents or overwriting unrelated files. Verify manifest, record hashes. Do not access local computer, other repositories, secrets, credentials or tokens. No additional permissions. Use only existing GitHub-hosted session tools. No issues, no second working branch/PR, no tags/releases, no direct main push, no self-merge.
2. Design small modules: config/validation, pointer, transactional patch, invariant rules, search/aggregation, reports, CLI. Implement exact limits and error categories. Use standard library and type hints. Avoid overengineering, hidden mutable globals, unnecessary package scaffolding.
3. Implement deterministic exact search and independent test oracle. Explicitly test the higher-order case, transitive precedence, all-failure cases, contextual pair conflict, atomic rollback, array shifts, resource guards, safe/unsafe classification. Check full schema and golden outputs. Do not infer correctness from CI alone.
4. Implement accessible HTML and DOT, plus text JSON CSV. Document CLI exit codes, limitations, how to supply real patches and integrate CI, how to interpret witnesses. Provide example commands, actual outputs from fixtures. Never claim general Git conflict or production safety guarantee. No arbitrary code execution, web requests or writing input data at runtime.
5. Create MIT LICENSE (copyright 2026 Ian684), CHANGELOG.md with v0.1.0 development entry, README.md, .gitignore, .gitattributes for LF. Add .github/workflows/ci.yml, matrix ubuntu-latest/windows-latest/macos-latest × Python 3.10/3.13, push and pull_request, permissions contents: read, checkout/setup-python supported versions, fail-fast false. Run unittest discover -v, compileall, golden CLI checks via portable Python tests. No package installation/deps beyond Python. No publishing workflow. Record exact executed commands, results, IDs and commit hashes in docs/IMPLEMENTATION_REPORT.md; map all 124 IDs to actual tests and record original fixture hashes and recheck. Include limitations and actual blockers. Never fabricate results. Delete starter ZIP once originals are verified; optional remove START_HERE.md.
6. Use same PR for all fixes. Inspect actual six CI jobs before requesting final review if observable; report approvals as blocked, not passed. Record CI run links and commit at report preparation; report is a historical snapshot. Don't repeatedly update solely for newer runs, and don't open another PR or modify main to record post-merge CI. If only metadata is blocked, report that separately. Owner merges. After merge verify only if session remains available; do not imply future monitoring. Never delete default/protected/active/unmerged branches. Enable automatic deletion of merged head branches when existing permission allows; if merge has happened and safe existing permission allows, remove only the merged working branch after verifying merge. If unavailable report owner action. Do not modify other repos or grant permissions.
7. Automatically configure current repository Description and Topics with existing permissions, preserve existing relevant topics, verify via readback. Description: An offline auditor for order-sensitive JSON patches, minimal conflicts, and reproducible counterexamples. Topics: json-patch, json-pointer, configuration-management, static-analysis, developer-tools, conflict-detection, combinatorics, python, cli, zero-dependencies. If permission denied, state actual error and list desired metadata in same PR; no new tokens or permissions. Final PR summary: implemented functions, actual tests, observed CI runs, blockers, cleanup and metadata status. Finish all feasible work, not just a plan.

## Required architecture and acceptance details
The following files are normative and included to permit standalone operation. RFC standards are linked in SPEC; the deliberately strict subset is specified there. The supplied oracle outputs are independent fixture calculations, not evidence of implementation success.

### Embedded file: `docs/SPEC.md`

```text
# Patch Paradox v0.1.0 — normative specification

## 1. Goal and limits
Build an offline, read-only auditor of order-sensitive changes to JSON documents. A patch is an ordered sequence of operations; the analyzer changes the order of whole patches only, never operations inside a patch. It is not a Git merge engine, a deployment engine, a concurrent-interleaving verifier, or a proof of arbitrary program correctness. No network, external packages, eval, subprocesses, shell execution, or writes to input files at runtime. Python 3.10+ standard library only. All outputs are deterministic. The RFC references are https://www.rfc-editor.org/rfc/rfc6901 and https://www.rfc-editor.org/rfc/rfc6902 . This is a documented strict subset, NOT a claim of full RFC conformance.

## 2. Input
Single UTF-8 JSON scenario (optional UTF-8 BOM), max 256 KiB, regular file only, read at most limit+1 bytes. Exact top-level keys: `schema_version` (integer 1), `id` (ASCII identifier), `document` (any supported JSON value), `patches` (array), `dependencies` (array), `invariants` (array). Reject duplicate object keys at any depth, malformed UTF-8/JSON, nonfinite numbers, all floating-point syntax including 1.0 and exponent notation, unpaired surrogates, depth over 32, any integer outside [-9007199254740991,9007199254740991], and unexpected/missing keys. Bool is not int. Input JSON has at most 10000 nodes (count each value, including containers and root; keys are not nodes); strings and keys <=4096 Unicode code points. Identifiers match ASCII `[A-Za-z][A-Za-z0-9_-]{0,31}`. IDs case-sensitive. Order of object keys is irrelevant; array order matters. Preserve input strings exactly, no Unicode normalization. No external paths or references in scenario.

`patches`: 1..7 objects with exactly `id`, `ops`. Unique IDs. Each ops array 1..10 operation objects. Each operation requires `op`, `path`; add/replace/test also `value`; copy/move also `from`; remove no extra fields. Reject other fields (strict schema choice, unlike RFC ignoring unknown members). All path/from strings <=1024 chars, parsed before exploration, max 32 tokens. Invalid pointer syntax is input error, a syntactically valid but unresolvable path is replay failure. Root removal and moving from root to nonroot are deliberately unsupported (input error); moving root to itself permitted no-op after resolving source. Root add, replace, copy destination, test supported. Document JSON null is a real value, never missing.

`dependencies`: 0..21 pairs `[before_id, after_id]`, both known, different, no duplicate, DAG required. Each means before must occur earlier when both are present. For subsets use the induced partial order (restrict the original graph's transitive closure to selected IDs); omission of an intermediate patch does not remove precedence. Reject cyclic graph before replay. There is no default replay order; audit enumerates lexicographically by ID, and replay takes explicit order.

`invariants`: 0..16 objects with unique `id`, `path`, `kind` and exact additional fields. `exists` no additional fields; `equals` has `value`; `int_range` has `min`, `max` integers (min<=max); `type` has `value` one of `null`, `boolean`, `integer`, `string`, `array`, `object`. Check only FINAL document of successful whole sequence. Missing location fails every invariant, including equals null; wrong type fails int_range. Return sorted violated invariant IDs. No code expressions, regex or arbitrary predicates. Invariant paths use read semantics. A `-` token can be an object key but cannot read an array element. An invalid base invariant does not prevent exploration: final state is what matters; separately report `base_violations`.

## 3. JSON Pointer and replay
Empty string identifies root. Nonempty must start `/`; split on literal slash, decode each token left to right: `~0` -> `~`, `~1` -> `/`; reject any other tilde escape including trailing tilde. Thus `~01` becomes literal `~1`, not slash. Empty tokens valid. No URI fragment decoding, no percent decoding, no normalization. Object lookup uses literal decoded key. Array indexes use ASCII `0|[1-9][0-9]*`, no signs, whitespace, leading zeros or Unicode digits. `-` only valid as final add-like array destination; object `-` is normal key. Read/replace/remove index < length; add index <= length, `-` appends. Avoid converting unbounded digit strings to int: compare digit length or bounded conversion. Missing parent is never automatically created. Traversal of scalar fails.

Operations: add inserts array element or sets/replaces object key; root add replaces root. Remove requires existing nonroot target and deletes it. Replace requires existing target; root replaces. Test requires deep JSON equality and does not change state. Copy reads existing source and deep-copies then add at destination; no shared references. Move resolves existing source, rejects moving into its own proper descendant (decoded token prefix, not raw string), removes then adds to destination evaluated AFTER removal; equal decoded source/destination is a no-op only after source existence check. Moving nonroot to root supported. Every value copied defensively. Deep equality treats booleans distinct from integers; object order irrelevant, array order significant, null distinct from missing. Implement without Python's bool==1 confusion. All supported integers exact. JSON canonical key = `json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)`; key equality agrees with supported JSON equality.

Apply each whole patch transactionally: operate on independent copy, stop at first failing op, no partial changes visible to caller. A failed sequence stops at first failed patch; never continue after failure. Do not expose the partially mutated document. A semantic failure is one of `MISSING`, `INDEX`, `TYPE`, `TEST_FAILED`, `MOVE_DESCENDANT`. `MISSING` for absent object member; `INDEX` for invalid array index spelling or bounds (including read `-`); `TYPE` for traversing a scalar or using scalar parent; `TEST_FAILED` for unequal existing value; `MOVE_DESCENDANT` for proper-descendant move, checked after source resolves and before removal. If multiple errors, resolve move/copy source first, then descendant check, then destination after removal (move) or directly (copy); other ops resolve parent then final target, test compares last. Error tuple is patch id, zero-based operation index, code. Error messages may be human friendly but are not outcome identity. Syntactically valid root removal rejected in validation, not a runtime semantic failure.

Bound output growth after EACH operation (even intermediate): at most 10000 document nodes, depth 32, canonical ASCII JSON byte length <= 256 KiB. Also limit base and operation values to these bounds. Before copy/add/replace/move, ensure allocations cannot blow up beyond a small bounded multiple of limit (source and value individually bounded; check after operation). Exceeding any is a resource-limit error, abort WHOLE audit with exit 2, never classify it as a semantic patch failure or produce partial success report. No arbitrary wall-clock timeout as correctness criterion.

## 4. Order analysis
Use sorted IDs, enumerate all topological orders (lexicographic DFS or filter all permutations) of full patch set. Up to 7! = 5040 full orders. For every nonempty subset, enumerate all legal orders with restricted transitive precedence. Total unconstrained orders over all nonempty subsets <= 13699 for n=7. The empty subset is defined to have one successful outcome (base), but not enumerated or counted. Pair, full and subset analysis may reuse exact results. No random sampling, heuristic pruning, partial results, or inference from pairwise analysis alone. Global budget <= 14000 sequence evaluations (cache results if reusing) and <= 1,000,000 operation attempts; exceeding aborts with resource-limit error. Bound report canonical byte size to 4 MiB, abort rather than truncate silently. Can retain only compact keys, counts and witnesses during subset analysis. Do not store every full sequence's document copy. If resource cap reached, report input/workload error exit 2, never safe.

A sequence outcome is either success with final canonical document (invariant violations derived from it) or failure with error tuple. Outcomes differ if success vs failure, differing canonical documents, or differing failure tuple. Different failure tuples count as order-sensitive even if all fail; identical failure does not imply healthy. Classify `order_sensitive` iff number of distinct outcomes >1. `safe` iff every legal full order succeeds, satisfies all final invariants, AND all successful documents equal. `order_sensitive=false` is not synonymous with safe. Report booleans separately. A subset is sensitive using its own replays from original base, not from arbitrary prefixes. An inclusion-minimal sensitive subset is sensitive and has NO sensitive proper subset (check all proper subsets, not only immediate subsets; sensitivity not assumed monotonic). Return all minimal sensitive subsets sorted by (size, ids). Pair matrix reports sensitivity for each unordered pair from original base and under dependency restrictions; a pair with only one legal order is not evidence of commutativity. No context-independent claims. Full-order analysis must still run even if every pair is insensitive. Witnesses are lexicographically first two legal orders yielding distinct outcomes: choose first order, then first order with different key. Witnesses include outcomes as specified below. `required_precedence` is observational: ordered pairs appearing in that order in every full sequence that succeeds AND satisfies invariants; include declared/transitive edges too; empty if no such order. Do not describe as causation or guaranteed independent requirement. No automatic fixing or applying to disk.

## 5. API and output schema
Suggested package `patch_paradox` modules config.py, pointer.py, patch.py, invariants.py, search.py, reports.py, cli.py, __main__.py, __init__.py; can split logically. Public API `load_scenario(path)`, `validate_scenario(value)` returns defensive copy, `apply_patch(document, patch)` returns new document or raises structured semantic error, `audit(scenario)` and `replay(scenario, order)` return dictionaries, `render(report, format)` returns str. Document public API; validate input on audit/replay. Import silent, no side effects. `apply_patch` accepts validated patch or validates its schema itself; never mutate inputs on success or failure. API error types documented, distinguish resource and semantic failures. CLI `python -m patch_paradox audit SCENARIO [--format text|json|csv|html|dot]` and `python -m patch_paradox replay SCENARIO --order A,B,C [--format text|json|csv|html|dot]`; default text. Replay requires all patch IDs exactly once in legal dependency order. Bad args/input/resource exit 2, stdout empty, clean stderr without traceback; audit safe exit 0 else 1; replay success with no violations exit 0 else 1; help/version exit 0, version 0.1.0. UTF-8 stdout with one LF regardless of OS, no timestamps/paths; never write reports unless caller redirects. Replay errors are structured results on stdout, not stderr. Broken pipe handled cleanly (exit 2 if possible).

Outcome object exactly `{status:"success",document:<JSON>,violations:[id...]}` OR `{status:"failure",error:{patch:id,operation:index,code:code}}`. Outcome clusters ordered by lexicographically earliest sequence in cluster. Each cluster exactly `{id:"O1" (sequential),count:int,first_order:[ids],outcome:<outcome>}`. Witness exactly `{order:[ids],outcome:<outcome>}`. Full audit report exactly `{schema_version:1,mode:"audit",scenario:id,patch_ids:[sorted ids],base_violations:[ids],order_count:int,success_count:int,failure_count:int,valid_count:int,order_sensitive:bool,safe:bool,clusters:[...],witnesses:[zero or two],pairs:[...],minimal_sets:[...],required_precedence:[[before,after],...]}`. Pair entries exactly `{ids:[a,b],order_count:int,order_sensitive:bool,witnesses:[zero or two]}`. Minimal entries exactly `{ids:[...],order_count:int,witnesses:[two]}`. Pair entries lexicographic, required_precedence lexicographic, minimal sets size then lexicographic. All count fields full legal order counts, valid_count counts success with no violations. Replay report exactly `{schema_version:1,mode:"replay",scenario:id,order:[ids],outcome:<outcome>,safe:bool}` where safe means success without violations. JSON pretty indent 2, ensure_ascii=False, sort_keys=True, no NaN, exactly final LF. Golden comparisons parse JSON (key order irrelevant), CSV exact bytes.

CSV audit columns `cluster,count,first_order,status,valid,violations,error_patch,error_operation,error_code`; rows in cluster order; first_order joins IDs with `|`; valid lowercase true/false; violations join `|`; failure violations empty and valid false, successful error fields empty. Replay same header, one row O1/count 1. `csv.writer` LF. CSV intentionally cluster summary, not full report; use JSON for all data. Text includes counts, status, clusters, witness orders, pair sensitivity, minimal sets, precedence, base violations and limitations. HTML self-contained accessible static document with UTF-8 meta, headings, tables, captions, native details sections for witnesses and full JSON (escaped). Include full report via escaped pretty JSON in pre; no scripts, external resources, inline event handlers, data URLs. Escape all untrusted text with `html.escape(...,quote=True)`; don't interpret input as markup. DOT audit `digraph` with quoted ID nodes, edges for required_precedence labeled `valid-order precedence`, pair sensitivity edges `dir=none, label="order sensitive"`; replay graph chain ordered IDs. IDs already restricted; no user doc strings in DOT. Include a comment that pair sensitivity is base-specific and precedence is observed among valid orders. All renderers deterministic, nonmutating. No claims of visual verification without actual tests.

## 6. Required examples and verification
Immutable examples are shipped. `timeout` has six orders, 3 valid, 3 invalid, all successful; two clusters; minimal A/B; required precedence B before A. `array-shift` shows index-dependent targets. `dependency` demonstrates only one order, no sensitivity. `contextual` shows base pair B/C insensitive but context after A changes outcome. `guarded` shows test failure, rollback. `higher-order` has all base pairs insensitive but full order sensitive (three-patch minimal set); use supplied reference. Golden JSON files contain complete exact audit reports: compare parsed JSON; separately test exact CSV bytes and replay schema. Add further examples from real config-like structures with no secrets. All source/fixture/spec files from package immutable except starter README/START_HERE; remove redundant archive after extraction. No third-party data copied without license.
```

### Embedded file: `docs/ACCEPTANCE.md`

```text
# Mandatory acceptance catalogue

Each ID maps to a distinct named unittest method. Subtests may add coverage but cannot replace named methods. Use only stdlib unittest. For oracle tests use independent code, not production functions for expected values. Run from repo root with `python -m unittest discover -v`. For safety/resource tests use small controlled fixtures and patch test-only constants if needed, never weaken production limits. Verify every assertion actually checks behavior.

## Input validation

- A001: UTF-8 BOM and Unicode labels parse without normalization.
- A002: Malformed UTF-8 and malformed JSON reject cleanly.
- A003: Duplicate top-level and nested keys reject.
- A004: Floating-point, exponent and nonfinite tokens reject.
- A005: Integer boundaries accepted and outside rejected.
- A006: Booleans rejected in integer schema fields.
- A007: Exact top-level keys and schema version enforced.
- A008: Identifier regex, length, case and duplicates enforced.
- A009: Patch list bounds 1 and 7 accepted, 0 and 8 rejected.
- A010: Operation list bounds 1 and 10 accepted, 0 and 11 rejected.
- A011: Every operation exact fields enforced, unknown op rejected.
- A012: Dependency pairs valid, duplicates and self edges rejected.
- A013: Unknown dependency endpoints rejected.
- A014: Dependency cycles including length three rejected.
- A015: Invariant IDs and exact fields validated.
- A016: Invariant kinds and type enumeration validated.
- A017: Range endpoints integer and ordered.
- A018: String/key length, surrogate and depth limits enforced.
- A019: Node count and input byte limits enforced.
- A020: Regular-file check, unreadable path and directory clean errors.
- A021: Defensive copies and no source mutation.
- A022: Root remove and root-to-nonroot move rejected before audit.

## Pointer semantics

- A023: Empty pointer resolves root.
- A024: Empty object key reachable by slash.
- A025: Multiple empty tokens resolved correctly.
- A026: Slash escape ~1 and tilde escape ~0 decoded.
- A027: ~01 decodes literal ~1 not slash.
- A028: Malformed tilde and missing initial slash rejected.
- A029: Percent and Unicode literal keys remain unchanged.
- A030: Object numeric keys not array indexes.
- A031: Object dash key read and modified normally.
- A032: Array index zero and last element valid.
- A033: Leading zero, negative, plus, whitespace and Unicode digits rejected for arrays.
- A034: Out-of-range index and extremely long digit token fail INDEX.
- A035: Array dash valid only for add-like destination.
- A036: Missing parent and scalar traversal produce correct code.
- A037: Null target distinct from missing target.
- A038: Pointer max length and depth boundaries checked.

## Patch replay

- A039: Object add creates and overwrites members.
- A040: Array add inserts, appends by index and by dash.
- A041: Root add replaces root including scalar and null.
- A042: Object remove and array remove shift correctly.
- A043: Remove missing member fails MISSING.
- A044: Replace existing object or array location.
- A045: Replace missing location fails, never creates.
- A046: Root replace and root test supported.
- A047: Test object ordering irrelevant, array ordering significant.
- A048: Test distinguishes true from 1 and false from 0 recursively.
- A049: Test null existing succeeds, missing fails.
- A050: Copy independent deep value, source unchanged.
- A051: Copy to root and from root supported within resource limits.
- A052: Copy to array index and append supported.
- A053: Move object member removes source.
- A054: Move within array evaluates destination after removal.
- A055: Move to array dash appends.
- A056: Move nonroot to root supported.
- A057: Move same existing path no-op, missing path fails.
- A058: Move descendant detects decoded prefix, not raw string prefix.
- A059: Copy source resolution precedes destination resolution.
- A060: Move source resolution precedes descendant and destination errors.
- A061: Whole-patch rollback after failed test.
- A062: Whole-patch rollback after invalid destination on move.
- A063: Sequence stops first failure and hides partial state.
- A064: Patch operations retain original internal order.
- A065: Post-operation document depth, node and byte limits enforced.
- A066: Resource failure aborts whole audit rather than semantic outcome.

## Invariants and search

- A067: Exists accepts null but rejects missing.
- A068: Equals uses deep typed equality.
- A069: Range endpoints inclusive, booleans and missing rejected.
- A070: All six type kinds checked, wrong types rejected.
- A071: Invariant order sorted and no intermediate enforcement.
- A072: Base violations reported but can be repaired.
- A073: Timeout full report equals immutable golden.
- A074: Array-shift full report equals immutable golden.
- A075: Dependency full report equals immutable golden.
- A076: Contextual full report equals immutable golden.
- A077: Guarded full report equals immutable golden.
- A078: Higher-order full report equals immutable golden, all pairs insensitive.
- A079: Single patch success, no pair or minimal sets.
- A080: Single patch failure unsafe but not order-sensitive.
- A081: Distinct success documents produce distinct clusters.
- A082: Canonical object ordering merges equal documents.
- A083: Success and failure distinct even with same initial state.
- A084: Different failure tuple produces distinct outcome.
- A085: Identical failure tuple groups orders and remains unsafe.
- A086: Equal success documents with failed invariants unsafe but not sensitive.
- A087: Different valid documents unsafe despite all invariants passing.
- A088: All topological orders enumerated exactly once.
- A089: Transitive dependency retained in subset after intermediate omission.
- A090: One legal pair order not reported as proof of commutativity.
- A091: Lexicographically first two differing outcomes returned as witnesses.
- A092: Minimal sets exclude every sensitive proper subset, not only immediate subsets.
- A093: Multiple independent minimal pairs all returned sorted.
- A094: Full order explored even when pairs insensitive.
- A095: Required precedence includes all valid-order unanimous pair directions.
- A096: No valid full orders gives empty required precedence.
- A097: Nonunanimous direction omitted from observed precedence.
- A098: Cluster ordering by earliest sequence, counts sum exactly.
- A099: Seven no-op patches enumerate 5040 full orders, bounded runtime without wallclock claim.
- A100: All nonempty subset permutations counted <=13699.
- A101: Replay rejects missing, duplicate, unknown and illegal IDs.
- A102: Replay and audit agree on outcomes for every legal order.

## CLI reports and integrity

- A103: CLI audit safe exit 0, unsafe exit 1.
- A104: Replay safe exit 0 and invariant failure exit 1.
- A105: Replay semantic failure structured stdout and exit 1.
- A106: CLI input, syntax, resource errors exit 2 no stdout.
- A107: Help and version exit 0, version exact.
- A108: Invalid commands, flags, format and missing order rejected.
- A109: JSON schema exact and all six golden reports compare.
- A110: CSV timeout golden bytes identical.
- A111: CSV failure fields and replay single row correct.
- A112: Text contains counts, witnesses, pairs, minimal sets and limitations.
- A113: HTML escapes hostile document strings and contains full JSON.
- A114: HTML no scripts, external assets or event handlers, native details.
- A115: DOT declared/observed precedence and sensitive pair edges deterministic.
- A116: DOT replay order chain and restricted IDs.
- A117: All formats UTF-8 one final LF, repeat identical.
- A118: Rendering does not mutate report or input files.
- A119: Import silent without filesystem or network side effects.
- A120: Immutable spec, fixtures and acceptance hashes verified.
- A121: Seeded independent oracle compares >=200 small cases, every legal order.
- A122: Independent exhaustive subset oracle verifies minimality on >=100 cases.
- A123: Reordering input patch list and dependency list does not change audit.
- A124: Audit and replay leave source scenario bytes unchanged.

```

### Embedded file: `.github/copilot-instructions.md`

```text
Read AGENTS.md completely before editing. Its embedded specification and acceptance catalogue are normative. Use one working branch and one PR, zero external dependencies, no release, no local computer or other repositories. Preserve fixtures, run tests and document actual CI results. Configure repository metadata and merged branch cleanup only with existing permissions.
```

### Embedded file: `examples/array-shift.expected.json`

```json
{
  "base_violations": [],
  "clusters": [
    {
      "count": 1,
      "first_order": [
        "A",
        "B"
      ],
      "id": "O1",
      "outcome": {
        "document": {
          "servers": [
            "B",
            "Modified"
          ]
        },
        "status": "success",
        "violations": []
      }
    },
    {
      "count": 1,
      "first_order": [
        "B",
        "A"
      ],
      "id": "O2",
      "outcome": {
        "document": {
          "servers": [
            "Modified",
            "C"
          ]
        },
        "status": "success",
        "violations": []
      }
    }
  ],
  "failure_count": 0,
  "minimal_sets": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "document": {
              "servers": [
                "B",
                "Modified"
              ]
            },
            "status": "success",
            "violations": []
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "servers": [
                "Modified",
                "C"
              ]
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "mode": "audit",
  "order_count": 2,
  "order_sensitive": true,
  "pairs": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "order_sensitive": true,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "document": {
              "servers": [
                "B",
                "Modified"
              ]
            },
            "status": "success",
            "violations": []
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "servers": [
                "Modified",
                "C"
              ]
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "patch_ids": [
    "A",
    "B"
  ],
  "required_precedence": [],
  "safe": false,
  "scenario": "array-shift",
  "schema_version": 1,
  "success_count": 2,
  "valid_count": 2,
  "witnesses": [
    {
      "order": [
        "A",
        "B"
      ],
      "outcome": {
        "document": {
          "servers": [
            "B",
            "Modified"
          ]
        },
        "status": "success",
        "violations": []
      }
    },
    {
      "order": [
        "B",
        "A"
      ],
      "outcome": {
        "document": {
          "servers": [
            "Modified",
            "C"
          ]
        },
        "status": "success",
        "violations": []
      }
    }
  ]
}
```

### Embedded file: `examples/array-shift.json`

```json
{
  "dependencies": [],
  "document": {
    "servers": [
      "A",
      "B",
      "C"
    ]
  },
  "id": "array-shift",
  "invariants": [],
  "patches": [
    {
      "id": "A",
      "ops": [
        {
          "op": "remove",
          "path": "/servers/0"
        }
      ]
    },
    {
      "id": "B",
      "ops": [
        {
          "op": "replace",
          "path": "/servers/1",
          "value": "Modified"
        }
      ]
    }
  ],
  "schema_version": 1
}
```

### Embedded file: `examples/contextual.expected.json`

```json
{
  "base_violations": [],
  "clusters": [
    {
      "count": 4,
      "first_order": [
        "A",
        "B",
        "C"
      ],
      "id": "O1",
      "outcome": {
        "document": {
          "x": 1,
          "y": 0
        },
        "status": "success",
        "violations": []
      }
    },
    {
      "count": 2,
      "first_order": [
        "A",
        "C",
        "B"
      ],
      "id": "O2",
      "outcome": {
        "document": {
          "x": 1,
          "y": 1
        },
        "status": "success",
        "violations": []
      }
    }
  ],
  "failure_count": 0,
  "minimal_sets": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 1
            },
            "status": "success",
            "violations": []
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 0
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "mode": "audit",
  "order_count": 6,
  "order_sensitive": true,
  "pairs": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "order_sensitive": true,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 1
            },
            "status": "success",
            "violations": []
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 0
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    },
    {
      "ids": [
        "A",
        "C"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    },
    {
      "ids": [
        "B",
        "C"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    }
  ],
  "patch_ids": [
    "A",
    "B",
    "C"
  ],
  "required_precedence": [],
  "safe": false,
  "scenario": "contextual",
  "schema_version": 1,
  "success_count": 6,
  "valid_count": 6,
  "witnesses": [
    {
      "order": [
        "A",
        "B",
        "C"
      ],
      "outcome": {
        "document": {
          "x": 1,
          "y": 0
        },
        "status": "success",
        "violations": []
      }
    },
    {
      "order": [
        "A",
        "C",
        "B"
      ],
      "outcome": {
        "document": {
          "x": 1,
          "y": 1
        },
        "status": "success",
        "violations": []
      }
    }
  ]
}
```

### Embedded file: `examples/contextual.json`

```json
{
  "dependencies": [],
  "document": {
    "x": 0,
    "y": 0
  },
  "id": "contextual",
  "invariants": [],
  "patches": [
    {
      "id": "A",
      "ops": [
        {
          "op": "replace",
          "path": "/x",
          "value": 1
        }
      ]
    },
    {
      "id": "B",
      "ops": [
        {
          "from": "/x",
          "op": "copy",
          "path": "/y"
        }
      ]
    },
    {
      "id": "C",
      "ops": [
        {
          "op": "replace",
          "path": "/y",
          "value": 0
        }
      ]
    }
  ],
  "schema_version": 1
}
```

### Embedded file: `examples/dependency.expected.json`

```json
{
  "base_violations": [],
  "clusters": [
    {
      "count": 1,
      "first_order": [
        "B",
        "A"
      ],
      "id": "O1",
      "outcome": {
        "document": {
          "timeout": 60
        },
        "status": "success",
        "violations": []
      }
    }
  ],
  "failure_count": 0,
  "minimal_sets": [],
  "mode": "audit",
  "order_count": 1,
  "order_sensitive": false,
  "pairs": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 1,
      "order_sensitive": false,
      "witnesses": []
    }
  ],
  "patch_ids": [
    "A",
    "B"
  ],
  "required_precedence": [
    [
      "B",
      "A"
    ]
  ],
  "safe": true,
  "scenario": "dependency",
  "schema_version": 1,
  "success_count": 1,
  "valid_count": 1,
  "witnesses": []
}
```

### Embedded file: `examples/dependency.json`

```json
{
  "dependencies": [
    [
      "B",
      "A"
    ]
  ],
  "document": {
    "timeout": 30
  },
  "id": "dependency",
  "invariants": [],
  "patches": [
    {
      "id": "A",
      "ops": [
        {
          "op": "replace",
          "path": "/timeout",
          "value": 60
        }
      ]
    },
    {
      "id": "B",
      "ops": [
        {
          "op": "replace",
          "path": "/timeout",
          "value": 10
        }
      ]
    }
  ],
  "schema_version": 1
}
```

### Embedded file: `examples/guarded.expected.json`

```json
{
  "base_violations": [],
  "clusters": [
    {
      "count": 1,
      "first_order": [
        "A",
        "B"
      ],
      "id": "O1",
      "outcome": {
        "error": {
          "code": "TEST_FAILED",
          "operation": 1,
          "patch": "B"
        },
        "status": "failure"
      }
    },
    {
      "count": 1,
      "first_order": [
        "B",
        "A"
      ],
      "id": "O2",
      "outcome": {
        "document": {
          "x": 1,
          "y": 9
        },
        "status": "success",
        "violations": []
      }
    }
  ],
  "failure_count": 1,
  "minimal_sets": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "error": {
              "code": "TEST_FAILED",
              "operation": 1,
              "patch": "B"
            },
            "status": "failure"
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 9
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "mode": "audit",
  "order_count": 2,
  "order_sensitive": true,
  "pairs": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "order_sensitive": true,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "error": {
              "code": "TEST_FAILED",
              "operation": 1,
              "patch": "B"
            },
            "status": "failure"
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 9
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "patch_ids": [
    "A",
    "B"
  ],
  "required_precedence": [
    [
      "B",
      "A"
    ]
  ],
  "safe": false,
  "scenario": "guarded",
  "schema_version": 1,
  "success_count": 1,
  "valid_count": 1,
  "witnesses": [
    {
      "order": [
        "A",
        "B"
      ],
      "outcome": {
        "error": {
          "code": "TEST_FAILED",
          "operation": 1,
          "patch": "B"
        },
        "status": "failure"
      }
    },
    {
      "order": [
        "B",
        "A"
      ],
      "outcome": {
        "document": {
          "x": 1,
          "y": 9
        },
        "status": "success",
        "violations": []
      }
    }
  ]
}
```

### Embedded file: `examples/guarded.json`

```json
{
  "dependencies": [],
  "document": {
    "x": 0,
    "y": 0
  },
  "id": "guarded",
  "invariants": [],
  "patches": [
    {
      "id": "A",
      "ops": [
        {
          "op": "replace",
          "path": "/x",
          "value": 1
        }
      ]
    },
    {
      "id": "B",
      "ops": [
        {
          "op": "replace",
          "path": "/y",
          "value": 9
        },
        {
          "op": "test",
          "path": "/x",
          "value": 0
        }
      ]
    }
  ],
  "schema_version": 1
}
```

### Embedded file: `examples/higher-order.expected.json`

```json
{
  "base_violations": [],
  "clusters": [
    {
      "count": 4,
      "first_order": [
        "A",
        "B",
        "C"
      ],
      "id": "O1",
      "outcome": {
        "document": {
          "x": 1,
          "y": 1,
          "z": 1
        },
        "status": "success",
        "violations": []
      }
    },
    {
      "count": 2,
      "first_order": [
        "B",
        "C",
        "A"
      ],
      "id": "O2",
      "outcome": {
        "document": {
          "x": 0,
          "y": 1,
          "z": 1
        },
        "status": "success",
        "violations": []
      }
    }
  ],
  "failure_count": 0,
  "minimal_sets": [
    {
      "ids": [
        "A",
        "B",
        "C"
      ],
      "order_count": 6,
      "witnesses": [
        {
          "order": [
            "A",
            "B",
            "C"
          ],
          "outcome": {
            "document": {
              "x": 1,
              "y": 1,
              "z": 1
            },
            "status": "success",
            "violations": []
          }
        },
        {
          "order": [
            "B",
            "C",
            "A"
          ],
          "outcome": {
            "document": {
              "x": 0,
              "y": 1,
              "z": 1
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "mode": "audit",
  "order_count": 6,
  "order_sensitive": true,
  "pairs": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    },
    {
      "ids": [
        "A",
        "C"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    },
    {
      "ids": [
        "B",
        "C"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    }
  ],
  "patch_ids": [
    "A",
    "B",
    "C"
  ],
  "required_precedence": [],
  "safe": false,
  "scenario": "higher-order",
  "schema_version": 1,
  "success_count": 6,
  "valid_count": 6,
  "witnesses": [
    {
      "order": [
        "A",
        "B",
        "C"
      ],
      "outcome": {
        "document": {
          "x": 1,
          "y": 1,
          "z": 1
        },
        "status": "success",
        "violations": []
      }
    },
    {
      "order": [
        "B",
        "C",
        "A"
      ],
      "outcome": {
        "document": {
          "x": 0,
          "y": 1,
          "z": 1
        },
        "status": "success",
        "violations": []
      }
    }
  ]
}
```

### Embedded file: `examples/higher-order.json`

```json
{
  "dependencies": [],
  "document": {
    "x": 0,
    "y": 0,
    "z": 0
  },
  "id": "higher-order",
  "invariants": [],
  "patches": [
    {
      "id": "A",
      "ops": [
        {
          "op": "replace",
          "path": "/x",
          "value": 0
        }
      ]
    },
    {
      "id": "B",
      "ops": [
        {
          "from": "/y",
          "op": "copy",
          "path": "/x"
        },
        {
          "op": "replace",
          "path": "/z",
          "value": 1
        }
      ]
    },
    {
      "id": "C",
      "ops": [
        {
          "from": "/z",
          "op": "copy",
          "path": "/x"
        },
        {
          "op": "replace",
          "path": "/y",
          "value": 1
        }
      ]
    }
  ],
  "schema_version": 1
}
```

### Embedded file: `examples/timeout.expected.csv`

```csv
cluster,count,first_order,status,valid,violations,error_patch,error_operation,error_code
O1,3,A|B|C,success,false,timeout_min,,,
O2,3,B|A|C,success,true,,,,
```

### Embedded file: `examples/timeout.expected.json`

```json
{
  "base_violations": [],
  "clusters": [
    {
      "count": 3,
      "first_order": [
        "A",
        "B",
        "C"
      ],
      "id": "O1",
      "outcome": {
        "document": {
          "logging": true,
          "retries": 3,
          "timeout": 10
        },
        "status": "success",
        "violations": [
          "timeout_min"
        ]
      }
    },
    {
      "count": 3,
      "first_order": [
        "B",
        "A",
        "C"
      ],
      "id": "O2",
      "outcome": {
        "document": {
          "logging": true,
          "retries": 3,
          "timeout": 60
        },
        "status": "success",
        "violations": []
      }
    }
  ],
  "failure_count": 0,
  "minimal_sets": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "document": {
              "logging": false,
              "retries": 3,
              "timeout": 10
            },
            "status": "success",
            "violations": [
              "timeout_min"
            ]
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "logging": false,
              "retries": 3,
              "timeout": 60
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    }
  ],
  "mode": "audit",
  "order_count": 6,
  "order_sensitive": true,
  "pairs": [
    {
      "ids": [
        "A",
        "B"
      ],
      "order_count": 2,
      "order_sensitive": true,
      "witnesses": [
        {
          "order": [
            "A",
            "B"
          ],
          "outcome": {
            "document": {
              "logging": false,
              "retries": 3,
              "timeout": 10
            },
            "status": "success",
            "violations": [
              "timeout_min"
            ]
          }
        },
        {
          "order": [
            "B",
            "A"
          ],
          "outcome": {
            "document": {
              "logging": false,
              "retries": 3,
              "timeout": 60
            },
            "status": "success",
            "violations": []
          }
        }
      ]
    },
    {
      "ids": [
        "A",
        "C"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    },
    {
      "ids": [
        "B",
        "C"
      ],
      "order_count": 2,
      "order_sensitive": false,
      "witnesses": []
    }
  ],
  "patch_ids": [
    "A",
    "B",
    "C"
  ],
  "required_precedence": [
    [
      "B",
      "A"
    ]
  ],
  "safe": false,
  "scenario": "timeout",
  "schema_version": 1,
  "success_count": 6,
  "valid_count": 3,
  "witnesses": [
    {
      "order": [
        "A",
        "B",
        "C"
      ],
      "outcome": {
        "document": {
          "logging": true,
          "retries": 3,
          "timeout": 10
        },
        "status": "success",
        "violations": [
          "timeout_min"
        ]
      }
    },
    {
      "order": [
        "B",
        "A",
        "C"
      ],
      "outcome": {
        "document": {
          "logging": true,
          "retries": 3,
          "timeout": 60
        },
        "status": "success",
        "violations": []
      }
    }
  ]
}
```

### Embedded file: `examples/timeout.json`

```json
{
  "dependencies": [],
  "document": {
    "logging": false,
    "retries": 3,
    "timeout": 30
  },
  "id": "timeout",
  "invariants": [
    {
      "id": "timeout_min",
      "kind": "int_range",
      "max": 120,
      "min": 30,
      "path": "/timeout"
    }
  ],
  "patches": [
    {
      "id": "A",
      "ops": [
        {
          "op": "replace",
          "path": "/timeout",
          "value": 60
        }
      ]
    },
    {
      "id": "B",
      "ops": [
        {
          "op": "replace",
          "path": "/timeout",
          "value": 10
        }
      ]
    },
    {
      "id": "C",
      "ops": [
        {
          "op": "replace",
          "path": "/logging",
          "value": true
        }
      ]
    }
  ],
  "schema_version": 1
}
```

### Embedded file: `docs/IMMUTABLE_SHA256.txt`

```text
e0db2582cb4030d3133bf0fb9da31519685c7058e1e6fc16eafe41947fa50d95  docs/SPEC.md
ed6fc53c37c80187f77a64f9632bb3b30cfda7ca6b154ebadfda06bfc7d16bca  docs/ACCEPTANCE.md
05eb018da5fc41d71ad9409cff82bad916950f6487a92435fd993f736c927c67  .github/copilot-instructions.md
1a3571357d86abb5dfe223ddea9ff0bc394b2d68c6fcdd940a3cf36a48ac6a74  examples/array-shift.expected.json
56d391d3decfdf44c36b8b1677542f22f640a74cf92eb102a4c21a8894415a87  examples/array-shift.json
1e1eb26d2727701c6e69af64428e7daed78ec95d530c7beafac3b79fdab26ae7  examples/contextual.expected.json
2dbab4c201829e409e16975aac2e4c3ad703316c00e14ed3f896ff3751ff9ecd  examples/contextual.json
66e739a1c64df723a51bb228e8c2364091574f735bea9ff64eb4110b517002aa  examples/dependency.expected.json
a7add2088064284545461f27e425579f56f1a91b418cbb512bad52ea62debc2e  examples/dependency.json
35e471ae5ae8200eec53c438cc13500d8445a064c2479363cc2f6bdd6f8a1760  examples/guarded.expected.json
a352b1346322aa65b06483c1090bbe006593f907765f23585f7f9c39b5f58cb6  examples/guarded.json
ed629067b23ebf4b880fa34c40ddd5b8703284d804b382a34ec9636e2306f429  examples/higher-order.expected.json
48234dc97022e2e73f2b8055b622d60a25de1b33448239bba778de76f70645ce  examples/higher-order.json
fda059c54fc4e7c2f605cb14546930c0dcdb7572afdcee68761bccabc7dab185  examples/timeout.expected.csv
e8e804b0a29ea2dbe34bce2c25b086849c45b6f1b9fc4ba5ee5789b8533e9493  examples/timeout.expected.json
e97129670aaac1f5784e495d7088584da5a94de8306f36bfe57e462fc6be123d  examples/timeout.json
```
