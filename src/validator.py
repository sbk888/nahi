
import json
from pathlib import Path
from datetime import datetime


# ============================================================
# HIGHWAYGUARD AI - ENGINEERING OBSERVATION ENGINE
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

OBS_DIR = BASE_DIR / "outputs" / "observations"
OUTPUT_FILE = OBS_DIR / "engineering_observations.json"

VALID_SEVERITIES = {"Critical", "Major", "Minor", "Advisory"}


# ============================================================
# JSON LOADER
# ============================================================

def load_json(filename):
    """Load a JSON file safely."""

    file_path = OBS_DIR / filename

    if not file_path.exists():
        print(f"WARNING: Missing file: {filename}")
        return {}

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError) as error:
        print(f"ERROR loading {filename}: {error}")
        return {}


def get_records(data, *possible_keys):
    """Extract a list of records from different JSON structures."""

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in possible_keys:
            value = data.get(key)

            if isinstance(value, list):
                return value

    return []


# ============================================================
# RECORD NORMALIZATION
# ============================================================

def normalize_record(record):
    """Convert a finding into a structured dictionary."""

    if isinstance(record, dict):
        return record.copy()

    if isinstance(record, str):
        try:
            parsed = json.loads(record)

            if isinstance(parsed, dict):
                return parsed

        except json.JSONDecodeError:
            pass

        return {
            "issue": record
        }

    return {
        "issue": str(record)
    }


def get_first(record, *keys, default=None):
    """Return the first available non-empty field."""

    for key in keys:
        value = record.get(key)

        if value not in (None, ""):
            return value

    return default


def normalize_chainage(value):
    """Normalize chainage text for matching."""

    if value is None:
        return ""

    return (
        str(value)
        .strip()
        .replace(" ", "")
        .upper()
    )


def normalize_severity(value, default="Advisory"):
    """Accept only supported severity values."""

    if isinstance(value, str):
        value = value.strip().capitalize()

        if value in VALID_SEVERITIES:
            return value

    return default


def make_description(record, fallback):
    """Create readable text instead of converting dictionaries to strings."""

    issue = get_first(
        record,
        "issue",
        "description",
        "message",
        "details",
        "finding"
    )

    if issue is not None:
        return str(issue)

    return fallback


# ============================================================
# INVESTIGATION LOOKUP
# ============================================================

def build_investigation_lookup(records):
    """Index investigation records by section and chainage."""

    lookup = {}

    for raw_record in records:
        record = normalize_record(raw_record)

        serial = get_first(
            record,
            "section_serial",
            "serial"
        )

        chainage = get_first(
            record,
            "schedule_chainage",
            "chainage"
        )

        key = (
            str(serial) if serial is not None else "",
            normalize_chainage(chainage)
        )

        if key != ("", ""):
            lookup[key] = record

    return lookup


def find_investigation(record, lookup):
    """Find matching investigation evidence."""

    serial = get_first(
        record,
        "section_serial",
        "serial"
    )

    chainage = get_first(
        record,
        "chainage",
        "schedule_chainage"
    )

    key = (
        str(serial) if serial is not None else "",
        normalize_chainage(chainage)
    )

    if key in lookup:
        return lookup[key]

    # Fallback: match using chainage alone.
    chainage_key = key[1]

    if chainage_key:
        for (existing_serial, existing_chainage), item in lookup.items():
            if existing_chainage == chainage_key:
                return item

    return {}


# ============================================================
# OBSERVATION CREATION
# ============================================================

def create_observation(
    observation_id,
    category,
    severity,
    title,
    description,
    finding_details,
    evidence,
    recommended_action,
    status="Pending Human Review"
):
    """Create a standardized structured engineering observation."""

    return {
        "observation_id": observation_id,
        "category": category,
        "severity": normalize_severity(severity),
        "title": title,
        "description": description,

        # Preserve the original finding as structured data.
        "finding_details": finding_details,

        # Keep source and page references separate.
        "evidence": evidence,

        "recommended_action": recommended_action,
        "status": status
    }


def build_evidence(record, source_file, validation_file, investigation=None):
    """Build structured source evidence."""

    investigation = investigation or {}

    schedule_page = get_first(
        record,
        "schedule_page",
        "source_page",
        "page"
    )

    source_page = get_first(
        record,
        "drawing_page",
        "plan_page",
        "matched_page"
    )

    nearby_evidence = (
        investigation.get("matches_across_all_pages", [])
        or investigation.get("nearby_evidence", [])
    )

    return {
        "source_file": get_first(
            record,
            "source_document",
            "source_file",
            default=source_file
        ),
        "validation_file": validation_file,
        "schedule_page": schedule_page,
        "source_page": source_page,
        "section_serial": get_first(
            record,
            "section_serial",
            "serial"
        ),
        "chainage": get_first(
            record,
            "chainage",
            "schedule_chainage"
        ),
        "tcs": get_first(record, "tcs"),
        "investigation_status": get_first(
            investigation,
            "status"
        ),
        "nearby_evidence": nearby_evidence
    }


# ============================================================
# MAIN GENERATION ENGINE
# ============================================================

def generate_observations():

    observations = []
    counter = 1

    # --------------------------------------------------------
    # LOAD VALIDATION OUTPUTS
    # --------------------------------------------------------

    tcs_data = load_json("tcs_findings.json")

    cross_data = load_json("cross_document_findings.json")

    plan_data = load_json("plan_profile_findings.json")

    investigation_data = load_json(
        "unmatched_chainage_investigation.json"
    )

    schedule_findings = []

    for findings_file in (
        "schedule_consistency_findings.json",
        "schedule_b_findings.json",
        "alignment_findings.json",
        "curve_findings.json",
        "estimate_findings.json"
    ):
        for record in get_records(load_json(findings_file), "findings"):
            record = dict(record)
            record["_file"] = findings_file
            schedule_findings.append(record)

    tcs_findings = get_records(tcs_data, "findings")

    cross_findings = get_records(cross_data, "findings")

    plan_findings = get_records(plan_data, "findings")

    # Support both possible investigation keys.
    investigation_records = get_records(
        investigation_data,
        "results",
        "investigations",
        "findings"
    )

    investigation_lookup = build_investigation_lookup(
        investigation_records
    )

    # Track which investigation records were used.
    used_investigations = set()

    # --------------------------------------------------------
    # 1. TCS VALIDATION OBSERVATIONS
    # --------------------------------------------------------

    for raw_finding in tcs_findings:

        finding = normalize_record(raw_finding)

        severity = normalize_severity(
            finding.get("severity"),
            default="Major"
        )

        observations.append(
            create_observation(
                f"HG-OBS-{counter:04d}",
                "TCS Schedule Validation",
                severity,
                "TCS schedule validation finding",
                make_description(
                    finding,
                    "A TCS schedule validation finding requires review."
                ),
                finding,
                build_evidence(
                    finding,
                    "TCS Schedule NH-753B",
                    "tcs_findings.json"
                ),
                "Review the reported schedule finding against the original document."
            )
        )

        counter += 1

    # --------------------------------------------------------
    # 2. CROSS-DOCUMENT OBSERVATIONS
    # --------------------------------------------------------

    for raw_finding in cross_findings:

        finding = normalize_record(raw_finding)

        severity = normalize_severity(
            finding.get("severity"),
            default="Major"
        )

        observations.append(
            create_observation(
                f"HG-OBS-{counter:04d}",
                "Cross-Document Consistency",
                severity,
                "Drawing and schedule reference finding",
                make_description(
                    finding,
                    "A cross-document reference requires review."
                ),
                finding,
                build_evidence(
                    finding,
                    "TCS Schedule and TCS Drawing",
                    "cross_document_findings.json"
                ),
                "Check the schedule reference against the relevant original drawing."
            )
        )

        counter += 1

    # --------------------------------------------------------
    # 3. PLAN & PROFILE VERIFICATION OBSERVATIONS
    # --------------------------------------------------------

    for raw_finding in plan_findings:

        finding = normalize_record(raw_finding)

        investigation = find_investigation(
            finding,
            investigation_lookup
        )

        serial = get_first(
            finding,
            "section_serial",
            "serial"
        )

        chainage = get_first(
            finding,
            "chainage",
            "schedule_chainage"
        )

        investigation_key = (
            str(serial) if serial is not None else "",
            normalize_chainage(chainage)
        )

        if investigation:
            used_investigations.add(investigation_key)

        description = make_description(
            finding,
            "The schedule chainage was not found as an exact text match in the inspected Plan & Profile text."
        )

        # Add investigation status without changing the original finding.
        if investigation:
            investigation_status = get_first(
                investigation,
                "status",
                default="Further investigation required"
            )

            description += (
                f" Investigation status: {investigation_status}."
            )

        observations.append(
            create_observation(
                f"HG-OBS-{counter:04d}",
                "Plan & Profile Verification",
                normalize_severity(
                    finding.get("severity"),
                    default="Advisory"
                ),
                "Chainage requires drawing verification",
                description,
                {
                    "plan_profile_finding": finding,
                    "investigation_record": investigation
                },
                build_evidence(
                    finding,
                    "NH 753B - Plan & Profile",
                    "plan_profile_findings.json",
                    investigation
                ),
                "Verify the chainage against the original Plan & Profile drawing. Do not treat a missing text match as a confirmed engineering error."
            )
        )

        counter += 1

    # --------------------------------------------------------
    # 4. INVESTIGATION RECORDS NOT ALREADY REPRESENTED
    # --------------------------------------------------------

    for raw_record in investigation_records:

        record = normalize_record(raw_record)

        serial = get_first(
            record,
            "section_serial",
            "serial"
        )

        chainage = get_first(
            record,
            "schedule_chainage",
            "chainage"
        )

        key = (
            str(serial) if serial is not None else "",
            normalize_chainage(chainage)
        )

        # Avoid creating a second observation for the same
        # section and chainage already covered above.
        if key in used_investigations:
            continue

        observations.append(
            create_observation(
                f"HG-OBS-{counter:04d}",
                "Chainage Evidence Investigation",
                "Advisory",
                f"Chainage {chainage or 'Unknown'} requires verification",
                make_description(
                    record,
                    f"Investigation status: {record.get('status', 'Unknown')}"
                ),
                record,
                build_evidence(
                    record,
                    "NH 753B - Plan & Profile",
                    "unmatched_chainage_investigation.json"
                ),
                "Review nearby station labels and original drawing evidence before deciding whether a discrepancy exists."
            )
        )

        counter += 1

    # --------------------------------------------------------
    # 4B. SCHEDULE CONSISTENCY OBSERVATIONS (rule-based, evidence-linked)
    # --------------------------------------------------------

    for raw_finding in schedule_findings:

        finding = normalize_record(raw_finding)

        observations.append(
            create_observation(
                f"HG-OBS-{counter:04d}",
                finding.get("category", "Schedule Consistency"),
                finding.get("severity", "Minor"),
                finding.get("title", "Schedule consistency finding"),
                finding.get("issue", ""),
                finding,
                {
                    "source_file": ", ".join(
                        finding.get("source_documents", [])
                    ),
                    "validation_file": finding.get("_file"),
                    "rule_id": finding.get("rule_id"),
                    "pages": finding.get("pages"),
                    "extracted_values":
                        finding.get("extracted_values", {}),
                    "expected": finding.get("expected"),
                    "reference": finding.get("reference")
                },
                finding.get(
                    "recommendation",
                    "Verify against the original document."
                )
            )
        )

        counter += 1

    # --------------------------------------------------------
    # 5. SEVERITY SUMMARY
    # --------------------------------------------------------

    severity_summary = {
        severity: sum(
            observation["severity"] == severity
            for observation in observations
        )
        for severity in ["Critical", "Major", "Minor", "Advisory"]
    }

    # --------------------------------------------------------
    # 6. FINAL OUTPUT
    # --------------------------------------------------------

    result = {
        "system": "HighwayGuard AI",
        "project": "NH-753B",
        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),
        "total_observations": len(observations),
        "severity_summary": severity_summary,
        "review_note": (
            "Automated observations are decision-support outputs. "
            "They require human engineering review and do not represent "
            "official NHAI approval or confirmed design non-compliance."
        ),
        "observations": observations
    }

    OBS_DIR.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # 7. TERMINAL SUMMARY
    # --------------------------------------------------------

    print("=" * 60)
    print("HIGHWAYGUARD AI - ENGINEERING OBSERVATION ENGINE")
    print("=" * 60)

    print(f"TCS findings: {len(tcs_findings)}")
    print(f"Cross-document findings: {len(cross_findings)}")
    print(f"Plan & Profile findings: {len(plan_findings)}")
    print(f"Schedule consistency findings: {len(schedule_findings)}")
    print(f"Investigation records: {len(investigation_records)}")

    print("-" * 60)

    print(f"Total observations generated: {len(observations)}")
    print(f"Severity summary: {severity_summary}")

    print("-" * 60)

    print(f"Output saved to: {OUTPUT_FILE}")
    print("OBSERVATION GENERATION COMPLETED")


# ============================================================
# EXECUTION
# ============================================================

if __name__ == "__main__":

    try:
        generate_observations()

    except Exception as error:
        print("\nOBSERVATION GENERATION FAILED")
        print("Error:", error)
        raise SystemExit(1)
