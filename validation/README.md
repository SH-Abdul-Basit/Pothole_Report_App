# Officer validation pack

A print-ready A4 pack for testing the evidence annex with people who actually
process road complaints. This is the gate from `SPEC.md` §10 step 2 — do not
start the capture app until it passes.

## Build

```bash
cd /home/y2ksurviver/Project/Street_Repair_App
.venv/bin/python validation/build.py
```

Output:
- `validation/out/validation-kit.pdf` — 4-page pack for official readers
- `validation/out/citizen-sheet.pdf` — 1-page sheet for a citizen reader

## Print

- `annex/out/annex-demo.pdf` — double-sided, one copy per reader (2 pages).
- `validation/out/validation-kit.pdf` — single-sided (4 pages), print the
  scoring sheet page 3 three times if you want separate sheets per reader.
- `validation/out/citizen-sheet.pdf` — one page, for the interview where the
  third reader is a member of the public. Hand over the annex, keep the sheet,
  read the framing box aloud, then ask the five citizen questions.

## Run it

1. Print the annex and hand it over with the framing line on page 1.
2. Stay quiet for 3–5 minutes while they read.
3. Ask the five questions on page 2, in order.
4. Fill one scoring sheet per reader.
5. Fill the synthesis page and apply the gate.

**Gate:** build the app only if at least 2 of 3 readers accept or would act on
the annex. If two or more reject it on credibility, revise the document first.
A citizen sheet counts toward the same gate on “would use or act”.

## Who counts as a reader

At least two people who receive or process complaints: ward engineer,
complaint-desk clerk, cantonment/DHA works officer. The third can be an NGO or
local journalist.

## What not to do

- Do not explain or defend a number during the interview.
- Do not ask leading questions ("wouldn't this help?").
- Do not pitch the vision model; the annex is the thing under test.
