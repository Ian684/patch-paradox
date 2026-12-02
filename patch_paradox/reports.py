"""Deterministic text, JSON, CSV, HTML, and DOT report renderers."""

from __future__ import annotations

import csv
import html
import io
import json
from typing import Any


CSV_HEADER = [
    "cluster", "count", "first_order", "status", "valid", "violations",
    "error_patch", "error_operation", "error_code",
]


def _json(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def _clusters(report: dict[str, Any]) -> list[dict[str, Any]]:
    if report["mode"] == "audit":
        return report["clusters"]
    return [
        {
            "id": "O1",
            "count": 1,
            "first_order": report["order"],
            "outcome": report["outcome"],
        }
    ]


def _csv(report: dict[str, Any]) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for cluster in _clusters(report):
        outcome = cluster["outcome"]
        success = outcome["status"] == "success"
        error = outcome.get("error", {})
        writer.writerow(
            [
                cluster["id"],
                cluster["count"],
                "|".join(cluster["first_order"]),
                outcome["status"],
                str(success and not outcome.get("violations")).lower(),
                "|".join(outcome.get("violations", [])),
                error.get("patch", ""),
                error.get("operation", ""),
                error.get("code", ""),
            ]
        )
    return stream.getvalue()


def _text(report: dict[str, Any]) -> str:
    lines = [f"Patch Paradox v0.1.0 — {report['mode']} {report['scenario']}"]
    if report["mode"] == "audit":
        lines.extend(
            [
                f"Orders: {report['order_count']} (success {report['success_count']}, "
                f"failure {report['failure_count']}, valid {report['valid_count']})",
                f"Order-sensitive: {str(report['order_sensitive']).lower()}",
                f"Safe: {str(report['safe']).lower()}",
                f"Base invariant violations: {', '.join(report['base_violations']) or 'none'}",
                "Outcome clusters:",
            ]
        )
        for cluster in report["clusters"]:
            outcome = cluster["outcome"]
            state = outcome["status"]
            details = (
                "violations=" + ",".join(outcome["violations"])
                if state == "success"
                else "error=" + ",".join(
                    str(outcome["error"][key]) for key in ("patch", "operation", "code")
                )
            )
            lines.append(
                f"  {cluster['id']} count={cluster['count']} "
                f"first={' -> '.join(cluster['first_order'])} {state} {details}"
            )
        lines.append("Witness orders:")
        for witness in report["witnesses"]:
            lines.append("  " + " -> ".join(witness["order"]))
        lines.append("Pair sensitivity (base-specific):")
        for pair in report["pairs"]:
            lines.append(
                f"  {' / '.join(pair['ids'])}: {str(pair['order_sensitive']).lower()} "
                f"({pair['order_count']} legal orders)"
            )
        lines.append(
            "Minimal sensitive sets: "
            + (", ".join("{" + ", ".join(item["ids"]) + "}" for item in report["minimal_sets"]) or "none")
        )
        lines.append(
            "Observed precedence among valid orders: "
            + (", ".join(f"{before} before {after}" for before, after in report["required_precedence"]) or "none")
        )
    else:
        outcome = report["outcome"]
        lines.append(f"Order: {' -> '.join(report['order'])}")
        lines.append(f"Safe: {str(report['safe']).lower()}")
        lines.append(f"Outcome: {outcome['status']}")
        if outcome["status"] == "success":
            lines.append("Invariant violations: " + (", ".join(outcome["violations"]) or "none"))
        else:
            error = outcome["error"]
            lines.append(
                f"Failure: patch {error['patch']} operation {error['operation']} ({error['code']})"
            )
    lines.extend(
        [
            "Limitations: analyzes whole-patch reorderings only; this is not a Git merge engine, "
            "deployment verifier, or proof of arbitrary program correctness.",
            "",
        ]
    )
    return "\n".join(lines)


def _html(report: dict[str, Any]) -> str:
    esc = lambda value: html.escape(str(value), quote=True)
    rows = []
    for cluster in _clusters(report):
        outcome = cluster["outcome"]
        status = outcome["status"]
        details = (
            ", ".join(outcome.get("violations", []))
            if status == "success"
            else f"{outcome['error']['patch']}[{outcome['error']['operation']}]: {outcome['error']['code']}"
        )
        rows.append(
            "<tr><td>" + esc(cluster["id"]) + "</td><td>" + esc(cluster["count"])
            + "</td><td>" + esc(" → ".join(cluster["first_order"])) + "</td><td>"
            + esc(status) + "</td><td>" + esc(details or "none") + "</td></tr>"
        )
    caption = "Outcome clusters" if report["mode"] == "audit" else "Replay outcome"
    details = _json(report)
    witnesses = (
        report["witnesses"]
        if report["mode"] == "audit"
        else [{"order": report["order"], "outcome": report["outcome"]}]
    )
    witness_lines = [
        "<li>" + esc(" → ".join(item["order"])) + " (" + esc(item["outcome"]["status"]) + ")</li>"
        for item in witnesses
    ]
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>Patch Paradox report</title></head><body>"
        "<main><h1>Patch Paradox report</h1><p>Scenario: <code>" + esc(report["scenario"])
        + "</code>; mode: " + esc(report["mode"]) + ".</p><table><caption>" + esc(caption)
        + "</caption><thead><tr><th scope=\"col\">Cluster</th><th scope=\"col\">Count</th>"
        "<th scope=\"col\">First order</th><th scope=\"col\">Status</th>"
        "<th scope=\"col\">Details</th></tr></thead><tbody>" + "".join(rows)
        + "</tbody></table><section><h2>Witnesses</h2><ul>" + "".join(witness_lines)
        + "</ul></section><details><summary>Full JSON report</summary><pre>"
        + html.escape(details, quote=True)
        + "</pre></details></main></body></html>"
    )


def _dot_quote(value: Any) -> str:
    return json.dumps(str(value), ensure_ascii=True)


def _dot(report: dict[str, Any]) -> str:
    lines = [
        "// Pair sensitivity is base-specific; precedence is observed among valid orders.",
        "digraph patch_paradox {",
    ]
    if report["mode"] == "audit":
        for patch_id in report["patch_ids"]:
            lines.append(f"  {_dot_quote(patch_id)};")
        for before, after in report["required_precedence"]:
            lines.append(
                f"  {_dot_quote(before)} -> {_dot_quote(after)} "
                '[label="valid-order precedence"];'
            )
        for pair in report["pairs"]:
            if pair["order_sensitive"]:
                left, right = pair["ids"]
                lines.append(
                    f"  {_dot_quote(left)} -> {_dot_quote(right)} "
                    '[dir=none, label="order sensitive"];'
                )
    else:
        for patch_id in report["order"]:
            lines.append(f"  {_dot_quote(patch_id)};")
        for before, after in zip(report["order"], report["order"][1:]):
            lines.append(f"  {_dot_quote(before)} -> {_dot_quote(after)};")
    lines.append("}")
    return "\n".join(lines)


def render(report: dict[str, Any], format: str = "text") -> str:
    """Render a report deterministically without mutating it."""
    renderers = {
        "text": _text,
        "json": _json,
        "csv": _csv,
        "html": _html,
        "dot": _dot,
    }
    try:
        output = renderers[format](report)
    except KeyError as exc:
        raise ValueError(f"unsupported report format: {format}") from exc
    return output.rstrip("\n") + "\n"
