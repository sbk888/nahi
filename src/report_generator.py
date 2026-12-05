
import json
from pathlib import Path
from datetime import datetime


# ============================================================
# PROJECT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

OBS_DIR = BASE_DIR / "outputs" / "observations"
REPORT_DIR = BASE_DIR / "outputs" / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# JSON LOADER
# ============================================================

def load_json(filename):

    path = OBS_DIR / filename

    if not path.exists():
        raise FileNotFoundError(
            f"Required file not found: {path}"
        )

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_optional_json(filename):
    """Load an optional observation file without breaking older runs."""
    path = OBS_DIR / filename

    if not path.exists():
        print(f"OPTIONAL FILE NOT FOUND: {path}")
        return {}

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except (json.JSONDecodeError, OSError) as error:
        print(f"WARNING: Could not load {path}: {error}")
        return {}


def markdown_text(value):
    """Convert values to readable Markdown-safe text."""
    if value is None:
        return "Not provided"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, indent=2)
    return str(value).replace("\r\n", "\n").replace("\r", "\n")


def observation_review_classification(observation):
    """Conservatively classify observations; never infer confirmation."""
    status = str(observation.get("status", "")).strip().lower()
    details = observation.get("finding_details", {})
    explicit = ""
    if isinstance(details, dict):
        explicit = str(
            details.get("review_classification", details.get("verification_status", ""))
        ).strip().lower()

    confirmation_terms = {"confirmed", "confirmed discrepancy", "verified discrepancy"}
    if explicit in confirmation_terms or status in confirmation_terms:
        return "Confirmed finding (explicitly marked in source data)"
    return "Requires human verification"


def extract_reference_values(value, keys, found=None):
    """Recursively collect source/page/chainage/TCS values from evidence."""
    if found is None:
        found = {key: [] for key in keys}

    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).lower()
            for wanted in keys:
                if normalized == wanted and item not in (None, "", [], {}):
                    rendered = markdown_text(item)
                    if rendered not in found[wanted]:
                        found[wanted].append(rendered)
            extract_reference_values(item, keys, found)
    elif isinstance(value, list):
        for item in value:
            extract_reference_values(item, keys, found)
    return found


# ============================================================
# MARKDOWN TABLE GENERATOR
# ============================================================

def markdown_table(headers, rows):

    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |"
    ]

    for row in rows:

        clean_row = [
            str(value)
            .replace("|", "\\|")
            .replace("\n", " ")
            .replace("\r", " ")
            for value in row
        ]

        lines.append(
            "| " + " | ".join(clean_row) + " |"
        )

    return "\n".join(lines)


# ============================================================
# MAIN REPORT GENERATOR
# ============================================================

def main():

    print("=" * 70)
    print("HIGHWAYGUARD AI - CONSOLIDATED VALIDATION REPORT")
    print("=" * 70)

    # --------------------------------------------------------
    # LOAD VALIDATION OUTPUTS
    # --------------------------------------------------------

    tcs_sections = load_json("tcs_sections.json")
    tcs_findings = load_json("tcs_findings.json")

    drawing_data = load_json("drawing_references.json")

    cross_data = load_json(
        "cross_document_findings.json"
    )

    plan_data = load_json(
        "plan_profile_findings.json"
    )

    classification_data = load_json(
        "chainage_classification.json"
    )

    investigation_data = load_json(
        "unmatched_chainage_investigation.json"
    )

    nearest_data = load_json(
        "nearest_chainage_analysis.json"
    )

    engineering_observations_data = load_optional_json(
        "engineering_observations.json"
    )

    # --------------------------------------------------------
    # EXTRACT DATA
    # --------------------------------------------------------

    drawing_refs = drawing_data.get(
        "references", []
    )

    plan_findings = plan_data.get(
        "findings", []
    )

    classifications = classification_data.get(
        "results", []
    )

    nearest_results = nearest_data.get(
        "results", []
    )

    investigation_results = investigation_data.get(
        "results", []
    )

    classification_summary = classification_data.get(
        "classification_summary", {}
    )

    observations = engineering_observations_data.get(
        "observations", []
    ) if isinstance(engineering_observations_data, dict) else []

    observation_severity_summary = engineering_observations_data.get(
        "severity_summary", {}
    ) if isinstance(engineering_observations_data, dict) else {}

    if not observation_severity_summary:
        observation_severity_summary = {
            severity: sum(
                1 for item in observations
                if str(item.get("severity", "Unknown")) == severity
            )
            for severity in ["Critical", "Major", "Minor", "Advisory"]
        }

    # --------------------------------------------------------
    # CALCULATE SUMMARY METRICS
    # --------------------------------------------------------

    summary = {

        "project": "NH-753B",

        "system": "HighwayGuard AI",

        "report_type": "Consolidated DPR Validation Report",

        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),

        "tcs_validation": {

            "sections_extracted": len(tcs_sections),

            "findings": len(tcs_findings),

            "status": (
                "No findings detected by implemented checks"
                if not tcs_findings
                else "Findings detected"
            )

        },

        "drawing_reference_validation": {

            "references_detected": len(drawing_refs),

            "pages_inspected": drawing_data.get(
                "pages_inspected", 0
            ),

            "manual_review_lines": len(
                drawing_data.get(
                    "manual_review_lines", []
                )
            )

        },

        "cross_document_validation": {

            "schedule_sections": cross_data.get(
                "schedule_sections_extracted", 0
            ),

            "matched_sections": cross_data.get(
                "matched_schedule_sections", 0
            ),

            "unmatched_sections": cross_data.get(
                "unmatched_schedule_sections", 0
            ),

            "findings": len(
                cross_data.get("findings", [])
            )

        },

        "plan_profile_validation": {

            "schedule_endpoint_checks": plan_data.get(
                "schedule_endpoint_checks", 0
            ),

            "text_matches": plan_data.get(
                "text_matches", 0
            ),

            "points_requiring_verification": plan_data.get(
                "points_requiring_verification", 0
            )

        },

        "engineering_observations": {
            "total_observations": engineering_observations_data.get(
                "total_observations", len(observations)
            ) if isinstance(engineering_observations_data, dict) else len(observations),
            "severity_summary": observation_severity_summary,
            "confirmed_findings": sum(
                1 for item in observations
                if observation_review_classification(item).startswith("Confirmed")
            ),
            "requires_human_verification": sum(
                1 for item in observations
                if not observation_review_classification(item).startswith("Confirmed")
            )
        },

        "chainage_investigation": {

            "unique_chainages": classification_data.get(
                "total_unique_chainages", 0
            ),

            "classification_summary": classification_summary,

            "investigation_records": investigation_data.get(
                "findings_investigated", 0
            ),

            "main_alignment_matches": investigation_data.get(
                "main_alignment_matches", 0
            ),

            "additional_page_matches": investigation_data.get(
                "additional_page_matches", 0
            ),

            "not_found_in_any_extracted_page": investigation_data.get(
                "not_found_in_any_extracted_page", 0
            ),

            "nearest_plan_points_compared": nearest_data.get(
                "plan_points_compared", 0
            )

        }

    }

    # ========================================================
    # BUILD MARKDOWN REPORT
    # ========================================================

    report = []

    report.append("# HIGHWAYGUARD AI")
    report.append("## Consolidated DPR Validation Report")
    report.append("")

    report.append("**Project:** NH-753B")
    report.append("**System:** HighwayGuard AI")
    report.append(
        "**Report type:** Automated technical validation and evidence analysis"
    )

    report.append(
        f"**Generated:** {summary['generated_at']}"
    )

    report.append("")
    report.append("---")
    report.append("")

    # --------------------------------------------------------
    # 1. EXECUTIVE SUMMARY
    # --------------------------------------------------------

    report.append("## 1. Executive Summary")
    report.append("")

    report.append(
        "HighwayGuard AI is a prototype designed to assist engineers "
        "in reviewing Detailed Project Report (DPR) documents through "
        "automated extraction, schedule validation, drawing-reference "
        "matching and chainage evidence analysis."
    )

    report.append("")

    report.append(
        "The prototype processed the supplied NH-753B sample documents."
    )

    report.append("")
    report.append("### Key results")
    report.append("")

    report.append(
        markdown_table(
            ["Validation area", "Result"],
            [
                [
                    "TCS schedule sections extracted",
                    len(tcs_sections)
                ],
                [
                    "TCS validation findings",
                    len(tcs_findings)
                ],
                [
                    "Drawing references detected",
                    len(drawing_refs)
                ],
                [
                    "Schedule sections matched to drawing references",
                    cross_data.get(
                        "matched_schedule_sections", 0
                    )
                ],
                [
                    "Unmatched schedule sections",
                    cross_data.get(
                        "unmatched_schedule_sections", 0
                    )
                ],
                [
                    "Plan & Profile text matches",
                    plan_data.get("text_matches", 0)
                ],
                [
                    "Plan & Profile points requiring verification",
                    plan_data.get(
                        "points_requiring_verification", 0
                    )
                ],
                [
                    "Unique chainages classified",
                    classification_data.get(
                        "total_unique_chainages", 0
                    )
                ],
                [
                    "Unmatched chainage records investigated",
                    investigation_data.get(
                        "findings_investigated", 0
                    )
                ],
                [
                    "Engineering observations generated",
                    len(observations)
                ],
                [
                    "Observations requiring human verification",
                    summary["engineering_observations"]["requires_human_verification"]
                ]
            ]
        )
    )

    report.append("")
    report.append("### Engineering observation severity summary")
    report.append("")
    report.append(
        markdown_table(
            ["Severity", "Observation count"],
            [
                [severity, observation_severity_summary.get(severity, 0)]
                for severity in ["Critical", "Major", "Minor", "Advisory"]
            ]
        )
    )
    report.append("")

    report.append(
        "**Important:** Automated text matches and numerical "
        "proximity classifications do not independently establish "
        "engineering correctness or design compliance."
    )

    report.append("")

    # --------------------------------------------------------
    # 2. TCS SCHEDULE VALIDATION
    # --------------------------------------------------------

    report.append("## 2. TCS Schedule Validation")
    report.append("")

    report.append(
        "The system extracted TCS schedule entries and checked "
        "the available schedule data for arithmetic and structural "
        "consistency."
    )

    report.append("")

    report.append(
        f"- Sections extracted: **{len(tcs_sections)}**"
    )

    report.append(
        f"- Findings detected: **{len(tcs_findings)}**"
    )

    report.append("")

    if not tcs_findings:

        report.append(
            "No discrepancies were detected by the implemented "
            "TCS schedule checks."
        )

    else:

        report.append("### Detected findings")
        report.append("")

        rows = []

        for finding in tcs_findings:

            if isinstance(finding, dict):

                rows.append([
                    finding.get("serial", ""),
                    finding.get("issue", str(finding))
                ])

            else:

                rows.append([
                    "",
                    str(finding)
                ])

        report.append(
            markdown_table(
                ["Section", "Finding"],
                rows
            )
        )

    report.append("")
    report.append("### Extracted TCS schedule")
    report.append("")

    schedule_rows = [

        [
            item.get("serial", ""),
            item.get("from", ""),
            item.get("to", ""),
            item.get("length", ""),
            item.get("tcs", ""),
            item.get("page", "")
        ]

        for item in tcs_sections

    ]

    report.append(
        markdown_table(
            [
                "Serial",
                "From",
                "To",
                "Length (m)",
                "TCS",
                "Schedule page"
            ],
            schedule_rows
        )
    )

    report.append("")

    # --------------------------------------------------------
    # 3. DRAWING REFERENCE INSPECTION
    # --------------------------------------------------------

    report.append("## 3. Drawing Reference Inspection")
    report.append("")

    report.append(
        f"The drawing reference inspector examined "
        f"**{drawing_data.get('pages_inspected', 0)} pages** "
        f"and detected **{len(drawing_refs)} unique TCS references**."
    )

    report.append("")

    report.append(
        markdown_table(
            ["TCS reference", "Drawing PDF page"],
            [
                [
                    item.get("tcs_reference", ""),
                    ", ".join(
                        map(str, item.get("pages", []))
                    )
                ]
                for item in drawing_refs
            ]
        )
    )

    report.append("")

    # --------------------------------------------------------
    # 4. CROSS-DOCUMENT VALIDATION
    # --------------------------------------------------------

    report.append("## 4. Cross-Document Validation")
    report.append("")

    report.append(
        "This validation compared TCS identifiers extracted "
        "from the technical schedule with identifiers extracted "
        "from the TCS drawing."
    )

    report.append("")

    report.append(
        markdown_table(
            ["Metric", "Result"],
            [
                [
                    "Schedule sections extracted",
                    cross_data.get(
                        "schedule_sections_extracted", 0
                    )
                ],
                [
                    "Unique schedule references",
                    cross_data.get(
                        "unique_schedule_references", 0
                    )
                ],
                [
                    "Unique drawing references",
                    cross_data.get(
                        "unique_drawing_references", 0
                    )
                ],
                [
                    "Matched schedule sections",
                    cross_data.get(
                        "matched_schedule_sections", 0
                    )
                ],
                [
                    "Unmatched schedule sections",
                    cross_data.get(
                        "unmatched_schedule_sections", 0
                    )
                ],
                [
                    "Unused drawing references",
                    len(
                        cross_data.get(
                            "drawing_references_not_used_in_schedule",
                            []
                        )
                    )
                ]
            ]
        )
    )

    report.append("")

    report.append(
        "**Interpretation:** The extracted schedule sections "
        "matched the extracted drawing-reference identifiers. "
        "This is a text-reference check, not verification of "
        "drawing dimensions or engineering design."
    )

    report.append("")

    # --------------------------------------------------------
    # 5. PLAN & PROFILE VALIDATION
    # --------------------------------------------------------

    report.append("## 5. Plan & Profile Chainage Validation")
    report.append("")

    report.append(
        "The system compared schedule section endpoints against "
        "chainage text extracted from the inspected main alignment pages."
    )

    report.append("")

    report.append(
        markdown_table(
            ["Metric", "Result"],
            [
                [
                    "Schedule sections",
                    plan_data.get("schedule_sections", 0)
                ],
                [
                    "Main alignment pages inspected",
                    plan_data.get(
                        "main_alignment_page_range", ""
                    )
                ],
                [
                    "Unique extracted Plan & Profile chainages",
                    plan_data.get(
                        "unique_plan_chainages_detected", 0
                    )
                ],
                [
                    "Schedule endpoint checks",
                    plan_data.get(
                        "schedule_endpoint_checks", 0
                    )
                ],
                [
                    "Text matches",
                    plan_data.get("text_matches", 0)
                ],
                [
                    "Points requiring verification",
                    plan_data.get(
                        "points_requiring_verification", 0
                    )
                ]
            ]
        )
    )

    report.append("")
    report.append("### Items requiring original drawing verification")
    report.append("")

    report.append(
        "The following records were flagged because their "
        "schedule chainages were not found as exact text matches "
        "in the inspected main alignment text."
    )

    report.append("")

    report.append(
        markdown_table(
            [
                "Section",
                "Chainage",
                "TCS",
                "Schedule page",
                "Status"
            ],
            [
                [
                    item.get("section_serial", ""),
                    item.get("chainage", ""),
                    item.get("tcs", ""),
                    item.get("schedule_page", ""),
                    item.get(
                        "severity",
                        "Requires verification"
                    )
                ]
                for item in plan_findings
            ]
        )
    )

    report.append("")

    report.append(
        "**Limitation:** A missing extracted text match is not "
        "proof of an engineering discrepancy. Labels may be "
        "graphical, omitted during extraction, or represented "
        "differently in the drawing."
    )

    report.append("")

    # --------------------------------------------------------
    # 6. UNMATCHED CHAINAGE INVESTIGATION
    # --------------------------------------------------------

    report.append("## 6. Unmatched Chainage Investigation")
    report.append("")

    report.append(
        "The investigation searched all extracted Plan & Profile "
        "pages for exact textual matches of the schedule chainages."
    )

    report.append("")

    report.append(
        markdown_table(
            ["Investigation metric", "Count"],
            [
                [
                    "Records investigated",
                    investigation_data.get(
                        "findings_investigated", 0
                    )
                ],
                [
                    "Found on main alignment pages",
                    investigation_data.get(
                        "main_alignment_matches", 0
                    )
                ],
                [
                    "Found on additional pages",
                    investigation_data.get(
                        "additional_page_matches", 0
                    )
                ],
                [
                    "Not found in extracted pages",
                    investigation_data.get(
                        "not_found_in_any_extracted_page", 0
                    )
                ]
            ]
        )
    )

    report.append("")
    report.append("### Individual investigation records")
    report.append("")

    investigation_rows = []

    for item in investigation_results:

        matches = item.get(
            "matches_across_all_pages", []
        )

        match_evidence = "; ".join(
            [
                f"Page {match.get('page', 'Unknown')}: "
                f"{match.get('chainage', '')}"
                for match in matches[:3]
            ]
        )

        investigation_rows.append(
            [
                item.get("section_serial", ""),
                item.get("schedule_chainage", ""),
                item.get("tcs", ""),
                item.get("status", ""),
                match_evidence or "No exact text match"
            ]
        )

    report.append(
        markdown_table(
            [
                "Section",
                "Schedule chainage",
                "TCS",
                "Investigation status",
                "Matching page evidence"
            ],
            investigation_rows
        )
    )

    report.append("")

    report.append(
        "**Investigation limitation:** An exact text match was "
        "not found for some schedule chainages in the extracted "
        "PDF text. This does not establish that a chainage is "
        "missing from the original drawing or that an engineering "
        "error exists. Visual inspection and OCR may be necessary."
    )

    report.append("")

    # --------------------------------------------------------
    # 7. NEAREST CHAINAGE ANALYSIS
    # --------------------------------------------------------

    report.append("## 7. Nearest Chainage Evidence Analysis")
    report.append("")

    report.append(
        "The nearest-chainage analyzer compared unmatched "
        "schedule chainages with extracted Plan & Profile points. "
        "These nearby points are investigative clues, not "
        "confirmed substitutes for the schedule chainages."
    )

    report.append("")

    report.append(
        f"- Unique unmatched schedule chainages analyzed: "
        f"**{nearest_data.get('unique_unmatched_chainages', len(nearest_results))}**"
    )
    report.append(
        f"- Plan & Profile points compared: "
        f"**{nearest_data.get('plan_points_compared', 0)}**"
    )

    report.append("")

    nearest_rows = []

    for item in nearest_results:

        # Current analyzer schema uses nearest_plan_profile_points.
        # Older aliases are retained for backward compatibility.
        nearest_points = item.get(
            "nearest_plan_profile_points", []
        )

        if not nearest_points:
            nearest_points = item.get(
                "nearest_points", []
            )

        if not nearest_points:
            nearest_points = item.get(
                "nearest_chainages", []
            )

        evidence = "; ".join(
            [
                (
                    f"{point.get('chainage', '')} "
                    f"(page {point.get('page', '')}, "
                    f"distance {point.get('distance_metres', '')} m)"
                )
                for point in nearest_points[:5]
            ]
        )

        nearest_rows.append(
            [
                item.get("schedule_chainage", ""),
                evidence or "No nearest-point evidence available"
            ]
        )

    if nearest_rows:

        report.append(
            markdown_table(
                [
                    "Schedule chainage",
                    "Nearest extracted points"
                ],
                nearest_rows
            )
        )

    else:

        report.append(
            "No nearest-chainage detail records were available."
        )

    report.append("")

    # --------------------------------------------------------
    # 8. CHAINAGE EVIDENCE CLASSIFICATION
    # --------------------------------------------------------

    report.append("## 8. Chainage Evidence Classification")
    report.append("")

    report.append(
        "The evidence classifier grouped unique unmatched "
        "chainages according to nearby extracted chainage labels."
    )

    report.append("")

    report.append(
        markdown_table(
            ["Classification", "Count"],
            [
                [category, count]
                for category, count
                in classification_summary.items()
            ]
        )
    )

    report.append("")
    report.append("### Chainage-level evidence")
    report.append("")

    classification_rows = []

    for item in classifications:

        evidence = item.get(
            "nearby_evidence", []
        )

        evidence_text = "; ".join(
            [
                (
                    f"{entry.get('chainage', '')} "
                    f"(page {entry.get('page', '')}, "
                    f"{entry.get('distance_metres', '')} m)"
                )
                for entry in evidence[:5]
            ]
        )

        classification_rows.append(
            [
                item.get("schedule_chainage", ""),
                item.get("classification", ""),
                evidence_text or "No nearby extracted label"
            ]
        )

    report.append(
        markdown_table(
            [
                "Schedule chainage",
                "Classification",
                "Nearby evidence"
            ],
            classification_rows
        )
    )

    report.append("")

    report.append(
        "**Interpretation:** 'Between station labels' means "
        "the extracted text contained nearby labels on either "
        "side of the schedule chainage. 'Near-identical label' "
        "means a nearby extracted label was less than one metre "
        "away. Neither category proves that the schedule location "
        "is correct or incorrect."
    )

    report.append("")

    # --------------------------------------------------------
    # 9. ENGINEERING OBSERVATION REGISTER
    # --------------------------------------------------------

    report.append("## 9. Engineering Observation Register")
    report.append("")
    report.append(
        "This register reproduces the structured observations generated "
        "by the Engineering Observation Engine. Each record is retained "
        "with its observation ID, severity, evidence and recommended action."
    )
    report.append("")

    report.append(
        markdown_table(
            ["Observation ID", "Severity", "Category", "Title", "Review classification"],
            [
                [
                    item.get("observation_id", "Not provided"),
                    item.get("severity", "Unknown"),
                    item.get("category", "Not provided"),
                    item.get("title", "Untitled"),
                    observation_review_classification(item)
                ]
                for item in observations
            ]
        ) if observations else "No engineering observations were available when this report was generated."
    )
    report.append("")

    report.append("### Individual observation details")
    report.append("")

    if observations:
        for item in observations:
            observation_id = item.get("observation_id", "Observation ID not provided")
            report.append(f"#### {observation_id} — {item.get('title', 'Untitled')}")
            report.append("")
            report.append(f"- **Severity:** {item.get('severity', 'Unknown')}")
            report.append(f"- **Category:** {item.get('category', 'Not provided')}")
            report.append(f"- **Review classification:** {observation_review_classification(item)}")
            report.append(f"- **Review status:** {item.get('status', 'Not provided')}")
            report.append("")
            report.append("**Description**")
            report.append("")
            report.append(markdown_text(item.get("description", "Not provided")))
            report.append("")

            evidence = item.get("evidence", {})
            details = item.get("finding_details", {})
            refs = extract_reference_values(
                {"evidence": evidence, "finding_details": details},
                ["source_file", "source_document", "validation_file", "schedule_page",
                 "source_page", "page", "page_number", "chainage", "schedule_chainage",
                 "tcs", "tcs_reference", "section_serial"]
            )
            report.append("**Source and location references**")
            report.append("")
            reference_rows = []
            for key, values in refs.items():
                if values:
                    reference_rows.append([key.replace("_", " ").title(), "; ".join(values)])
            report.append(
                markdown_table(["Reference field", "Value"], reference_rows)
                if reference_rows else "No structured source/page reference was supplied for this observation."
            )
            report.append("")

            report.append("**Supporting evidence**")
            report.append("")
            if evidence:
                report.append("```json")
                report.append(json.dumps(evidence, ensure_ascii=False, indent=2))
                report.append("```")
            else:
                report.append("No separate evidence object was supplied.")
            report.append("")

            if details:
                report.append("**Detailed finding and investigation data**")
                report.append("")
                report.append("```json")
                report.append(json.dumps(details, ensure_ascii=False, indent=2))
                report.append("```")
                report.append("")

            report.append("**Recommended action**")
            report.append("")
            report.append(markdown_text(item.get("recommended_action", "Not provided")))
            report.append("")
            report.append("---")
            report.append("")
    else:
        report.append("The observation engine output was missing or contained no records.")
        report.append("")

    report.append(
        "**Classification rule:** An observation is labelled as a confirmed finding "
        "only when its source data explicitly marks it as confirmed/verified. "
        "All other observations are labelled 'Requires human verification'. "
        "An automated severity such as Advisory, Major or Critical is not, by itself, "
        "proof that an engineering discrepancy has been confirmed."
    )
    report.append("")

    # --------------------------------------------------------
    # 10. SYSTEM LIMITATIONS
    # --------------------------------------------------------

    report.append("## 10. System Limitations")
    report.append("")

    report.append(
        "The current prototype is an evidence-assisted validation "
        "system. Its results must be reviewed by qualified "
        "engineering personnel."
    )

    report.append("")

    report.append(
        "- Text extraction may omit labels embedded in drawing images."
    )

    report.append(
        "- Numerical proximity does not prove geometric alignment."
    )

    report.append(
        "- TCS identifier matching does not validate cross-section dimensions."
    )

    report.append(
        "- No complete IRC/MoRTH design compliance assessment is claimed."
    )

    report.append(
        "- OCR and visual drawing interpretation require further development."
    )

    report.append(
        "- All flagged items require review against original source documents."
    )

    report.append("")

    # --------------------------------------------------------
    # 11. CONCLUSION
    # --------------------------------------------------------

    report.append("## 11. Conclusion")
    report.append("")

    report.append(
        "The HighwayGuard AI prototype demonstrated automated "
        "TCS schedule extraction, schedule consistency checks, "
        "drawing-reference matching and evidence-based chainage "
        "investigation on the supplied NH-753B sample documents."
    )

    report.append("")

    report.append(
        "The prototype also identified locations requiring "
        "further review instead of automatically treating missing "
        "text matches as engineering errors. This evidence-first "
        "approach is intended to support more traceable and "
        "consistent DPR review."
    )

    report.append("")

    report.append("---")
    report.append("")

    report.append(
        "*Generated automatically by HighwayGuard AI. This report "
        "is a prototype validation output and is not an official "
        "NHAI approval or engineering certification.*"
    )

    # ========================================================
    # SAVE MARKDOWN REPORT
    # ========================================================

    markdown_path = (
        REPORT_DIR / "highwayguard_validation_report.md"
    )

    markdown_path.write_text(
        "\n".join(report),
        encoding="utf-8"
    )

    # ========================================================
    # SAVE STRUCTURED SUMMARY JSON
    # ========================================================

    json_path = (
        REPORT_DIR / "highwayguard_validation_summary.json"
    )

    with open(
        json_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            summary,
            file,
            indent=4,
            ensure_ascii=False
        )

    # ========================================================
    # TERMINAL SUMMARY
    # ========================================================

    print("\nREPORT GENERATION COMPLETED")
    print("-" * 70)

    print(
        "TCS sections:",
        len(tcs_sections)
    )

    print(
        "TCS findings:",
        len(tcs_findings)
    )

    print(
        "Drawing references:",
        len(drawing_refs)
    )

    print(
        "Cross-document matched sections:",
        cross_data.get(
            "matched_schedule_sections", 0
        )
    )

    print(
        "Plan & Profile verification points:",
        len(plan_findings)
    )

    print(
        "Unique chainages classified:",
        len(classifications)
    )

    print(
        "Investigation records:",
        len(investigation_results)
    )

    print(
        "Engineering observations:",
        len(observations)
    )

    print(
        "Observations requiring human verification:",
        summary["engineering_observations"]["requires_human_verification"]
    )

    print(
        "Not found in extracted pages:",
        investigation_data.get(
            "not_found_in_any_extracted_page", 0
        )
    )

    print("\nGenerated files:")
    print(markdown_path)
    print(json_path)


# ============================================================
# EXECUTION
# ============================================================

if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print("\nREPORT GENERATION FAILED")
        print("Error:", error)

        raise SystemExit(1)
