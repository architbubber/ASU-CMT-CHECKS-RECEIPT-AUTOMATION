WINDOWS CHECKS RECEIPT LIST — CODEX IMAGE READER

Extract the ZIP. Install Python with Tkinter and the native Codex CLI, then
sign in with "codex login". Double-click run_checks_receipt_list.bat. The
launcher creates its local Python environment and installs dependencies.
Select the Checks folder inside a valid MMDDYY dated folder and choose the
output location. Keep the terminal open for progress. Process check images
only if your organization permits sending them to the configured Codex service.

Python renders all pages with annotations visible. It does not parse check
PDF text or run OCR. Codex reads each packet and returns schema-checked JSON:
payer, total, allocated reference and amount, optional accounting codes,
source page and evidence. Python validates and builds the workbook. The
filename can independently cross-check the amount and reference. An unreadable
or unreconciled packet is listed on Manual Review and excluded from the
receipt total. Other checks continue. If Codex is unavailable for the whole
batch, the workbook still saves with its Manual Review entries and no verified
receipts. Missing optional coding stays blank and is flagged for review.
Review all flagged entries before submission. Deposit ID 739000 and existing
department defaults are unchanged. The benchmark is not shipped or read by
the generator.

Tested locally on actual packets using simulated Codex responses, including
the reported SASM error, a mismatched split, and Codex being unavailable.
No authenticated live Codex or native Windows run was verified.
