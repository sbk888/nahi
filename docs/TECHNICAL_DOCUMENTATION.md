# HighwayGuard AI - Technical Documentation

## 1. Architecture
```
data/raw/*.pdf --extractor--> data/processed/*.json (pages[{page_number,text}])
data/raw/*.xlsx, *.kmz  ------------------------------------------+
   +--> tcs_validator ---------------> tcs_sections.json, tcs_findings.json
   +--> drawing_reference_inspector -> drawing_references.json
   +--> cross_document_validator ----> cross_document_findings.json
   +--> plan_profile_validator + chainage scripts -> plan_profile_findings.json ...
   +--> schedule_consistency_validator -> schedule_consistency_findings.json
   +--> schedule_b_validator ---------> schedule_b_findings.json
   +--> alignment_validator ----------> alignment_findings.json
   +--> curve_report_validator -------> curve_findings.json
   +--> estimate_validator -----------> estimate_findings.json
                    |
               validator.py -> engineering_observations.json
                    |
            report_generator.py -> reports/*.md, *.json
                    |
               app/app.py (Streamlit, with source-page viewer)
```
`src/run_pipeline.py` runs the steps in order and removes stale outputs first.

## 2. Validation logic
Tables are parsed from whitespace-flattened page text with regular expressions.
Each rule records PASS / FAIL / SKIPPED in `checks_run`; SKIPPED means a table
could not be parsed and is never reported as a pass. Reference values (minimum
radius, minimum K) are read from the workbook's own tables; no engineering
constant is assumed.

| Rule | Check |
|---|---|
| SD-01..03, SC-01..05, SA-01..09, XD-01 | Schedules A, C, D: totals, counts, dates, single governing manual, clearances, facility locations, toll-plaza service road, empty Appendix A-IV |
| TD-01..05 | TCS schedule vs TCS drawings: rows, totals, road width and sides |
| SB-01, SB-06 | Every Schedule B row citing a TCS must match the TCS schedule range; stated length vs chainage difference |
| SB-02..05 | TCS road sections present in Schedule B; separator total; underpass locations vs TCS |
| AL-01..05 | KMZ stations, end chainage, Schedule A coordinates, station spacing, total length |
| CV-01..06 | Curve report: minimum radius, K values, design speed vs Schedule D, label of K column, curve signs |
| CE-01..04 | Recap: formula base vs label, total labels vs formulas, escalation period, blank lines, numbering |
| CE-06 | Abstract sheets: quantity x rate = amount |
| CE-07 | Estimate quantities vs Schedule C |
| CE-08 | Estimate bridges vs Schedule B (chainage, span arrangement) |
| CE-09 | #REF! / #N/A errors, split into sheets that feed the recap and others |
| PP | Plan & Profile endpoints: exact, within 1 m, or between labels on the same sheet |

## 3. Observation schema
`observation_id, category, severity, title, description, evidence{source_file,
pages, rule_id, extracted_values, expected, reference}, recommended_action,
status`. `pages` is a list for single-document findings and a
`{document: [pages]}` map for cross-document findings.

## 4. Performance and accuracy assessment
Test set: the NH-753B sample DPR. The whole pipeline without PDF re-extraction
takes about 15 seconds (the cost estimate workbook takes most of it).

| Measure | Result |
|---|---|
| TCS sections extracted | 126 of 126 (total 56,230 m) |
| Rule checks recorded | 33: 23 pass, 10 with findings, 0 skipped |
| Observations | 53 (27 Major, 16 Minor, 10 Advisory) |
| Plan & Profile endpoints accounted for | 252 of 252 |
| False positives found and removed during development | 3 classes (100 chainage alerts; column-numbering rows read as data; "5th km stone" matched as km stone) |
| Findings whose figures were re-derived from the source | Schedules A, C, D, TCS; Schedule B (4 checked on the page text); estimate recap formulas and error cells inspected directly |
| Findings visually confirmed on the PDF page | 1 (empty Appendix A-IV) |
| Findings reviewed by a highway engineer | **0 - to be completed** |

Precision and recall against expert review have not been measured. Complete the
last row after an officer reviews the list, and do not quote an accuracy figure
before then.

## 5. Limitations
- Text layer only. Scanned pages need OCR (not implemented). Drawing geometry is
  not read, only text on the drawing.
- Table parsers target this DPR's layout; other templates may give SKIPPED
  checks and need parser configuration.
- Severity is assigned by rule, not by engineering judgement.
- Clause references cite the DPR documents (e.g. Schedule D cl. 2(a)); exact
  IRC / MoRTH clause numbers are not yet cited.
- The KMZ station points may be label positions; AL-04 is advisory for that reason.
- Quantity comparisons depend on matching item descriptions; units are not
  converted. Items that cannot be matched are skipped, not passed.
- Not covered: pavement design report, traffic survey, DPR main report, road
  furniture drawing, PPT.

## 6. Potential for further development
Priority: pavement crust vs TCS; traffic survey vs lanes and toll plaza; DPR
report vs schedules; clause library; OCR; configurable parsers.
