"""Windows launcher UI. Receipt generation is handled by the unchanged processor."""

import json
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from create_checks_receipt_list import createReceiptList, defaultOutput
from receipt_codex_vision import print_model_status


SETTINGS = Path(os.environ.get("CMT_SETTINGS_PATH") or Path(__file__).resolve().with_name("checks_receipt_list_settings.json"))


def previousDirectory():
    try:
        directory = Path(json.loads(SETTINGS.read_text(encoding="utf-8"))["save_directory"])
        return directory if directory.is_absolute() and directory.is_dir() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def chooseOutput(root, proposed):
    previous = previousDirectory()
    if previous is not None:
        destination = previous / proposed.name
        usePrevious = messagebox.askyesnocancel(
            "Choose save location",
            f"Use the previous save folder?\n\n{destination}\n\n"
            "Yes: use this path.\nNo: open Save As to choose another location.\n"
            "Cancel: stop without saving.",
            parent=root,
        )
        if usePrevious is None:
            return None
        if usePrevious:
            return destination
    elif not messagebox.askokcancel(
        "Choose save location",
        "Save As will open next. It defaults to the folder beside Checks. "
        "You can keep that location or choose a different one.",
        parent=root,
    ):
        return None
    selected = filedialog.asksaveasfilename(
        parent=root,
        title="Save Checks Receipt List",
        initialdir=str(proposed.parent),
        initialfile=proposed.name,
        defaultextension=".xlsx",
        filetypes=[("Excel Workbook", "*.xlsx")],
    )
    return Path(selected) if selected else None


def run(root):
    if not messagebox.askokcancel(
        "Create Checks Receipt List",
        "A folder picker will open next. Select the Checks folder inside the "
        "dated batch folder (for example, 120826\\Checks). Page images for every "
        "check will be sent to Codex for interpretation. "
        "Continue only if your organization permits this.",
        parent=root,
    ):
        return
    selected = filedialog.askdirectory(parent=root, title="Select the Checks folder", mustexist=True)
    if not selected:
        return
    output = chooseOutput(root, defaultOutput(selected))
    if output is None:
        return
    overwrite = output.exists()
    if overwrite and not messagebox.askyesno(
        "Replace existing workbook?",
        f"Replace this workbook, including any manual edits?\n\n{output}",
        parent=root,
    ):
        return
    saved, ready, review = createReceiptList(selected, output, overwrite=overwrite)
    notice = ""
    try:
        SETTINGS.write_text(
            json.dumps({"save_directory": str(saved.parent.resolve())}), encoding="utf-8"
        )
    except OSError:
        notice = "\n\nThe workbook was saved, but the save location could not be remembered."
    show_result = messagebox.showwarning if review else messagebox.showinfo
    show_result(
        "Receipt List saved — review required" if review else "Receipt List created",
        f"Saved to:\n{saved}\n\nReceipt rows written: {ready}\nManual Review entries: {review}\n\n"
        + ("Unverified checks may be excluded from the receipt total. Review the Manual Review tab before submission."
           if review else "No items flagged for manual review.")
        + notice,
        parent=root,
    )


def main():
    print_model_status()
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    root.update()
    try:
        run(root)
    except (OSError, ValueError) as error:
        messagebox.showerror("Could not create Receipt List", str(error), parent=root)
        return 1
    finally:
        root.destroy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
