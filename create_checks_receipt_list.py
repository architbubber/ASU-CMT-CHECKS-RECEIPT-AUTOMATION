#!/usr/bin/env python3
"""Create the working Checks Receipt List from Codex-decoded check images.

Install: python -m pip install openpyxl pypdfium2 Pillow
Run:     python create_checks_receipt_list.py
"""

import os
import re
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path


HEADERS = (
    "Sponsor", "Cost Center", "Program ID", "Grant ID", "Spend Cat",
    "Revenue Cat", "Dept Reporting", "Deposit ID", "Payment Type", None, None,
)
DEPOSIT_ID = 739000
# Fixed Dept Reporting codes requested for the benchmarked references.
# Other references are blank; do not infer this column from nearby rows.
DEPT_REPORTING_BY_REFERENCE = {"GR39081": "D0941", "GR42770": "D8258"}
CODING_TOKEN = re.compile(r"(?<!\w)(CC|RC)[ \t]*([0-9]{4})(?!\w)", re.IGNORECASE)
ACCOUNTING_REFERENCE = re.compile(r"(?<!\w)(?:GR|PG)[ \t]*([0-9]+)(?!\w)", re.IGNORECASE)
ACCOUNTING_FORMAT = r'_(* #,##0.00_);_(* \(#,##0.00\);_(* "-"??_);_(@_)'

# Add team-approved abbreviations here. Known abbreviations retain their casing.
SPONSOR_NAMES = {
    "city of phoenix": "CityofPhx",
    "university of texas": "UofTexas",
    "university of colorado": "UofCol",
    "university of michigan": "UofM",
    "university of utah": "UofUtah",
    "indiana university": "IU",
    "nm state univ": "NMSU",
    "virtici llc": "Virtici",
    "cleverland clinic": "ClevelandClin",
    "cleveland clinic": "ClevelandClin",
    "state of az": "StateOfAZ",
    "harvard university": "Harvard",
    "fort william henry": "FWH",
    "student support graduate": "SSGrad",
    "mt. cuba astronomical foundation": "MTCuba AF",
    "children's hospital los angeles": "CHLA",
    "dairy management": "Dairy Man.",
    "uc santa cruz": "UCSC",
    "university of california santa cruz": "UCSC",
    "university of missouri": "UofMiss",
    "new mexico state university": "NMSU",
    "university of minnesota": "UofMinn",
    "university of florida": "UofFL",
    "university of arkansas": "UofArk",
    "university of washington": "UofWash",
    "state of montana": "StMontana",
    "town of miami": "TownOfMiami",
    "coachella water": "CoachellaW",
    "city of tempe": "Tempe",
    "peabody western coal company": "Peabody WCC",
    "the center for construction": "CPWR",
    "rogers corporation": "Rogers Corp",
    "aist foundation": "AIST",
    "sandia national laboratories": "Sandia",
}
RECEIPT_SPONSOR_NAMES = {("CI-0150747", "uofcol"): "UofC", ("CI-0151306", "uoffl"): "UF"}


def abbreviateSponsor(name):
    name = " ".join(name.split())
    key = name.replace("’", "'").casefold()
    if key in SPONSOR_NAMES:
        return SPONSOR_NAMES[key]
    if len(name) <= 13:
        return name
    words = re.findall(r"[^\W_]+", name, re.UNICODE)
    if key.startswith("university of ") and len(words) >= 3:
        place = words[2:]
        return "Uof" + "".join(word[:1].upper() + word[1:] for word in place)[:10]
    significant = [word for word in words if word.casefold() not in
                   {"the", "of", "and", "for", "inc", "llc", "ltd", "corp", "corporation", "company"}]
    if len(significant) >= 2:
        suffix = "".join(word[0].upper() for word in significant[1:])[:5]
        return f"{significant[0][:12-len(suffix)]} {suffix}"
    return (significant[0] if significant else name)[:13]

TITLE = re.compile(
    r"^(?:[0-9]+_)?(?P<ref>CI-[0-9]+|GR[0-9]+|PG[0-9]+|VARIOUS)"
    r"\s+(?P<sponsor>\S(?:.*?\S)?)\s+"
    r"\$(?P<amount>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?)"
    r"(?:_[0-9]+)?\s*$",
    re.IGNORECASE,
)
INVOICE_LINE = re.compile(
    r"\s*Customer\s+Invoice\s*:\s*(CI-[0-9]+)\s+"
    r"\$\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)\.[0-9]{2})\s*",
    re.IGNORECASE,
)
ALLOCATION_HINT = re.compile(
    r"customer\s+invoice|\$|(?<!\w)(?:CI-[0-9]+|GR[0-9]+|PG[0-9]+)", re.IGNORECASE
)


def defaultOutput(checksFolder):
    parent = Path(checksFolder).parent
    token = parent.name
    try:
        if not re.fullmatch(r"[0-9]{6}", token):
            raise ValueError
        datetime.strptime(token, "%m%d%y")
    except ValueError:
        raise ValueError(
            f'The parent folder "{token}" must be a valid MMDDYY date, '
            'for example 120826. Select the Checks folder inside that dated folder.'
        ) from None
    return parent / f"Checks_{token} Receipt List.xlsx"


def parseTitle(stem):
    match = TITLE.fullmatch(stem)
    if not match:
        return None
    reference = match["ref"].upper()
    original = match["sponsor"]
    sponsor = abbreviateSponsor(original)
    amount = Decimal(match["amount"].replace(",", ""))
    return reference, sponsor, amount


def appendTextSafe(sheet, values):
    sheet.append(values)
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = "s"


def validateReceipt(result, expected):
    def money(value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}\.[0-9]{2}", value):
            raise ValueError("Missing or invalid amount")
        return Decimal(value)

    payer = result["sponsor"]
    if result["issue"] is not None or not result["rows"] or not isinstance(payer, str) or not payer.strip():
        raise ValueError("Codex could not identify a complete allocation")
    total = money(result["total"])
    if expected and total != expected[2]:
        raise ValueError("Amount read from check differs from filename")
    if expected and expected[0] != "VARIOUS":
        if len(result["rows"]) != 1 or result["rows"][0]["reference"] != expected[0]:
            raise ValueError("Allocation read from check differs from filename")
    if expected and expected[0] == "VARIOUS" and len(result["rows"]) < 2:
        raise ValueError("Split check needs at least two allocations")
    rows, seen = [], set()
    for row in result["rows"]:
        reference, amount = row["reference"], money(row["amount"])
        evidence = row["evidence"]
        if not isinstance(reference, str) or not re.fullmatch(r"(?:CI-|GR|PG)[0-9]+", reference):
            raise ValueError("Invalid allocation reference")
        if (amount <= 0 or reference in seen or not isinstance(evidence, str) or len(evidence) > 300
                or not re.search(r"(?<!\w)" + re.escape(reference) + r"(?!\w)", evidence, re.I)):
            raise ValueError("Allocation is repeated, nonpositive, or lacks evidence")
        seen.add(reference)
        codes = []
        for field, prefix in (("cost_center", "CC"), ("revenue_cat", "RC"),
                              ("department_reporting", "D"), ("spend_category", "SC")):
            value = row[field]
            if value is not None and (
                reference.startswith("CI-") or not isinstance(value, str)
                or not re.fullmatch(prefix + r"[0-9]{4}", value)
                or not re.search(r"(?<!\w)" + prefix + r"\s*" + value[-4:] + r"(?!\w)", evidence, re.I)
            ):
                raise ValueError("Invalid or unsupported accounting code")
            codes.append(value)
        rows.append((reference, amount, *codes))
    if sum(row[1] for row in rows) != total:
        raise ValueError("Allocations do not add up to the check total")
    return abbreviateSponsor(payer), rows


def appendReceipt(sheet, reference, sponsor, amount, costCenter=None, revenueCat=None,
                  department=None, spend=None):
    invoice = reference.startswith("CI-")
    sponsor = RECEIPT_SPONSOR_NAMES.get((reference, sponsor.casefold()), sponsor)
    appendTextSafe(sheet, (
        f"{reference} - {sponsor}", costCenter,
        reference if reference.startswith("PG") else None,
        reference if reference.startswith("GR") else None,
        spend, revenueCat, DEPT_REPORTING_BY_REFERENCE.get(reference, department), DEPOSIT_ID,
        "CHECK" if invoice else "CHECK - DD",
        amount, reference if invoice else None,
    ))


def createReceiptList(checksFolder, outputPath=None, overwrite=False, *, visionDecoder=None):
    from openpyxl import Workbook
    from openpyxl.styles import Border, Font, Side
    from openpyxl.utils import get_column_letter

    folder = Path(checksFolder)
    suggested = defaultOutput(folder)
    output = Path(outputPath) if outputPath is not None else suggested
    if output.suffix.lower() != ".xlsx":
        raise ValueError("The output filename must end in .xlsx.")
    if output.exists() and not overwrite:
        raise FileExistsError(f"{output} already exists. Choose another filename or confirm replacement.")

    files = sorted(
        (path for path in folder.iterdir() if path.suffix.lower() == ".pdf" and path.is_file()),
        key=lambda path: (path.name.casefold(), path.name),
    )
    workbook = Workbook()
    checks = workbook.active
    checks.title = "Sheet1"
    appendTextSafe(checks, HEADERS)
    checks.freeze_panes = "A2"
    checks.sheet_format.defaultColWidth = 9.140625
    bodyFont = Font(name="Calibri", size=11)
    headerFont = Font(name="Calibri", size=11, bold=True)
    edge = Side(style="thin")
    for cell in checks[1]:
        cell.font = headerFont
        cell.border = Border(left=edge, right=edge, top=edge,
                             bottom=None if cell.column in (8, 9) else edge)
    checks["J1"].number_format = "0.00"
    for column, width in {
        "A": 68.42578125, "B": 15.42578125, "E": 13.140625,
        "F": 16.42578125, "G": 18.85546875, "H": 14.7109375,
        "I": 18.28515625, "J": 20.42578125, "K": 14.42578125, "L": 11.5703125,
    }.items():
        checks.column_dimensions[column].width = width
    checks.column_dimensions["B"].min = 2
    checks.column_dimensions["B"].max = 4
    review = workbook.create_sheet("Manual Review")
    appendTextSafe(review, ("PDF File", "Customer/Sponsor", "Total Check Amount", "Reason"))
    setup_issue = None
    if not files:
        appendTextSafe(review, (None, None, None, "No check PDFs were found in the selected folder."))
    elif visionDecoder is None:
        try:
            from functools import partial
            from receipt_codex_vision import codex_executable, decode_receipt
            visionDecoder = partial(decode_receipt, cli=codex_executable())
        except (OSError, ImportError, ValueError) as error:
            setup_issue = str(error)
    for index, pdf in enumerate(files, 1):
        print(f"Reading check packet {index}/{len(files)} with Codex...", flush=True)
        expected = parseTitle(pdf.stem)
        try:
            if setup_issue is not None:
                raise ValueError(setup_issue)
            sponsor, rows = validateReceipt(visionDecoder(pdf), expected)
        except Exception as error:
            # Isolate an unreadable or unreconciled packet, including malformed
            # decoder responses. Never post guesses or include them in the total.
            reason = "Not included in receipt total: " + (str(error) or type(error).__name__)
            if expected:
                reason += " (Sponsor and amount shown are from the filename only.)"
            appendTextSafe(review, (pdf.name, expected[1] if expected else None,
                                    expected[2] if expected else None, reason))
            print(f"  Manual review: {pdf.name}", flush=True)
            continue
        for reference, amount, cost, revenue, department, spend in rows:
            if not reference.startswith("CI-") and (cost is None or revenue is None):
                missing = ", ".join(name for name, value in
                                    (("Cost Center", cost), ("Revenue Category", revenue)) if value is None)
                appendTextSafe(review, (pdf.name, sponsor, amount, f"{reference}: {missing} not verified."))
            appendReceipt(checks, reference, sponsor, amount, cost, revenue, department, spend)

    lastReceipt = checks.max_row
    for row in checks.iter_rows(min_row=2, max_row=lastReceipt, max_col=len(HEADERS)) if lastReceipt >= 2 else ():
        for cell in row:
            cell.font = bodyFont
        row[9].number_format = ACCOUNTING_FORMAT
    total = checks.cell(lastReceipt + 2, 10, f"=SUM(J2:J{lastReceipt})" if lastReceipt >= 2 else 0)
    total.number_format = ACCOUNTING_FORMAT
    total.font = bodyFont

    review.freeze_panes = "A2"
    for cell in review[1]:
        cell.font = Font(bold=True)
    for index, width in enumerate((75, 38, 22, 58), start=1):
        review.column_dimensions[get_column_letter(index)].width = width
    for row in range(2, review.max_row + 1):
        review.cell(row, 3).number_format = "#,##0.00"

    reviewCount = review.max_row - 1
    if not reviewCount:
        workbook.remove(review)

    # Finish writing a temporary workbook before publishing the output.
    with tempfile.TemporaryDirectory(prefix=".receipt-list-", dir=output.parent) as tempDir:
        staged = Path(tempDir) /  "receipt_list.xlsx"
        workbook.save(staged)
        if overwrite:
            os.replace(staged, output)
        else:
            # Exclusive create prevents a concurrent run from being overwritten.
            import shutil
            with staged.open("rb") as source, output.open("xb") as destination:
                try:
                    shutil.copyfileobj(source, destination)
                except OSError:
                    destination.close()
                    output.unlink()
                    raise
    return output, lastReceipt - 1, reviewCount


def main():
    from launch_checks_receipt_list import main as launch
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
