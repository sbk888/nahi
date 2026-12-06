# HighwayGuard AI

Evidence-linked, rule-based review assistant for National Highway DPRs, built
for the NHAI Innovation Hackathon 8.0 (technical-schedule validation and
cross-document consistency checking). It assists the reviewing officer and does
not replace them: every finding is marked **Pending Human Review**.

## What it does
1. Extracts text from DPR PDFs (PyMuPDF), page by page.
2. TCS schedule: length arithmetic, chainage order, continuity.
3. TCS schedule vs TCS drawings: ranges, lengths, totals, road widths.
4. Schedules A, C, D: totals, counts, dates, references, clearances, facility locations.
5. Schedule B vs the TCS schedule: slip / service / connecting roads, underpasses.
6. Alignment KMZ: stations, end chainage, Schedule A coordinates, spacing.
7. Curve report: design speed vs Schedule D, K values, minimum radius, curve signs.
8. Cost estimate: recap formulas vs labels, arithmetic, quantities vs Schedules B and C, broken references.
9. Plan & Profile: schedule chainages against sheet labels (20 m grid aware).
10. Dashboard: severity cards, evidence per finding, **cited source pages shown beside each finding**, CSV export.

## Run
```bash
pip install -r requirements.txt
# put the PDFs, the curve report (.xlsx), cost estimate (.xlsx) and alignment (.kmz)
# in data/raw/  (not committed - see .gitignore)
python src/run_pipeline.py              # extract + validate + report
python src/run_pipeline.py --skip-extract
python -m streamlit run app/app.py
```
The dashboard's **Document Upload** page also runs the pipeline.

## Layout
| Path | Purpose |
|---|---|
| `src/extractor.py` | PDF to JSON (page text) |
| `src/tcs_validator.py`, `drawing_reference_inspector.py`, `cross_document_validator.py` | TCS schedule and drawing checks |
| `src/schedule_consistency_validator.py` | Schedules A, C, D and TCS drawings; shared helpers |
| `src/schedule_b_validator.py` | Schedule B vs TCS schedule |
| `src/alignment_validator.py` | KMZ alignment |
| `src/curve_report_validator.py` | Horizontal and vertical curve report |
| `src/estimate_validator.py` | Cost estimate |
| `src/plan_profile_validator.py` + chainage scripts | Plan & Profile chainage evidence |
| `src/validator.py` | Builds `engineering_observations.json` |
| `src/run_pipeline.py` | Runs every step in order |
| `app/app.py` | Streamlit dashboard |
| `docs/` | Concept note and technical documentation |

## Data confidentiality
The sample DPR material is provided solely for the Hackathon and must not be
shared or published. Keep `data/` and `outputs/` out of any public repository.
