"""Release check: compare a test run with the original Dec 8 benchmark.

Usage: python verify_receipt_benchmark.py BENCHMARK.xlsx GENERATED.xlsx
The benchmark is comparison-only. It is not an input to the generator.
"""
import argparse
import hashlib
from collections import Counter
from copy import copy
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook


BENCHMARK_SHA256 = "73bf78a141d244a4e9292a37b8fddeb0a351dadca16f2226fc7f4d3d40351a15"


def receipts(sheet):
    rows = {}
    for cells in sheet.iter_rows(min_row=2, max_col=11):
        if not isinstance(cells[0].value, str) or cells[9].value is None:
            continue
        key = (cells[0].value.rstrip(), Decimal(str(cells[9].value)).quantize(Decimal(".01")))
        if key in rows:
            raise ValueError(f"Duplicate receipt identity at row {cells[0].row}")
        rows[key] = cells
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", type=Path)
    parser.add_argument("generated", type=Path)
    args = parser.parse_args()
    if hashlib.sha256(args.benchmark.read_bytes()).hexdigest() != BENCHMARK_SHA256:
        parser.error("Use the unchanged 12/08/2026 benchmark workbook.")
    target_book, actual_book = (load_workbook(p) for p in (args.benchmark, args.generated))
    target, actual = (book["Sheet1"] for book in (target_book, actual_book))
    expected, produced = receipts(target), receipts(actual)
    print(f"Receipts: {len(expected)} expected, {len(produced)} generated")
    print("Totals:", *(sum(key[1] for key in rows) for rows in (expected, produced)))
    print("Missing receipt identities:", expected.keys() - produced.keys())
    print("Extra receipt identities:", produced.keys() - expected.keys())
    moved = sum(expected[k][0].row != produced[k][0].row for k in expected.keys() & produced.keys())
    print(f"Receipts in a different row: {moved}")
    differences = Counter()
    for key, cells in expected.items():
        if key not in produced:
            continue
        for wanted, got in zip(cells, produced[key]):
            if wanted.value != got.value or wanted.data_type != got.data_type:
                differences[wanted.column_letter] += 1
                if wanted.column_letter in {"B", "F", "G"}:
                    print(f"{wanted.coordinate}: expected {wanted.value!r}, got {got.value!r}")
    print("Different receipt values/types by column:", dict(sorted(differences.items())))
    styles = Counter()
    for row in target.iter_rows(max_col=12):
        for wanted in row:
            got = actual[wanted.coordinate]
            for field in ("font", "alignment", "border", "fill", "number_format", "protection"):
                if copy(getattr(wanted, field)) != copy(getattr(got, field)):
                    styles[field] += 1
    print("Different cell style properties:", dict(styles))
    settings = {
        "tabs": target_book.sheetnames == actual_book.sheetnames,
        "headers": [c.value for c in target[1]] == [c.value for c in actual[1]],
        "widths": [(d.min, d.max, d.width) for d in target.column_dimensions.values()]
        == [(d.min, d.max, d.width) for d in actual.column_dimensions.values()],
        "freeze panes": target.freeze_panes == actual.freeze_panes,
        "print setup": target.page_setup == actual.page_setup,
        "validation": target.data_validations == actual.data_validations,
        "total cell": target["J42"].value == actual["J42"].value,
    }
    print("Layout differences:", [k for k, matches in settings.items() if not matches])
    exact = expected.keys() == produced.keys() and not moved and not differences and not styles and all(settings.values())
    print("Benchmark:", "PASS" if exact else "NOT AN EXACT MATCH")
    return 0 if exact else 1


if __name__ == "__main__":
    raise SystemExit(main())
