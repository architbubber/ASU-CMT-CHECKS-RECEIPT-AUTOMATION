"""Run rendering, CLI handoff, and workbook tests with simulated Codex JSON."""
import json
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from openpyxl import load_workbook

from create_checks_receipt_list import createReceiptList
from receipt_codex_vision import decode_receipt


def allocation(reference, amount, cost=None, revenue=None):
    return dict(reference=reference, amount=amount, cost_center=cost, revenue_cat=revenue,
                department_reporting=None, spend_category=None, page=1,
                evidence=" ".join(filter(None, (reference, amount, cost, revenue))))


def main(checks):
    cases = [
        ("CI-0142219*", "Dairy Management", "50308.00", [allocation("CI-0142219", "50308.00")]),
        ("GR45042*", "tgen", "60685.19", [allocation("GR45042", "60685.19", revenue="RC0122")]),
        ("VARIOUS Sandia*", "Sandia", "34737.10",
         [allocation("CI-0149635", "29007.97"), allocation("CI-0149810", "5729.13")]),
    ]
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory) / "022928" / "Checks"
        folder.mkdir(parents=True)
        results = {}
        for glob, payer, total, rows in cases:
            path = next(checks.glob(glob))
            shutil.copy2(path, folder / path.name)
            results[path.name] = dict(sponsor=payer, total=total, rows=rows, issue=None)

        calls = []

        def decoder(pdf):
            def runner(command, **kwargs):
                assert command[-1] == "-" and "--output-schema" in command
                paths = [Path(command[i + 1]) for i, option in enumerate(command) if option == "--image"]
                assert paths and all(p.read_bytes().startswith(b"\x89PNG") for p in paths)
                result = Path(command[command.index("-o") + 1])
                result.write_text(json.dumps(results[pdf.name]), encoding="utf-8")
                return SimpleNamespace(returncode=0)

            calls.append(pdf.name)
            return decode_receipt(pdf, runner=runner, cli="test-codex")

        output, rows, review = createReceiptList(folder, visionDecoder=decoder)
        assert output.name == "Checks_022928 Receipt List.xlsx"
        assert (rows, review, len(calls)) == (4, 1, 3)
        with output.open("rb") as stream:
            workbook = load_workbook(stream)
            assert workbook.active["B3"].value is None
            assert workbook.active["F3"].value == "RC0122"
            assert round(sum(workbook.active[f"J{row}"].value for row in range(2, 6)), 2) == 145730.29
        bad = next(value for name, value in results.items() if name.startswith("VARIOUS"))
        bad["rows"][0]["amount"] = "1.00"
        sas = next(checks.glob("GR42770*.pdf"))
        shutil.copy2(sas, folder / sas.name)
        results[sas.name] = dict(sponsor=None, total=None, rows=[], issue="Incomplete allocation")
        calls.clear()
        _, rows, review = createReceiptList(folder, overwrite=True, visionDecoder=decoder)
        assert (rows, review, len(calls)) == (2, 3, 4)
        assert calls.index(sas.name) < next(i for i, n in enumerate(calls) if n.startswith("GR45042"))
        workbook = load_workbook(output)
        assert workbook.active["H2"].value == workbook.active["H3"].value == 739000
        assert workbook.active["J5"].value == "=SUM(J2:J3)"
        issues = {row[0]: row[3] for row in list(workbook["Manual Review"].values)[1:]}
        assert "Not included in receipt total" in issues[sas.name]
        assert any("do not add up" in issue for issue in issues.values())
        workbook.close()

        def offline(_pdf):
            raise OSError("Codex unavailable")

        _, rows, review = createReceiptList(folder, overwrite=True, visionDecoder=offline)
        assert (rows, review) == (0, 4)
        workbook = load_workbook(output)
        assert workbook.active["J3"].value == 0 and workbook["Manual Review"].max_row == 5
        workbook.close()
    print("Pass: valid checks, SASM failure, bad split, later-check continuation, offline output, and Deposit ID.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
