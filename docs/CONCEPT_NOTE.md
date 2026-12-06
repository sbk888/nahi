# HighwayGuard AI - Concept Note
NHAI Innovation Hackathon 8.0 | Proof-of-concept project: NH-753B
(GJ/MH Border - Sagbara - Dediapada - Netrang, Design Ch. 116+670 to 172+900)

## 1. Problem
DPR review is largely manual and sample-based. Inconsistencies between
schedules, drawings, design data and estimates often surface only at execution.

## 2. Proposed solution
A reviewer's assistant that re-derives every checkable number in the DPR set and
reports disagreements with their evidence. It is deliberately not a
general-purpose chatbot: each result comes from a named rule, can be re-run, and
points to a document, page, extracted value and expected value. The dashboard
shows the cited source page next to each finding.

## 3. Methodology
1. **Extract** page text from each PDF (PyMuPDF), keeping page numbers; read
   the Excel workbooks (openpyxl, including formulas) and the KMZ directly.
2. **Parse** tables from the flattened token stream, independent of line layout.
3. **Apply rules** in four families:
   - *Arithmetic*: totals vs rows, row length vs chainage difference, counts
     stated vs items listed, quantity x rate.
   - *Cross-document*: TCS schedule vs drawings; Schedule B vs the TCS schedule;
     estimate vs Schedules B and C; curve report vs Schedule D; alignment vs
     Schedule A.
   - *Formula integrity*: estimate labels vs the formulas behind them; broken
     references.
   - *Completeness*: required tables that are empty.
4. **Report** each finding with severity (Critical / Major / Minor / Advisory),
   rule id, source documents and pages, extracted values, expected value,
   clause reference and recommended action. Passed checks are recorded too.
5. **Review**: every finding is marked Pending Human Review.

## 4. Technology
Python, PyMuPDF, openpyxl, pandas, regular-expression table parsers, Streamlit,
JSON outputs. No external service is needed; the rules run offline.

## 5. Result on the sample DPR (NH-753B)
- 126 TCS sections extracted, contiguous from 116+670 to 172+900 (56,230 m).
- 33 rule checks recorded: 23 pass, 10 produce findings, 0 skipped.
- 53 observations: 27 Major, 16 Minor, 10 Advisory (none Critical).
- A chainage check that raised 100 alerts was corrected to recognise the 20 m
  label grid; all 252 schedule endpoints are accounted for.

## 6. Intended use
A first-pass screen before Appraisal Committee review, giving the officer a
prioritised, evidence-linked list to confirm or dismiss.

## 7. Further development
Pavement design vs TCS crust; traffic survey vs lane configuration and toll
plaza; DPR report vs schedules; OCR for scanned pages; a clause library so each
rule cites an exact IRC / MoRTH clause; configurable table parsers for reuse
across projects.
