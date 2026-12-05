# HighwayGuard AI - Technical Documentation

## 1. Architecture
```
data/raw/*.pdf --extractor--> data/processed/*.json (pages[{page_number,text}])
   +--> tcs_validator ---------------> tcs_sections.json, tcs_findings.json
   +--> drawing_reference_inspector -> drawing_references.json
   +--> cross_document_validator ----> cross_document_findings.json
   +--> plan_profile_validator + chainage scripts -> plan_profile_findings.json ...
   +--> schedule_consistency_validator -> schedule_consistency_findings.json
                    |
               validator.py -> engineering_observations.json
                    |
            report_generator.py -> reports/*.md, *.json
                    |
               app/app.py (Streamlit)
```
`src/run_pipeline.py` runs the steps in order and removes stale outputs first.

## 2. Validation logic
Tables are parsed from whitespace-flattened page text with regular expressions.
Each rule records PASS / FAIL / SKIPPED in `checks_run`. SKIPPED means a table
could not be parsed; it is never reported as a pass.

| Rule | Check | Source |
|---|---|---|
| SD-01/02 | Design-speed table total and row arithmetic | Schedule D Annex II |
| SD-03 | One governing manual is defined | Schedule D cl. 2(a), Annex I |
| SC-01/02 | Tree plantation totals and row arithmetic | Schedule C cl. 11 |
| SC-03 | Toll-plaza service road has a supporting TCS | Schedule C cl. 2.1 vs TCS schedule |
| SC-04 | MLFF vs conventional plaza provisions | Schedule C cl. 2.1 |
| SC-05 | Lay-bye / bus shelter not in a cutting TCS | Schedule C cl. 5, 6.1 vs TCS schedule |
| SA-01/02/03 | Land-use total, contiguity, protected-area clearance | Schedule A |
| SA-04/05/06 | RoW and carriageway totals; project length | Schedule A |
| SA-07/08 | Structure counts vs listed items | Schedule A |
| SA-09 | Existing-to-design chainage table populated | Schedule A App. A-IV |
| XD-01 | Same circular, same date | Schedules C and D |
| TD-01/02 | TCS schedule rows and totals vs drawing tables | TCS schedule, TCS drawings |
| TD-03/04/05 | Road width and sides: title vs dimension vs schedule | TCS drawings, TCS schedule |
| PP | Endpoints vs Plan & Profile labels: exact, within 1 m, or between labels on the same sheet | Plan & Profile |

## 3. Observation schema
`observation_id, category, severity, title, description, evidence{source_file,
pages, rule_id, extracted_values, expected, reference}, recommended_action,
status`. `pages` is a list for single-document findings and a
`{document: [pages]}` map for cross-document findings.

## 4. Performance and accuracy assessment
Test set: NH-753B sample DPR (Schedules A, C, D, TCS schedule, TCS drawings,
Plan & Profile). The pipeline without re-extraction completes in seconds.

| Measure | Result |
|---|---|
| TCS sections extracted | 126 of 126 (total 56,230 m) |
| Schedule rule checks | 14 recorded: 11 pass, 3 with findings, 0 skipped |
| Observations | 17 (9 Major, 8 Minor) |
| Plan & Profile endpoints accounted for | 252 of 252 |
| Findings whose numbers were re-derived from source text | 17 of 17 (during development) |
| Findings visually confirmed on the PDF page | 1 (SA-09) |
| Findings reviewed by a highway engineer | **0 - to be completed** |

Precision and recall against expert review have not been measured. Complete the
last row after an officer reviews the list, and do not quote an accuracy figure
before then.

## 5. Limitations
- Text layer only. Scanned pages need OCR (not implemented). Drawing geometry is
  not read, only text on the drawing.
- Table parsers target this DPR's layout. Other templates may give SKIPPED
  checks and need parser configuration.
- Severity is assigned by rule, not by engineering judgement.
- Clause references cite the documents themselves (e.g. Schedule D cl. 2(a)).
  Exact IRC / MoRTH clause numbers are not yet cited.
- Not covered: Schedule B (61 pages), cost estimate / BOQ, pavement design,
  traffic survey, curve reports, KMZ alignment.
- The Plan & Profile check confirms a label exists on the sheet grid, not that
  the geometry is correct.

## 6. Potential for further development
Priority order: Schedule B structure and wall chainages vs TCS; curve reports vs
signage and design speed; BOQ quantity reconciliation; clause library; OCR.
