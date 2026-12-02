"""Command-line entry point."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from .config import ScenarioError, load_scenario
from .reports import render
from .search import audit, replay


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="patch-paradox",
        description="Offline auditor for order-sensitive JSON Patch batches.",
    )
    parser.add_argument("--version", action="version", version="patch-paradox 0.1.0")
    commands = parser.add_subparsers(dest="command", required=True)
    audit_parser = commands.add_parser("audit", help="enumerate legal patch orders")
    audit_parser.add_argument("scenario")
    audit_parser.add_argument("--format", choices=("text", "json", "csv", "html", "dot"), default="text")
    replay_parser = commands.add_parser("replay", help="replay an explicit patch order")
    replay_parser.add_argument("scenario")
    replay_parser.add_argument("--order", required=True, help="comma-separated patch IDs")
    replay_parser.add_argument("--format", choices=("text", "json", "csv", "html", "dot"), default="text")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code)
    try:
        scenario = load_scenario(args.scenario)
        if args.command == "audit":
            report = audit(scenario)
            status = 0 if report["safe"] else 1
        else:
            order = args.order.split(",")
            report = replay(scenario, order)
            status = 0 if report["safe"] else 1
        output = render(report, args.format).encode("utf-8")
    except (ScenarioError, ValueError) as exc:
        print(f"patch-paradox: {exc}", file=sys.stderr)
        return 2
    try:
        sys.stdout.buffer.write(output)
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        return 2
    return status
