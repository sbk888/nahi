# HighwayGuard AI

Evidence-linked, rule-based review assistant for National Highway DPRs.
Built for the NHAI Innovation Hackathon 8.0 (technical-schedule validation and
cross-document consistency checking). It assists the reviewing officer; it does
not replace them. Every finding is marked **Pending Human Review**.

## What it does
1. Extracts text from DPR PDFs (PyMuPDF), page by page.
2. Validates the TCS schedule (length arithmetic, chainage order, continuity).
3. Matches TCS schedule rows to the TCS drawing tables (ranges, lengths, totals).
4. Checks Schedules A, C and D for internal and cross-document inconsistencies.
5. Checks schedule chainages against Plan & Profile sheet labels (20 m grid aware).
6. Produces observations with severity, evidence (document, page, values), the
   expected value, a clause reference and a recommended action.
7. Shows everything in a Streamlit dashboard and exports a report.

## Run
```bash
pip install -r requirements.txt
# place the PDFs in data/raw/ (not committed - see .gitignore)
python src/run_pipeline.py            # extract + validate + report
python src/run_pipeline.py --skip-extract
streamlit run app/app.py
```
The dashboard's **Document Upload** page also runs the pipeline.

## Layout
| Path | Purpose |
|---|---|
| `src/extractor.py` | PDF to JSON (page text) |
| `src/tcs_validator.py` | TCS schedule arithmetic and continuity |
| `src/drawing_reference_inspector.py`, `cross_document_validator.py` | TCS reference extraction and matching |
| `src/schedule_consistency_validator.py` | Rule engine for Schedules A, C, D and TCS drawings |
| `src/plan_profile_validator.py` + chainage scripts | Plan & Profile chainage evidence |
| `src/validator.py` | Builds `engineering_observations.json` |
| `src/run_pipeline.py` | Runs every step in order |
| `app/app.py` | Streamlit dashboard |
| `docs/` | Concept note and technical documentation |

## Data confidentiality
The sample DPR material is provided solely for the Hackathon and must not be
shared or published. `data/` and `outputs/` are git-ignored. Keep any public
repository free of NHAI documents and of outputs derived from them.
