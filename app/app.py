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

ASSETS = BASE_DIR / "app" / "assets"


def _favicon():

    try:
        from PIL import Image
        return Image.open(ASSETS / "favicon.png")
    except Exception:
        return None


st.set_page_config(
    page_title="HighwayGuard",
    page_icon=_favicon(),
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

# st.image uses "width" (new) or "use_container_width" (old)
STRETCH_IMAGE = (
    {"width": "stretch"} if "width" in STRETCH
    else {"use_container_width": True}
)


# ==================================================
# STYLING
# ==================================================

SEVERITY_COLOURS = {
    "Critical": ("#FF6B6B", "rgba(255,107,107,.14)"),
    "Major": ("#FFA24A", "rgba(255,162,74,.14)"),
    "Minor": ("#E8D06A", "rgba(232,208,106,.12)"),
    "Advisory": ("#7DB2FF", "rgba(125,178,255,.13)"),
}

SEVERITY_ICONS = {
    "Critical": "",
    "Major": "",
    "Minor": "",
    "Advisory": "",
}

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

    :root {
        --bg: #06080C;
        --surface: #0D1219;
        --surface-2: #131A24;
        --line: #1E2835;
        --text: #E6EAF0;
        --muted: #8A96A8;
        --amber: #F5B700;
        --amber-deep: #A87B00;
        --sans: 'Instrument Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
        --mono: 'JetBrains Mono', ui-monospace, 'SFMono-Regular', Consolas, monospace;
    }

    /* ---------- typography (icons keep their own font) ---------- */
    html, body, .stApp, p, li, label, input, textarea, button, th, td,
    h1, h2, h3, h4, h5, h6, .stMarkdown,
    span:not([data-testid="stIconMaterial"]):not(.material-symbols-rounded) {
        font-family: var(--sans);
    }
    h1, h2, h3 {letter-spacing: -0.02em; font-weight: 600;}
    [data-testid="stMetricValue"], code, pre, .hg-mono {font-family: var(--mono);}

    /* ---------- canvas ---------- */
    .stApp {
        background:
            radial-gradient(1100px 520px at 85% -8%, rgba(245,183,0,.07), transparent 60%),
            radial-gradient(900px 500px at -10% 110%, rgba(80,120,200,.06), transparent 60%),
            var(--bg);
    }
    [data-testid="stHeader"] {background: transparent;}
    .block-container {padding-top: 1.4rem; max-width: 1380px;}

    /* ---------- sidebar ---------- */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0A0E14 0%, #070A0F 100%);
        border-right: 1px solid var(--line);
    }
    [data-testid="stSidebar"] hr {border-color: var(--line);}
    [data-testid="stSidebar"] [role="radiogroup"] {gap: 2px;}
    [data-testid="stSidebar"] [role="radiogroup"] label {
        padding: 9px 12px; border-radius: 10px; border: 1px solid transparent;
        transition: all .18s ease; color: var(--muted);
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:hover {
        background: var(--surface-2); color: var(--text);
        transform: translateX(3px);
    }
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
        background: linear-gradient(90deg, rgba(245,183,0,.16), rgba(245,183,0,.02));
        border-color: rgba(245,183,0,.35); color: #fff;
        box-shadow: inset 3px 0 0 var(--amber);
    }
    [data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child {display: none;}
    [data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] {
        background: linear-gradient(90deg, rgba(245,183,0,.16), rgba(245,183,0,.02));
        border-color: rgba(245,183,0,.35); color: #fff;
        box-shadow: inset 3px 0 0 var(--amber);
    }
    [data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p {color: #fff;}

    /* hide Streamlit's own Deploy button */
    [data-testid="stAppDeployButton"], .stAppDeployButton {display: none;}

    .hg-brand {display: flex; align-items: center; gap: 12px; padding: 4px 4px 14px 4px;}
    .hg-brand-mark {
        width: 44px; height: 44px; border-radius: 13px; flex: none;
        display: grid; place-items: center;
        background: linear-gradient(145deg, #1B2330, #0C1118);
        border: 1px solid #2A3545;
        box-shadow: 0 10px 24px -8px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.07),
                    0 0 22px rgba(245,183,0,.12);
    }
    .hg-brand-mark img {width: 26px; height: 26px;}
    .hg-brand-name {font-weight: 700; font-size: 1.12rem; color: #fff; line-height: 1.1;}
    .hg-brand-sub {font-size: .72rem; color: var(--muted); letter-spacing: .08em; text-transform: uppercase;}

    /* ---------- hero with a CSS-3D road ---------- */
    .hg-hero {
        position: relative; overflow: hidden; border-radius: 24px;
        border: 1px solid var(--line); padding: 40px 44px 38px 44px; margin-bottom: 24px;
        min-height: 230px;
        background:
            radial-gradient(900px 300px at 78% 110%, rgba(245,183,0,.20), transparent 62%),
            linear-gradient(180deg, #0C121A 0%, #070A0F 100%);
        box-shadow: 0 40px 70px -40px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.05);
    }
    .hg-scene {
        position: absolute; right: -170px; bottom: -6px; width: 600px; height: 250px;
        perspective: 460px; perspective-origin: 50% -30%; pointer-events: none;
        -webkit-mask-image: linear-gradient(180deg, transparent 0%, #000 40%);
                mask-image: linear-gradient(180deg, transparent 0%, #000 40%);
    }
    .hg-road {
        position: absolute; left: 50%; bottom: -30px; width: 440px; height: 700px;
        margin-left: -220px; transform-origin: 50% 100%; transform: rotateX(72deg);
        background: linear-gradient(90deg, #0b1016 0%, #1b2430 50%, #0b1016 100%);
        box-shadow: 0 0 120px rgba(245,183,0,.18);
    }
    .hg-road::before {
        content: ""; position: absolute; left: 50%; top: 0; bottom: 0; width: 12px; margin-left: -6px;
        background: repeating-linear-gradient(180deg, var(--amber) 0 54px, transparent 54px 130px);
        animation: hg-dash 1.1s linear infinite;
        filter: drop-shadow(0 0 8px rgba(245,183,0,.6));
    }
    .hg-road::after {
        content: ""; position: absolute; inset: 0;
        border-left: 8px solid #d9dee6; border-right: 8px solid #d9dee6; opacity: .85;
    }
    @keyframes hg-dash {to {background-position: 0 130px;}}
    .hg-eyebrow {
        font-family: var(--mono); font-size: .72rem; letter-spacing: .18em; color: var(--amber);
        text-transform: uppercase; margin-bottom: 12px;
    }
    .hg-hero h1 {
        font-size: 3.1rem; line-height: 1.02; margin: 0 0 10px 0; color: #fff; font-weight: 700;
        letter-spacing: -0.035em; text-shadow: 0 6px 30px rgba(0,0,0,.6);
    }
    .hg-hero h1 span {color: var(--amber);}
    .hg-hero p {color: #A9B4C4; max-width: 470px; position: relative; z-index: 2; font-size: 1.02rem; margin: 0 0 18px 0;}
    .hg-chips {display: flex; gap: 8px; flex-wrap: wrap;}
    .hg-chip {
        font-size: .78rem; padding: 6px 12px; border-radius: 999px; color: #D3DAE6;
        border: 1px solid #263243; background: rgba(255,255,255,.03);
        backdrop-filter: blur(6px);
    }

    .hg-bar {
        display: flex; align-items: baseline; justify-content: space-between; gap: 16px;
        padding: 6px 2px 14px 2px; margin-bottom: 8px; border-bottom: 1px solid var(--line);
    }
    .hg-bar h2 {margin: 0; font-size: 1.55rem; color: #fff;}
    .hg-bar span {font-family: var(--mono); font-size: .74rem; color: var(--muted); letter-spacing: .08em;}

    .hg-hero > *:not(.hg-scene) {position: relative; z-index: 2;}
    @media (max-width: 1100px) {.hg-scene {opacity: .3;}}

    @media (prefers-reduced-motion: reduce) {
        .hg-road::before {animation: none;}
        * {transition: none !important;}
    }

    /* ---------- depth cards ---------- */
    [data-testid="stMetric"] {
        position: relative; border-radius: 16px; padding: 18px 20px;
        background: linear-gradient(160deg, #151D29 0%, #0D1219 70%);
        border: 1px solid var(--line);
        box-shadow: 0 18px 30px -18px rgba(0,0,0,.95), 0 2px 0 rgba(255,255,255,.03) inset,
                    0 -1px 0 rgba(0,0,0,.6) inset;
        transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;
        transform: perspective(900px) rotateX(0deg);
    }
    [data-testid="stMetric"]:hover {
        transform: perspective(900px) translateY(-5px) rotateX(3deg);
        border-color: rgba(245,183,0,.45);
        box-shadow: 0 28px 40px -20px rgba(0,0,0,1), 0 0 0 1px rgba(245,183,0,.08),
                    0 0 36px -6px rgba(245,183,0,.22);
    }
    [data-testid="stMetricLabel"] p {
        color: var(--muted); font-size: .76rem; text-transform: uppercase; letter-spacing: .08em;
    }
    [data-testid="stMetricValue"] {color: #fff; font-weight: 600;}

    /* ---------- buttons: bevelled, they press down ---------- */
    .stButton > button, .stDownloadButton > button {
        border-radius: 12px; font-weight: 600; padding: .55rem 1.2rem;
        border: 1px solid #2A3545; background: linear-gradient(180deg, #1A2230, #111721);
        color: var(--text); box-shadow: 0 4px 0 #080B10, 0 12px 20px -10px rgba(0,0,0,.9);
        transition: transform .08s ease, box-shadow .08s ease, filter .15s ease;
    }
    .stButton > button:hover, .stDownloadButton > button:hover {
        filter: brightness(1.12); border-color: #3a4a60;
    }
    .stButton > button:active, .stDownloadButton > button:active {
        transform: translateY(3px); box-shadow: 0 1px 0 #080B10;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(180deg, #FFCB2E, var(--amber)); color: #151000;
        border-color: #FFD966; box-shadow: 0 4px 0 var(--amber-deep), 0 14px 24px -10px rgba(245,183,0,.45);
    }
    .stButton > button[kind="primary"]:active {box-shadow: 0 1px 0 var(--amber-deep);}

    /* ---------- panels ---------- */
    [data-testid="stExpander"] {
        border: 1px solid var(--line) !important; border-radius: 14px !important;
        background: linear-gradient(180deg, #0F151D, #0B1016);
        box-shadow: 0 14px 24px -18px rgba(0,0,0,.95);
        transition: border-color .2s ease;
    }
    [data-testid="stExpander"]:hover {border-color: #2B384A !important;}
    [data-testid="stExpander"] summary p {font-weight: 500;}
    [data-testid="stDataFrame"] {
        border: 1px solid var(--line); border-radius: 14px; overflow: hidden;
        box-shadow: 0 16px 28px -20px rgba(0,0,0,.95);
    }
    [data-testid="stFileUploaderDropzone"] {
        border: 1.5px dashed #2D3B4F; border-radius: 16px; background: var(--surface);
    }
    hr {border-color: var(--line) !important;}
    [data-testid="stAlert"] {border-radius: 14px; border: 1px solid var(--line);}

    /* ---------- badges and notes ---------- */
    .hg-badge {
        display: inline-block; padding: 3px 11px; border-radius: 999px; font-size: .72rem;
        font-weight: 700; letter-spacing: .06em; text-transform: uppercase;
        border: 1px solid currentColor;
    }
    .hg-note {
        background: linear-gradient(90deg, rgba(245,183,0,.10), rgba(245,183,0,.02));
        border: 1px solid rgba(245,183,0,.28); border-left: 3px solid var(--amber);
        padding: 12px 16px; border-radius: 10px; color: #D8C27A; font-size: .9rem;
    }
    .hg-pass {color: #5EE0A0; font-weight: 600;}
    .hg-fail {color: #FF6B6B; font-weight: 600;}
    .hg-skip {color: var(--muted); font-weight: 600;}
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
# SOURCE PAGE VIEWER (evidence you can see)
# ==================================================

RAW_DIR = BASE_DIR / "data" / "raw"


def _norm(text):

    return " ".join(
        "".join(ch.lower() if ch.isalnum() else " " for ch in text).split()
    )


@st.cache_data(show_spinner=False)
def find_pdf(label):
    """Locate a source PDF in data/raw by file name or by document label."""

    if not RAW_DIR.exists():
        return None

    wanted = _norm(Path(label).stem)

    for path in sorted(RAW_DIR.rglob("*.pdf")):

        name = _norm(path.stem)

        if name == wanted or wanted in name:
            return str(path)

    return None


@st.cache_data(show_spinner=False)
def render_page(pdf_path, page_number, dpi=100):
    """Render one PDF page to PNG bytes (None if unavailable)."""

    try:
        import pymupdf

        with pymupdf.open(pdf_path) as document:

            if not 1 <= page_number <= len(document):
                return None

            return document[page_number - 1].get_pixmap(
                dpi=dpi
            ).tobytes("png")

    except Exception:
        return None


def cited_pages(evidence):
    """List of (document label, page number) cited by an observation."""

    pages = evidence.get("pages")
    cited = []

    if isinstance(pages, dict):

        for document, numbers in pages.items():
            for number in numbers:
                if isinstance(number, int):
                    cited.append((document, number))

    elif isinstance(pages, list):

        sources = [
            part.strip()
            for part in str(evidence.get("source_file", "")).split(",")
            if part.strip()
        ]

        document = next(
            (name for name in sources if find_pdf(name)),
            sources[0] if sources else ""
        )

        for number in pages:
            if isinstance(number, int):
                cited.append((document, number))

    return cited[:6]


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
CHECK_FILES = {
    "Schedules A, C, D and TCS": "schedule_consistency_findings.json",
    "Schedule B": "schedule_b_findings.json",
    "Alignment (KMZ)": "alignment_findings.json",
    "Curve report": "curve_findings.json",
    "Cost estimate": "estimate_findings.json",
}

check_sources = {
    label: load_json(filename)
    for label, filename in CHECK_FILES.items()
}

# Combined view used by the Overview, Cross-Document and Observations pages
schedule_checks = None

if any(check_sources.values()):

    schedule_checks = {
        "checks_passed": 0,
        "checks_failed": 0,
        "checks_skipped": 0,
        "checks_run": [],
        "findings": [],
        "limitation": ""
    }

    for label, data in check_sources.items():

        if not data:
            continue

        schedule_checks["checks_passed"] += data.get("checks_passed", 0)
        schedule_checks["checks_failed"] += data.get("checks_failed", 0)
        schedule_checks["checks_skipped"] += data.get("checks_skipped", 0)

        for item in data.get("checks_run", []):
            schedule_checks["checks_run"].append(
                {**item, "module": label}
            )

        schedule_checks["findings"].extend(data.get("findings", []))
        schedule_checks["limitation"] = data.get("limitation", "")
engineering_observations = load_json(
    "engineering_observations.json"
)


# ==================================================
# SIDEBAR
# ==================================================

def _icon_data_uri():

    import base64

    try:
        data = (ASSETS / "logo_mark.png").read_bytes()
        return "data:image/png;base64," + base64.b64encode(data).decode()
    except OSError:
        return ""


st.sidebar.markdown(
    f"""
    <div class="hg-brand">
        <div class="hg-brand-mark"><img src="{_icon_data_uri()}" alt=""></div>
        <div>
            <div class="hg-brand-name">HighwayGuard</div>
            <div class="hg-brand-sub">DPR validation</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True
)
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
st.sidebar.caption("Prototype 1.3")


# ==================================================
# MAIN HEADER
# ==================================================

if page == "Project Overview":

    st.markdown(
        """
        <div class="hg-hero">
            <div class="hg-scene"><div class="hg-road"></div></div>
            <div class="hg-eyebrow">DPR review assistant &nbsp;/&nbsp; NH-753B</div>
            <h1>Highway<span>Guard</span></h1>
            <p>Every number in the DPR set re-derived and traced to its source
            page, so the reviewing officer starts from evidence, not from a blank
            checklist.</p>
            <div class="hg-chips">
                <span class="hg-chip">Evidence-linked</span>
                <span class="hg-chip">Severity-ranked</span>
                <span class="hg-chip">Pending officer review</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

else:

    st.markdown(
        f"""
        <div class="hg-bar">
            <span>HIGHWAYGUARD &nbsp;/&nbsp; {html.escape(page).upper()}</span>
            <span>NH-753B &nbsp;&middot;&nbsp; PENDING OFFICER REVIEW</span>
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
        "Chainages to verify",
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
                level,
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

    module_rows = []

    for label, data in check_sources.items():

        if data:

            module_rows.append((
                label,
                f'{data.get("checks_passed", 0)} passed, '
                f'{data.get("checks_failed", 0)} with findings, '
                f'{len(data.get("findings", []))} findings'
            ))

        else:

            module_rows.append((label, "Not run"))

    status_data = pd.DataFrame({
        "Validation": [
            "TCS Schedule arithmetic and continuity",
            "Drawing Reference Extraction",
            "Schedule-to-Drawing Matching",
            "Plan & Profile Chainages"
        ] + [row[0] for row in module_rows],
        "Result": [
            "No findings detected"
            if len(tcs_findings) == 0
            else f"{len(tcs_findings)} findings",

            f'{len(drawings["references"])} references extracted',

            f'{cross["matched_schedule_sections"]} of '
            f'{cross["schedule_sections_extracted"]} sections matched',

            f'{plan["points_requiring_verification"]} '
            "require verification"
        ] + [row[1] for row in module_rows]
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
                f"**{file.name}** — "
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
                    f"{file.name} — "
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
        "Total",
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
            level,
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

            with st.expander(
                f'[{str(severity).upper()}]   '
                f'{item.get("observation_id", "N/A")}   -   '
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

                    if st.checkbox(
                        "Show detailed validation evidence",
                        key=f'detail_{item.get("observation_id")}'
                    ):

                        st.json(item["finding_details"])

                pages_to_show = cited_pages(evidence)

                if pages_to_show:

                    if st.checkbox(
                        "Show cited source pages",
                        key=f'pages_{item.get("observation_id")}'
                    ):

                        for document, number in pages_to_show:

                            pdf_path = find_pdf(document)

                            image = (
                                render_page(pdf_path, number)
                                if pdf_path else None
                            )

                            if image:

                                st.image(
                                    image,
                                    caption=f"{document} - page {number}",
                                    **STRETCH_IMAGE
                                )

                            else:

                                st.caption(
                                    f"{document} - page {number}: source "
                                    "PDF not found in data/raw."
                                )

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
                        "Module": item.get("module", ""),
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
