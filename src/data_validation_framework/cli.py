"""Command-line interface for the Enterprise Data Validation Framework."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from data_validation_framework.gui_app import (
    generate_report,
    load_json,
    save_report_to_html,
    STATUS_PASSED,
    STATUS_FAILED,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate JSON/JSONL records against a JSON Schema and generate an HTML report."
    )
    parser.add_argument("--schema", required=True, help="Path to JSON Schema file")
    parser.add_argument("--data", required=True, help="Path to JSON or JSONL data file")
    parser.add_argument("--output", required=True, help="Path to output HTML report")
    parser.add_argument(
        "--summary-json",
        help="Optional path to write validation summary as JSON",
    )
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Exit with code 1 when any record fails validation",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    schema = load_json(args.schema, is_schema=True)
    if schema is None:
        print(f"Failed to load schema: {args.schema}", file=sys.stderr)
        return 2

    data = load_json(args.data)
    if data is None:
        print(f"Failed to load data: {args.data}", file=sys.stderr)
        return 2

    if isinstance(data, dict):
        records = [data]
    elif isinstance(data, list):
        records = data
    else:
        print("Data must be a JSON object or list of objects", file=sys.stderr)
        return 2

    report, summary = generate_report(records, schema)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not save_report_to_html(report, summary, str(output_path)):
        print(f"Failed to save report: {output_path}", file=sys.stderr)
        return 2

    if args.summary_json:
        summary_path = Path(args.summary_json)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("Validation complete")
    print(json.dumps(summary, indent=2))

    if args.fail_on_error and summary.get("records_failed", 0) > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
