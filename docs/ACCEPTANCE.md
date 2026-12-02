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

