import html
import inspect
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st


# ==================================================
# HIGHWAYGUARD AI - MAIN DASHBOARD
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

OBS_DIR = BASE_DIR / "outputs" / "observations"
REPORT_DIR = BASE_DIR / "outputs" / "reports"
UPLOAD_DIR = BASE_DIR / "data" / "raw" / "uploaded"

sys.path.insert(0, str(BASE_DIR / "src"))

st.set_page_config(
    page_title="HighwayGuard AI",
    page_icon="🛣️",
    layout="wide"
)


# --------------------------------------------------
# Streamlit version compatibility
# (use_container_width is deprecated in newer releases)
# --------------------------------------------------

def _stretch_kwargs():

    try:
        major, minor = (
            int(part) for part in st.__version__.split(".")[:2]
        )
        if (major, minor) >= (1, 50):
            return {"width": "stretch"}
    except Exception:
        pass

    return {"use_container_width": True}


STRETCH = _stretch_kwargs()


# ==================================================
# STYLING
# ==================================================

SEVERITY_COLOURS = {
    "Critical": ("#B91C1C", "#FEE2E2"),
    "Major": ("#C2410C", "#FFEDD5"),
    "Minor": ("#A16207", "#FEF9C3"),
    "Advisory": ("#1D4ED8", "#DBEAFE"),
}

SEVERITY_ICONS = {
    "Critical": "🔴",
    "Major": "🟠",
    "Minor": "🟡",
    "Advisory": "🔵",
}

st.markdown(
    """
    <style>
    /* ---------- layout ---------- */
    .block-container {padding-top: 1.6rem; max-width: 1400px;}
    h1, h2, h3 {letter-spacing: -0.01em;}

    /* ---------- dark navy sidebar ---------- */
    [data-testid="stSidebar"] {background: #0B1B3A;}
    [data-testid="stSidebar"] * {color: #E2E8F0;}
    [data-testid="stSidebar"] hr {border-color: #1E3358;}
    [data-testid="stSidebar"] label {font-size: 0.93rem;}
    [data-testid="stSidebar"] [role="radiogroup"] label {
        padding: 6px 10px; border-radius: 8px;
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:hover {
        background: #13294F;
    }

    /* ---------- metric cards ---------- */
    [data-testid="stMetric"] {
        background: #FFFFFF; border: 1px solid #E2E8F0;
        border-radius: 12px; padding: 14px 18px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    [data-testid="stMetricLabel"] {color: #475569;}

    /* ---------- header band ---------- */
    .hg-header {
        background: linear-gradient(90deg, #0B1B3A 0%, #12306B 100%);
        color: #FFFFFF; padding: 18px 24px; border-radius: 14px;
        margin-bottom: 18px;
    }
    .hg-header h1 {color: #FFFFFF; margin: 0; font-size: 1.6rem;}
    .hg-header p {color: #CBD5E1; margin: 4px 0 0 0; font-size: 0.92rem;}

    /* ---------- badges ---------- */
    .hg-badge {
        display: inline-block; padding: 2px 10px; border-radius: 999px;
        font-size: 0.78rem; font-weight: 600;
    }
    .hg-note {
        background: #EFF6FF; border-left: 4px solid #1D4ED8;
        padding: 10px 14px; border-radius: 6px; color: #1E3A8A;
        font-size: 0.9rem;
    }
    .hg-pass {color: #15803D; font-weight: 600;}
    .hg-fail {color: #B91C1C; font-weight: 600;}
    .hg-skip {color: #64748B; font-weight: 600;}
    </style>
    """,
    unsafe_allow_html=True
)


def badge(severity):
    """HTML badge. Text is escaped before it reaches the page."""

    colour, background = SEVERITY_COLOURS.get(
        severity, ("#334155", "#E2E8F0")
    )

    return (
        f'<span class="hg-badge" '
        f'style="color:{colour};background:{background}">'
        f'{html.escape(str(severity))}</span>'
    )


# ==================================================
# DATA LOADING
# ==================================================

@st.cache_data
def load_json(filename):

    path = OBS_DIR / filename

    if not path.exists():
        return None

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        return None


tcs = load_json("tcs_sections.json")
tcs_findings = load_json("tcs_findings.json")
drawings = load_json("drawing_references.json")
cross = load_json("cross_document_findings.json")
plan = load_json("plan_profile_findings.json")
classification = load_json("chainage_classification.json")
schedule_checks = load_json("schedule_consistency_findings.json")
engineering_observations = load_json(
    "engineering_observations.json"
)


# ==================================================
# SIDEBAR
# ==================================================

st.sidebar.title("🛣️ HighwayGuard AI")
st.sidebar.caption("Intelligent DPR Validation Platform")
st.sidebar.divider()

page = st.sidebar.radio(
    "Navigation",
    [
        "Project Overview",
        "Document Upload",
        "TCS Schedule",
        "Drawing References",
        "Cross-Document Validation",
        "Chainage Investigation",
        "Engineering Observations",
        "Reports"
    ],
    label_visibility="collapsed"
)

st.sidebar.divider()

st.sidebar.caption("Project: NH-753B")
st.sidebar.caption("Prototype Version 1.2")


# ==================================================
# MAIN HEADER
# ==================================================

st.markdown(
    """
    <div class="hg-header">
        <h1>🛣️ HighwayGuard AI</h1>
        <p>Evidence-assisted Detailed Project Report validation
        &nbsp;·&nbsp; Project: NH-753B</p>
    </div>
    """,
    unsafe_allow_html=True
)


def review_note():

    st.markdown(
        '<div class="hg-note">Automated results are decision-support '
        "outputs. Every finding is marked for review by a qualified "
        "engineer and does not replace engineering verification.</div>",
        unsafe_allow_html=True
    )


# ==================================================
# PROJECT OVERVIEW
# ==================================================

if page == "Project Overview":

    st.subheader("Project Overview")

    required = [
        tcs,
        tcs_findings,
        drawings,
        cross,
        plan,
        classification
    ]

    if any(item is None for item in required):

        st.error(
            "Some validation files are missing. "
            "Open Document Upload and run the validation pipeline."
        )

        st.stop()

    # ---- headline numbers ----

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("TCS Sections", len(tcs))

    col2.metric(
        "Drawing References",
        len(drawings["references"])
    )

    col3.metric(
        "Matched Sections",
        cross["matched_schedule_sections"]
    )

    col4.metric(
        "Chainages Needing Verification",
        plan["points_requiring_verification"]
    )

    # ---- severity of engineering observations ----

    st.divider()
    st.subheader("Engineering Observations by Severity")

    if engineering_observations is None:

        st.info(
            "No observations generated yet. "
            "Run the validation pipeline."
        )

    else:

        summary = engineering_observations.get(
            "severity_summary", {}
        )

        cols = st.columns(5)

        cols[0].metric(
            "Total",
            engineering_observations.get("total_observations", 0)
        )

        for column, level in zip(
            cols[1:],
            ["Critical", "Major", "Minor", "Advisory"]
        ):
            column.metric(
                f"{SEVERITY_ICONS[level]} {level}",
                summary.get(level, 0)
            )

        top = [
            item for item in
            engineering_observations.get("observations", [])
            if item.get("severity") in ("Critical", "Major")
        ]

        if top:

            st.markdown("**Highest-priority observations**")

            for item in top[:6]:

                st.markdown(
                    f'{badge(item.get("severity"))} &nbsp; '
                    f'**{html.escape(str(item.get("observation_id")))}** '
                    f'&nbsp; {html.escape(str(item.get("title")))}',
                    unsafe_allow_html=True
                )

            st.caption(
                "Open Engineering Observations for evidence, "
                "source pages and recommended actions."
            )

    # ---- validation status ----

    st.divider()
    st.subheader("Validation Status")

    checks_text = "Not run"

    if schedule_checks:

        checks_text = (
            f'{schedule_checks.get("checks_passed", 0)} passed, '
            f'{schedule_checks.get("checks_failed", 0)} with findings, '
            f'{schedule_checks.get("checks_skipped", 0)} skipped'
        )

    status_data = pd.DataFrame({
        "Validation": [
            "TCS Schedule arithmetic and continuity",
            "Drawing Reference Extraction",
            "Schedule-to-Drawing Matching",
            "Plan & Profile Chainages",
            "Schedule Consistency Rules"
        ],
        "Result": [
            "No findings detected"
            if len(tcs_findings) == 0
            else f"{len(tcs_findings)} findings",

            f'{len(drawings["references"])} references extracted',

            f'{cross["matched_schedule_sections"]} of '
            f'{cross["schedule_sections_extracted"]} sections matched',

            f'{plan["points_requiring_verification"]} '
            "require verification",

            checks_text
        ]
    })

    st.dataframe(
        status_data,
        hide_index=True,
        **STRETCH
    )

    # ---- plan & profile outcome breakdown ----

    st.divider()
    st.subheader("Plan & Profile Endpoint Results")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Exact label match",
        plan.get("text_matches", 0)
    )

    col2.metric(
        "Within 1 m of a label",
        plan.get("near_label_matches", 0)
    )

    col3.metric(
        "Between printed labels (20 m grid)",
        plan.get("between_label_matches", 0)
    )

    summary = classification.get("classification_summary", {})

    if summary:

        st.caption(
            "Older evidence classification: "
            + ", ".join(
                f"{key}: {value}" for key, value in summary.items()
            )
        )

    review_note()


# ==================================================
# DOCUMENT UPLOAD
# ==================================================

elif page == "Document Upload":

    st.subheader("DPR Document Upload")

    st.write(
        "Upload Detailed Project Report documents "
        "for automated extraction and validation."
    )

    st.info(
        "Supported format: PDF. "
        "Uploaded files are stored in the project workspace."
    )

    uploaded_files = st.file_uploader(
        "Select DPR PDF documents",
        type=["pdf"],
        accept_multiple_files=True
    )

    if uploaded_files:

        st.subheader("Selected Documents")

        for file in uploaded_files:

            st.write(
                f"📄 **{file.name}** — "
                f"{file.size / 1024:.2f} KB"
            )

        if st.button(
            "Save Uploaded Documents",
            type="primary"
        ):

            UPLOAD_DIR.mkdir(
                parents=True,
                exist_ok=True
            )

            saved_count = 0
            skipped_count = 0

            for file in uploaded_files:

                safe_name = Path(file.name).name

                destination = UPLOAD_DIR / safe_name

                if destination.exists():

                    skipped_count += 1
                    continue

                with open(destination, "wb") as output:

                    output.write(file.getbuffer())

                saved_count += 1

            if saved_count:

                st.success(
                    f"{saved_count} document(s) saved successfully!"
                )

            if skipped_count:

                st.warning(
                    f"{skipped_count} document(s) skipped "
                    "because files with the same names already exist."
                )

    st.divider()

    st.subheader("Previously Uploaded Documents")

    if UPLOAD_DIR.exists():

        existing_files = list(UPLOAD_DIR.glob("*.pdf"))

        if existing_files:

            for file in existing_files:

                st.write(
                    f"📄 {file.name} — "
                    f"{file.stat().st_size / 1024:.2f} KB"
                )

        else:

            st.caption("No uploaded documents yet.")

    else:

        st.caption("No uploaded documents yet.")

    st.divider()

    # ---- extraction only (original feature) ----

    st.subheader("Automated PDF Extraction")

    st.write(
        "Extract text from original and uploaded PDF documents "
        "using the HighwayGuard AI extraction engine."
    )

    if st.button(
        "Extract All Documents",
        type="primary",
        **STRETCH
    ):

        extractor_path = BASE_DIR / "src" / "extractor.py"

        if not extractor_path.exists():

            st.error("Extractor script not found!")

        else:

            with st.spinner(
                "Extracting PDF documents. Please wait..."
            ):
                try:

                    result = subprocess.run(
                        [
                            sys.executable,
                            str(extractor_path)
                        ],
                        cwd=str(BASE_DIR),
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=600
                    )

                    st.cache_data.clear()

                    if result.returncode == 0:

                        st.success(
                            "PDF extraction process completed!"
                        )

                    else:

                        st.error(
                            "Extraction process encountered an error."
                        )

                    if result.stdout:

                        st.subheader("Extraction Results")

                        st.code(
                            result.stdout,
                            language="text"
                        )

                    if result.stderr:

                        with st.expander("Error Details"):

                            st.code(
                                result.stderr,
                                language="text"
                            )

                except subprocess.TimeoutExpired:

                    st.error(
                        "Extraction timed out after 10 minutes."
                    )

                except Exception as error:

                    st.error(
                        f"Could not run extraction: {error}"
                    )

    # ---- full pipeline (new) ----

    st.divider()

    st.subheader("Run Full Validation")

    st.write(
        "Runs every validation step in order, regenerates all "
        "findings and the consolidated report."
    )

    re_extract = st.checkbox(
        "Re-extract PDFs first (slower)",
        value=False
    )

    if st.button(
        "Run Validation Pipeline",
        type="primary",
        key="run_pipeline",
        **STRETCH
    ):

        try:

            from run_pipeline import run_pipeline

        except ImportError:

            st.error("src/run_pipeline.py not found.")

            st.stop()

        with st.status(
            "Running validation pipeline...",
            expanded=True
        ) as status:

            outcome = run_pipeline(
                skip_extract=not re_extract,
                log=lambda message: st.write(message)
            )

            st.cache_data.clear()

            failed = [
                item for item in outcome
                if item["status"] == "FAILED"
            ]

            if failed:

                status.update(
                    label="Pipeline stopped on an error",
                    state="error"
                )

            else:

                status.update(
                    label="Pipeline completed",
                    state="complete"
                )

        st.dataframe(
            pd.DataFrame([
                {
                    "Step": item["step"],
                    "Status": item["status"],
                    "Seconds": item["seconds"]
                }
                for item in outcome
            ]),
            hide_index=True,
            **STRETCH
        )

        if failed:

            with st.expander("Error details"):

                st.code(
                    failed[0]["output"][-3000:],
                    language="text"
                )

        else:

            st.success(
                "Open Project Overview or Engineering "
                "Observations to see the results."
            )


# ==================================================
# TCS SCHEDULE
# ==================================================

elif page == "TCS Schedule":

    st.subheader("TCS Schedule Validation")

    if tcs is None:

        st.error("TCS schedule data not found.")
        st.stop()

    df = pd.DataFrame(tcs)

    col1, col2, col3 = st.columns(3)

    col1.metric("Total Sections Extracted", len(df))

    if "length" in df.columns:

        col2.metric(
            "Total Length (m)",
            f'{int(df["length"].sum()):,}'
        )

    if "tcs" in df.columns:

        col3.metric(
            "Distinct TCS Types",
            df["tcs"].nunique()
        )

    if "tcs" in df.columns:

        selected_tcs = st.selectbox(
            "Filter by TCS type",
            ["All"] + sorted(
                df["tcs"].unique().tolist(),
                key=lambda value: (
                    len(value), value
                )
            )
        )

        if selected_tcs != "All":

            df_view = df[df["tcs"] == selected_tcs]

        else:

            df_view = df

    else:

        df_view = df

    st.dataframe(
        df_view,
        hide_index=True,
        **STRETCH
    )

    if tcs_findings is not None and len(tcs_findings) == 0:

        st.success(
            "No discrepancies detected by the implemented TCS checks "
            "(length arithmetic, chainage order, serial numbers and "
            "continuity)."
        )

    st.download_button(
        "Download TCS Schedule CSV",
        df.to_csv(index=False).encode("utf-8"),
        "tcs_schedule.csv",
        "text/csv"
    )


# ==================================================
# DRAWING REFERENCES
# ==================================================

elif page == "Drawing References":

    st.subheader("Drawing Reference Inspection")

    if drawings is None:

        st.error("Drawing reference data not found.")
        st.stop()

    col1, col2 = st.columns(2)

    col1.metric(
        "Unique References",
        drawings["total_unique_references"]
    )

    col2.metric(
        "Pages Inspected",
        drawings["pages_inspected"]
    )

    st.write(
        "Source:",
        drawings["source_document"]
    )

    rows = []

    for item in drawings["references"]:

        rows.append({
            "TCS Reference": item["tcs_reference"],
            "Drawing Pages": ", ".join(
                map(str, item["pages"])
            )
        })

    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        **STRETCH
    )


# ==================================================
# CROSS-DOCUMENT VALIDATION
# ==================================================

elif page == "Cross-Document Validation":

    st.subheader("Schedule-to-Drawing Matching")

    if cross is None:

        st.error("Cross-document results not found.")
        st.stop()

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Schedule Sections",
        cross["schedule_sections_extracted"]
    )

    col2.metric(
        "Matched Sections",
        cross["matched_schedule_sections"]
    )

    col3.metric(
        "Unmatched Sections",
        cross["unmatched_schedule_sections"]
    )

    if cross["findings"]:

        st.warning("Review the detected findings.")
        st.json(cross["findings"])

    else:

        st.success(
            "All extracted schedule references matched "
            "the extracted drawing references."
        )

    st.caption(
        cross.get("validation_note", "")
    )

    # ---- rule-based content checks (new) ----

    st.divider()
    st.subheader("Cross-Document Content Checks")

    if schedule_checks is None:

        st.info(
            "Run the validation pipeline to see content checks."
        )

    else:

        findings = [
            item for item in schedule_checks.get("findings", [])
            if item.get("category") == "Cross-Document Consistency"
        ]

        st.write(
            f"{len(findings)} cross-document findings "
            "(details on Engineering Observations)."
        )

        if findings:

            st.dataframe(
                pd.DataFrame([
                    {
                        "ID": item["finding_id"],
                        "Severity": item["severity"],
                        "Rule": item["rule_id"],
                        "Title": item["title"],
                        "Sources": ", ".join(
                            item.get("source_documents", [])
                        )
                    }
                    for item in findings
                ]),
                hide_index=True,
                **STRETCH
            )


# ==================================================
# CHAINAGE INVESTIGATION
# ==================================================

elif page == "Chainage Investigation":

    st.subheader("Plan & Profile Chainage Investigation")

    if plan is None or classification is None:

        st.error("Chainage validation data not found.")
        st.stop()

    col1, col2, col3, col4, col5 = st.columns(5)

    col1.metric(
        "Endpoint Checks",
        plan["schedule_endpoint_checks"]
    )

    col2.metric("Exact Matches", plan["text_matches"])

    col3.metric(
        "Within 1 m of Label",
        plan.get("near_label_matches", 0)
    )

    col4.metric(
        "Between Labels",
        plan.get("between_label_matches", 0)
    )

    col5.metric(
        "Require Verification",
        plan["points_requiring_verification"]
    )

    st.markdown(
        '<div class="hg-note">Plan &amp; Profile sheets print a label '
        "every 20 m. A schedule chainage that lies between two printed "
        "labels on the same sheet is on the drawing grid and is not "
        "reported. Points requiring verification are not confirmed "
        "engineering errors.</div>",
        unsafe_allow_html=True
    )

    st.write("")

    findings = plan["findings"]

    if findings:

        df = pd.DataFrame(findings)

        if "chainage" in df.columns:

            selected = st.selectbox(
                "Filter by chainage",
                ["All"] + sorted(
                    df["chainage"].dropna().unique().tolist()
                )
            )

            if selected != "All":

                df = df[df["chainage"] == selected]

        st.dataframe(
            df,
            hide_index=True,
            **STRETCH
        )

    else:

        st.success(
            "Every schedule endpoint was located on the Plan & "
            "Profile sheets (exact label, nearby label or between "
            "printed labels)."
        )

    st.divider()
    st.subheader("Evidence Classification")

    classification_rows = []

    for item in classification["results"]:

        evidence = item.get("nearby_evidence", [])

        classification_rows.append({
            "Schedule Chainage": item["schedule_chainage"],
            "Classification": item["classification"],
            "Nearby Labels": ", ".join(
                entry["chainage"] for entry in evidence
            ),
            "Drawing Pages": ", ".join(
                str(entry["page"]) for entry in evidence
            )
        })

    if classification_rows:

        st.dataframe(
            pd.DataFrame(classification_rows),
            hide_index=True,
            **STRETCH
        )

    else:

        st.caption(
            "No unmatched chainages, so no evidence classification "
            "was required."
        )


# ==================================================
# ENGINEERING OBSERVATIONS
# ==================================================

elif page == "Engineering Observations":

    st.subheader("Engineering Review Observations")

    if st.button("Refresh Observations"):

        st.cache_data.clear()
        st.rerun()

    if engineering_observations is None:

        st.error(
            "Engineering observations not found or could not be loaded."
        )

        st.info(
            "Open Document Upload and run the validation pipeline, "
            "then refresh this page."
        )

        st.stop()

    observations = engineering_observations.get(
        "observations", []
    )

    severity_summary = engineering_observations.get(
        "severity_summary", {}
    )

    st.caption(
        "Structured observations generated from HighwayGuard AI "
        "validation and investigation results."
    )

    col1, col2, col3, col4, col5 = st.columns(5)

    col1.metric(
        "Total Observations",
        engineering_observations.get(
            "total_observations",
            len(observations)
        )
    )

    for column, level in zip(
        [col2, col3, col4, col5],
        ["Critical", "Major", "Minor", "Advisory"]
    ):
        column.metric(
            f"{SEVERITY_ICONS[level]} {level}",
            severity_summary.get(level, 0)
        )

    st.divider()

    if not observations:

        st.info("No observations have been generated.")

    else:

        col1, col2 = st.columns(2)

        severity_options = ["All"] + sorted(
            {
                item.get("severity", "Unknown")
                for item in observations
            },
            key=lambda value: (
                ["Critical", "Major", "Minor", "Advisory"].index(value)
                if value in
                ["Critical", "Major", "Minor", "Advisory"]
                else 9
            )
        )

        category_options = ["All"] + sorted({
            item.get("category", "Unknown")
            for item in observations
        })

        with col1:

            selected_severity = st.selectbox(
                "Filter by severity",
                severity_options
            )

        with col2:

            selected_category = st.selectbox(
                "Filter by category",
                category_options
            )

        search_text = st.text_input(
            "Search observations",
            placeholder=(
                "Search by ID, chainage, title or description..."
            )
        ).strip().lower()

        filtered = observations

        if selected_severity != "All":

            filtered = [
                item for item in filtered
                if item.get("severity") == selected_severity
            ]

        if selected_category != "All":

            filtered = [
                item for item in filtered
                if item.get("category") == selected_category
            ]

        if search_text:

            filtered = [
                item for item in filtered
                if search_text in json.dumps(
                    item,
                    ensure_ascii=False
                ).lower()
            ]

        st.write(
            f"Showing **{len(filtered)}** of "
            f"**{len(observations)}** observations."
        )

        for item in filtered:

            severity = item.get("severity", "Unknown")

            icon = SEVERITY_ICONS.get(severity, "⚪")

            with st.expander(
                f'{icon} {item.get("observation_id", "N/A")} | '
                f'{severity} | '
                f'{item.get("title", "Untitled")}'
            ):

                st.markdown(
                    badge(severity)
                    + " &nbsp; "
                    + html.escape(
                        str(item.get("category", "N/A"))
                    ),
                    unsafe_allow_html=True
                )

                st.write("**Description**")
                st.write(item.get("description", "N/A"))

                evidence = item.get("evidence", {}) or {}

                st.write("**Evidence**")

                # Rule-based findings carry structured evidence.
                if evidence.get("rule_id"):

                    pages = evidence.get("pages")

                    if isinstance(pages, dict):

                        pages_text = "; ".join(
                            f"{doc}: p. "
                            f'{", ".join(map(str, pg))}'
                            for doc, pg in pages.items()
                        )

                    else:

                        pages_text = ", ".join(
                            map(str, pages or [])
                        )

                    st.write(
                        f'**Source:** {evidence.get("source_file")}'
                    )
                    st.write(f"**Pages:** {pages_text or 'N/A'}")
                    st.write(
                        f'**Rule:** {evidence.get("rule_id")}'
                        f' — {evidence.get("reference") or ""}'
                    )
                    st.write(
                        f'**Expected:** {evidence.get("expected")}'
                    )
                    st.write("**Extracted values**")
                    st.json(
                        evidence.get("extracted_values", {})
                    )

                else:

                    st.json(evidence)

                if item.get("finding_details"):

                    with st.expander("Detailed Validation Evidence"):

                        st.json(item["finding_details"])

                st.write(
                    "**Recommended Action:**",
                    item.get("recommended_action", "N/A")
                )

                st.write(
                    "**Review Status:**",
                    item.get("status", "N/A")
                )

        st.divider()

        export_rows = []

        for item in filtered:

            export_rows.append({
                "Observation ID": item.get("observation_id"),
                "Category": item.get("category"),
                "Severity": item.get("severity"),
                "Title": item.get("title"),
                "Description": item.get("description"),
                "Evidence": json.dumps(
                    item.get("evidence", {}),
                    ensure_ascii=False
                ),
                "Finding Details": json.dumps(
                    item.get("finding_details", {}),
                    ensure_ascii=False
                ),
                "Recommended Action": item.get(
                    "recommended_action"
                ),
                "Status": item.get("status")
            })

        export_df = pd.DataFrame(export_rows)

        st.download_button(
            "Download Observations CSV",
            export_df.to_csv(index=False).encode("utf-8"),
            "highwayguard_engineering_observations.csv",
            "text/csv"
        )

    # ---- what was checked (traceability) ----

    if schedule_checks:

        st.divider()

        with st.expander(
            "Checks performed by the schedule consistency rules"
        ):

            st.dataframe(
                pd.DataFrame([
                    {
                        "Rule": item["rule_id"],
                        "Check": item["check"],
                        "Result": item["result"],
                        "Detail": item["detail"]
                    }
                    for item in schedule_checks.get(
                        "checks_run", []
                    )
                ]),
                hide_index=True,
                **STRETCH
            )

            st.caption(schedule_checks.get("limitation", ""))

    st.divider()
    review_note()


# ==================================================
# REPORTS
# ==================================================

elif page == "Reports":

    st.subheader("Generated Validation Reports")

    markdown_file = (
        REPORT_DIR / "highwayguard_validation_report.md"
    )

    json_file = (
        REPORT_DIR / "highwayguard_validation_summary.json"
    )

    if json_file.exists():

        try:

            summary_data = json.loads(
                json_file.read_text(encoding="utf-8")
            )

            observations_summary = summary_data.get(
                "engineering_observations", {}
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Observations",
                observations_summary.get("total_observations", 0)
            )

            col2.metric(
                "Awaiting Human Review",
                observations_summary.get(
                    "requires_human_verification", 0
                )
            )

            col3.metric(
                "Generated",
                str(
                    summary_data.get("generated_at", "N/A")
                )[:16].replace("T", " ")
            )

        except (json.JSONDecodeError, OSError):

            pass

    if markdown_file.exists():

        report_text = markdown_file.read_text(
            encoding="utf-8"
        )

        st.success(
            "Consolidated validation report available."
        )

        st.download_button(
            "Download Technical Report",
            report_text,
            "highwayguard_validation_report.md",
            "text/markdown"
        )

        with st.expander("Preview Technical Report"):

            st.markdown(report_text)

    else:

        st.warning(
            "Technical report not generated yet."
        )

    if json_file.exists():

        summary_text = json_file.read_text(
            encoding="utf-8"
        )

        st.download_button(
            "Download Structured Summary",
            summary_text,
            "highwayguard_validation_summary.json",
            "application/json"
        )
