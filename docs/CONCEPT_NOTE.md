# HighwayGuard AI - Concept Note
NHAI Innovation Hackathon 8.0 | Proof-of-concept project: NH-753B
(GJ/MH Border - Sagbara - Dediapada - Netrang, Design Ch. 116+670 to 172+900)

## 1. Problem
DPR review is largely manual and sample-based. Inconsistencies between
schedules, drawings and estimates often surface only at execution.

## 2. Proposed solution
A reviewer's assistant that re-derives every checkable number in the DPR set and
reports disagreements with their evidence. It is deliberately not a
general-purpose chatbot: each result comes from a named rule, can be re-run, and
points to a document, page, extracted value and expected value.

## 3. Methodology
1. **Extract** page text from each PDF (PyMuPDF), keeping page numbers.
2. **Parse** tables from the flattened token stream. Parsing does not depend on
   how the PDF breaks lines.
3. **Apply rules** in three families:
   - *Arithmetic*: totals vs rows, row length vs chainage difference, stated
     counts vs listed items.
   - *Cross-document*: TCS schedule vs TCS drawing tables; facility locations vs
     the cross section at that chainage; the same circular or standard cited
     consistently; clearance statements vs land use.
   - *Completeness*: required tables that are empty.
4. **Report** each finding with severity (Critical / Major / Minor / Advisory),
   rule id, source documents and pages, extracted values, expected value,
   clause reference and recommended action. Checks that pass are recorded too.
5. **Review**: every finding is marked Pending Human Review.

## 4. Technology
Python, PyMuPDF, regular-expression table parsers, pandas, Streamlit, JSON
outputs. No external service is needed; the rules run offline.

## 5. Result on the sample DPR (NH-753B)
- 126 TCS sections extracted; contiguous from 116+670 to 172+900 (56,230 m).
- 17 observations (9 Major, 8 Minor) and 11 passed checks across Schedules A, C,
  D and the TCS schedule and drawings.
- A chainage check that raised 100 alerts was corrected to recognise the 20 m
  label grid on Plan & Profile sheets. All 252 schedule endpoints are now
  accounted for (152 exact, 4 within 1 m, 96 between printed labels).

## 6. Intended use
A first-pass screen before Appraisal Committee review, giving the officer a
prioritised, evidence-linked list to confirm or dismiss.

## 7. Further development
Schedule B, cost estimate / BOQ, pavement design and traffic survey
cross-checks; curve reports against signage and design speed; OCR for scanned
pages; a clause library so each rule cites an exact IRC / MoRTH clause;
configurable table parsers for reuse across projects.
