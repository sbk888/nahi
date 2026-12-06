"""
HighwayGuard AI - Schedule Consistency Validator
================================================

Rule-based checks across Schedules A, C, D, the TCS schedule and the TCS
drawings. Every finding carries: rule id, severity, source documents, pages,
the values that were extracted, what was expected, and a suggested action.

Design principles (from the NHAI Hackathon 8.0 notice):
  * every observation is linked to evidence (document, page, extracted value)
  * only facts that can be re-derived from the documents are stated
  * findings are decision support: status is always "Pending Human Review"
  * checks that PASS are recorded too, so reviewers can see what was verified

Input : data/processed/*.json (output of src/extractor.py)
        outputs/observations/tcs_sections.json, drawing_references.json
Output: outputs/observations/schedule_consistency_findings.json
"""

import json
import re
import sys
from bisect import bisect_right
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
OBS_DIR = BASE_DIR / "outputs" / "observations"
OUTPUT_FILE = OBS_DIR / "schedule_consistency_findings.json"

CH = r"\d{2,3}\+\d{3}"          # chainage token, e.g. 116+670


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def ch2m(value):
    km, m = str(value).replace(" ", "").split("+")
    return int(km) * 1000 + int(m)


def norm_name(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def find_processed(pattern):
    """Locate a processed JSON by regex on its normalised file name."""
    for path in sorted(PROCESSED_DIR.glob("*.json")):
        if re.search(pattern, norm_name(path.stem)):
            return path
    return None


class Doc:
    """A processed PDF flattened to one token stream with page lookup."""

    def __init__(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.name = data.get("filename", Path(path).stem)
        self.pages = data["pages"]
        parts, self._starts, pos = [], [], 0
        for page in self.pages:
            flat = " ".join(str(page.get("text", "")).split())
            self._starts.append(pos)
            parts.append(flat)
            pos += len(flat) + 1
        self.flat = " ".join(parts)

    def page_at(self, pos):
        idx = bisect_right(self._starts, pos) - 1
        return self.pages[max(idx, 0)].get("page_number", idx + 1)

    def slice_between(self, start_pat, end_pat, flags=re.I):
        """Text between two headings (regex). Returns (text, offset) or ('', 0)."""
        s = re.search(start_pat, self.flat, flags)
        if not s:
            return "", 0
        e = re.search(end_pat, self.flat[s.end():], flags)
        end = s.end() + e.start() if e else len(self.flat)
        return self.flat[s.start():end], s.start()


# --------------------------------------------------------------------------
# Result collection
# --------------------------------------------------------------------------

class Collector:
    def __init__(self, default_category="Schedule Consistency"):
        self.findings = []
        self.checks = []
        self.default_category = default_category

    def check(self, rule_id, name, source, passed, detail, skipped=False):
        self.checks.append({
            "rule_id": rule_id,
            "check": name,
            "source": source,
            "result": "SKIPPED" if skipped else ("PASS" if passed else "FAIL"),
            "detail": detail,
        })

    def finding(self, rule_id, severity, title, issue, source_documents,
                pages, extracted, expected, recommendation,
                reference=None, category=None):
        self.findings.append({
            "finding_id": f"SCV-{len(self.findings) + 1:03d}",
            "rule_id": rule_id,
            "category": category or self.default_category,
            "severity": severity,
            "title": title,
            "issue": issue,
            "source_documents": source_documents,
            "pages": (
                {d: sorted({p for p in v if p is not None})
                 for d, v in pages.items()}
                if isinstance(pages, dict)
                else sorted({p for p in pages if p is not None})),
            "extracted_values": extracted,
            "expected": expected,
            "reference": reference,
            "recommendation": recommendation,
            "status": "Pending Human Review",
        })


# --------------------------------------------------------------------------
# Table parsers (layout independent: they work on the flattened token stream)
# --------------------------------------------------------------------------

def parse_range_rows(doc, text, offset, trailing):
    """Rows of: serial  from  to  <trailing pattern>."""
    pattern = re.compile(
        rf"(?<![\d+.])(\d{{1,3}})\.?\s+({CH})\s+({CH})\s+{trailing}"
    )
    rows = []
    for m in pattern.finditer(text):
        rows.append({
            "serial": int(m.group(1)),
            "from": m.group(2),
            "to": m.group(3),
            "groups": m.groups()[3:],
            "page": doc.page_at(offset + m.start()),
        })
    return rows


def rows_arithmetic(rows, length_index=0):
    """Return rows whose stated length differs from to - from."""
    bad = []
    for r in rows:
        stated = int(float(r["groups"][length_index]))
        calc = ch2m(r["to"]) - ch2m(r["from"])
        if stated != calc:
            bad.append((r, stated, calc))
    return bad


# --------------------------------------------------------------------------
# Checks on Schedule D
# --------------------------------------------------------------------------

def check_design_speed_table(sd, out):
    text, off = sd.slice_between(r"Deviation in Design Speed", r"\Z")
    rows = parse_range_rows(sd, text, off, r"(\d+)\s+(\d+)\s*km/h")
    # groups after (from,to): length, speed
    for r in rows:
        r["groups"] = (r["groups"][0], r["groups"][1])
    stated = re.search(r"Total Length \(m\)\s+(\d+)", text)
    if not rows or not stated:
        out.check("SD-01", "Design-speed table total", sd.name, False,
                  "Table not parsed", skipped=True)
        return
    total = sum(int(r["groups"][0]) for r in rows)
    stated_total = int(stated.group(1))
    pages = [r["page"] for r in rows]
    bad = rows_arithmetic(rows)
    if total != stated_total:
        out.finding(
            "SD-01", "Minor",
            "Design-speed deviation table total does not match its rows",
            f"The listed total is {stated_total} m but the {len(rows)} rows "
            f"sum to {total} m (difference {stated_total - total} m).",
            [sd.name], pages,
            {"stated_total_m": stated_total, "sum_of_rows_m": total,
             "rows": len(rows)},
            "Total equals the sum of the row lengths.",
            "Correct the total or the row lengths; confirm which is intended "
            "against the geometric design.",
            reference="Schedule D, Annexure II (Deviation in Design Speed)")
    else:
        out.check("SD-01", "Design-speed table total", sd.name, True,
                  f"{len(rows)} rows sum to {total} m")
    if bad:
        for r, s, c in bad:
            out.finding(
                "SD-02", "Minor", "Design-speed row length is inconsistent",
                f"Row {r['serial']} {r['from']}-{r['to']} states {s} m; "
                f"chainages give {c} m.", [sd.name], [r["page"]],
                {"row": r["serial"], "stated_m": s, "calculated_m": c},
                "Length equals to-chainage minus from-chainage.",
                "Correct the row.",
                reference="Schedule D, Annexure II")
    else:
        out.check("SD-02", "Design-speed row arithmetic", sd.name, True,
                  f"All {len(rows)} rows consistent")


# --------------------------------------------------------------------------
# Checks on Schedule C
# --------------------------------------------------------------------------

def check_tree_table(sc, out):
    text, off = sc.slice_between(r"11\.\s*Land\s*Scaping and Tree Plantation",
                                 r"12\.\s*Highway Patrol Units")
    rows = parse_range_rows(sc, text, off, r"(\d+)\s+(\d+)")
    tot = re.search(r"Total\s+(\d{4,6})\s+(\d{3,5})", text)
    if not rows or not tot:
        out.check("SC-01", "Tree plantation totals", sc.name, False,
                  "Table not parsed", skipped=True)
        return
    stated_len, stated_trees = int(tot.group(1)), int(tot.group(2))
    sum_len = sum(int(r["groups"][0]) for r in rows)
    sum_trees = sum(int(r["groups"][1]) for r in rows)
    pages = [r["page"] for r in rows]
    serials = [r["serial"] for r in rows]
    if serials != list(range(1, len(rows) + 1)):
        out.finding("SC-01", "Minor", "Tree table serial numbers not sequential",
                    "Serial numbers parsed from the table are not 1..N.",
                    [sc.name], pages, {"serials": serials[:5]},
                    "Sequential serial numbers.", "Check the table.",
                    reference="Schedule C, cl. 11")
    for label, stated, calc in (("length (m)", stated_len, sum_len),
                                ("number of trees", stated_trees, sum_trees)):
        if stated != calc:
            out.finding(
                "SC-01", "Minor",
                f"Tree plantation total ({label}) does not match its rows",
                f"Listed total is {stated} but the {len(rows)} rows sum to "
                f"{calc} (difference {stated - calc}).",
                [sc.name], pages,
                {"stated_total": stated, "sum_of_rows": calc, "rows": len(rows)},
                "Total equals the sum of the rows.",
                "Correct the total or the affected row.",
                reference="Schedule C, cl. 11 (Landscaping and Tree Plantation)")
        else:
            out.check("SC-01", f"Tree plantation total - {label}", sc.name,
                      True, f"{len(rows)} rows sum to {calc}")
    bad = rows_arithmetic(rows)
    if bad:
        for r, s, c in bad:
            out.finding("SC-02", "Minor", "Tree table row length inconsistent",
                        f"Row {r['serial']} {r['from']}-{r['to']} states {s} m; "
                        f"chainages give {c} m.", [sc.name], [r["page"]],
                        {"row": r["serial"], "stated_m": s, "calculated_m": c},
                        "Length equals to minus from.", "Correct the row.",
                        reference="Schedule C, cl. 11")
    else:
        out.check("SC-02", "Tree table row arithmetic", sc.name, True,
                  f"All {len(rows)} rows consistent")


def _date(text):
    from dateutil import parser
    cleaned = re.sub(r"(\d)(st|nd|rd|th)", r"\1", text.strip(" .,"))
    return parser.parse(cleaned, dayfirst=True).date()


def check_circular_dates(sc, sd, out):
    pat = re.compile(
        r"25035/07/2023.{0,200}?dated\s+"
        r"(\d{1,2}(?:\.\d{1,2}\.\d{4}|\s+[A-Za-z]{3,9},?\s+\d{4}))", re.I)
    found = {}
    for doc in (sc, sd):
        for m in pat.finditer(doc.flat):
            try:
                parsed = _date(m.group(1))
            except Exception:
                continue
            found.setdefault(doc.name, []).append((parsed, doc.page_at(m.start())))
    if len(found) < 2:
        out.check("XD-01", "Circular date consistency", "Schedules C, D",
                  False, "Circular not found in both schedules", skipped=True)
        return
    dates = {name: v[0][0] for name, v in found.items()}
    if len(set(dates.values())) > 1:
        out.finding(
            "XD-01", "Minor",
            "Same MoRTH circular carries different dates in Schedules C and D",
            "Circular RT-25035/07/2023-RS(Part) (221534) is dated "
            + " and ".join(f"{d:%d %b %Y} ({n})" for n, d in dates.items())
            + ".", list(found), {n: [v[0][1]] for n, v in found.items()},
            {n: f"{d:%Y-%m-%d}" for n, d in dates.items()},
            "One circular has one date.",
            "Confirm the correct date and align both schedules.",
            reference="Schedule C cl. 3; Schedule D Annexure I",
            category="Cross-Document Consistency")
    else:
        out.check("XD-01", "Circular date consistency", "Schedules C, D", True,
                  "Dates agree")


def check_manual_reference(sd, out):
    hits = []
    for m in re.finditer(r"SP\s*:\s*(\d{2,3})\s*-\s*(\d{4})", sd.flat):
        tail = sd.flat[m.end(): m.end() + 140]
        if re.search(r"referred\s+to\s+(?:herein\s+)?as\s+(?:the\s+)?[\"“']?manual",
                     tail, re.I):
            hits.append((f"SP:{m.group(1)}-{m.group(2)}", sd.page_at(m.start())))
    codes = {h[0] for h in hits}
    if len(codes) > 1:
        detail = "; ".join(f"{c} (page {p})" for c, p in hits)
        out.finding(
            "SD-03", "Major",
            "Schedule D defines two different documents as 'the Manual'",
            "Schedule D designates different standards as 'the manual': "
            + detail + ". The project is a four-laning (SP:84) project; "
            "SP:73 is the two-laning manual. The governing manual must be "
            "one document.",
            [sd.name], [h[1] for h in hits],
            {"manual_definitions": [{"code": c, "page": p} for c, p in hits]},
            "A single governing manual for the four-lane project.",
            "Confirm the governing manual and correct clause 2(a).",
            reference="Schedule D, cl. 2(a) and Annexure I cl. 1",
            category="Cross-Document Consistency")
    else:
        out.check("SD-03", "Single governing manual", sd.name, True,
                  f"Manual definitions: {sorted(codes)}")


def check_toll_and_facilities(sc, tcs, out):
    # Toll plaza service road must be backed by a TCS with a service road
    m = re.search(r"between\s+Ch\s+(" + CH + r")\s+to\s+Ch\s+(" + CH + ")",
                  sc.flat, re.I)
    if m and tcs:
        a, b = ch2m(m.group(1)), ch2m(m.group(2))
        covered = 0
        overlaps = []
        for s in tcs:
            lo, hi = max(a, ch2m(s["from"])), min(b, ch2m(s["to"]))
            if hi > lo:
                overlaps.append(s["tcs"])
                if re.search(r"service road|slip road", s["description"], re.I):
                    covered += hi - lo
        page = sc.page_at(m.start())
        if covered == 0:
            out.finding(
                "SC-03", "Major",
                "Toll-plaza service road not supported by the typical cross sections",
                f"Schedule C requires a 7.0 m service road between "
                f"{m.group(1)} and {m.group(2)} ({b - a} m), but none of the "
                f"overlapping TCS ({', '.join(sorted(set(overlaps)))}) provides "
                "a service road or slip road in that range.",
                [sc.name, "TCS Schedule"], {sc.name: [page]},
                {"range": [m.group(1), m.group(2)], "length_m": b - a,
                 "overlapping_tcs": sorted(set(overlaps))},
                "A cross section with a 7.0 m service road over the full range.",
                "Add a toll-plaza TCS and update the TCS schedule, or revise "
                "the service-road requirement.",
                reference="Schedule C, cl. 2.1 (Toll Plaza), Sub-items table",
                category="Cross-Document Consistency")
        else:
            out.check("SC-03", "Toll-plaza service road vs TCS", sc.name,
                      True, f"{covered} of {b - a} m covered")
    else:
        out.check("SC-03", "Toll-plaza service road vs TCS", sc.name, False,
                  "Range or TCS schedule not found", skipped=True)

    if re.search(r"MLFF toll system shall be implemented", sc.flat, re.I) and \
            re.search(r"Weigh Bridges\s+2", sc.flat, re.I):
        pos = re.search(r"MLFF toll system shall be implemented", sc.flat, re.I)
        out.finding(
            "SC-04", "Minor",
            "Toll plaza specified as MLFF but with conventional-plaza provisions",
            "The lane table states MLFF is to be implemented (lane table "
            "blank), while the same clause lists a booth complex, static "
            "weigh bridges, toll-lane island attenuators and an FoB.",
            [sc.name], [sc.page_at(pos.start())],
            {"mlff_statement": True, "conventional_items_present": True},
            "Consistent toll system definition.",
            "Clarify whether a conventional plaza or MLFF is intended and "
            "complete the lane table.",
            reference="Schedule C, cl. 2.1 and notes 1-12",
            category="Cross-Document Consistency")

    # Facilities located in cutting sections
    if not tcs:
        return
    def section_at(ch):
        v = ch2m(ch)
        for s in tcs:
            if ch2m(s["from"]) <= v < ch2m(s["to"]):
                return s
    for label, start_pat, end_pat, row_pat, severity in (
        ("Truck lay-bye", r"5\.\s*Truck Lay Byes", r"6\.\s*Bus Shelter",
         rf"(\d{{1,2}})\s+({CH})\s+(LHS|RHS)", "Major"),
        ("Bus shelter", r"6\.1\s*Bus Shelters", r"6\.2\s*Deleted",
         rf"(\d{{1,2}})\s+({CH})\s+(LHS|RHS)\s+1\b", "Minor"),
    ):
        text, off = sc.slice_between(start_pat, end_pat)
        rows = list(re.finditer(row_pat, text))
        flagged = 0
        for r in rows:
            sec = section_at(r.group(2))
            if sec and sec["tcs"] in ("TCS-5", "TCS-6"):
                flagged += 1
                out.finding(
                    "SC-05", severity,
                    f"{label} located in a cutting-section typical cross section",
                    f"{label} at {r.group(2)} {r.group(3)} falls in "
                    f"{sec['tcs']} ({sec['description']}, "
                    f"{sec['from']}-{sec['to']}). The TCS-5 drawing shows cut "
                    "slopes with a lined drain at the carriageway edge and "
                    "no bay or lay-bye provision.",
                    [sc.name, "TCS Schedule"],
                    {sc.name: [sc.page_at(off + r.start())],
                     "TCS Schedule": [sec.get("page")]},
                    {"facility": label, "chainage": r.group(2),
                     "side": r.group(3), "tcs": sec["tcs"],
                     "tcs_section": f"{sec['from']}-{sec['to']}"},
                    "Facility placed where the cross section can accommodate it.",
                    "Check the Plan & Profile and relocate the facility or "
                    "provide a special cross section.",
                    reference=f"Schedule C ({'cl. 5' if label.startswith('Truck') else 'cl. 6.1'})",
                    category="Cross-Document Consistency")
        out.check("SC-05", f"{label} vs cutting sections", sc.name,
                  flagged == 0, f"{len(rows)} locations checked, {flagged} flagged")


# --------------------------------------------------------------------------
# Checks on Schedule A
# --------------------------------------------------------------------------

LAND_CATS = r"(Agriculture|Built-up Area|Forest|Wildlife Sanctuary)"


def check_schedule_a(sa, out):
    total_km = re.search(r"over a length of ([\d.]+)\s*km", sa.flat)
    declared_m = round(float(total_km.group(1)) * 1000) if total_km else None

    # Land table
    text, off = sa.slice_between(r"2\.\s*Land\s+The Site of the Project",
                                 r"A\.\s*Built-up")
    rows = parse_range_rows(sa, text, off, rf"(\d+)\s+{LAND_CATS}")
    if rows:
        total = sum(int(r["groups"][0]) for r in rows)
        pages = [r["page"] for r in rows]
        gaps = [(rows[i]["to"], rows[i + 1]["from"]) for i in range(len(rows) - 1)
                if rows[i]["to"] != rows[i + 1]["from"]]
        if declared_m and total != declared_m:
            out.finding("SA-01", "Minor",
                        "Land-use table does not add up to the project length",
                        f"{len(rows)} land-use rows total {total} m against "
                        f"a declared length of {declared_m} m.", [sa.name],
                        pages, {"sum_of_rows_m": total,
                                "declared_m": declared_m},
                        "Rows cover the full project length.",
                        "Correct the table.", reference="Schedule A, Annex I s.2")
        else:
            out.check("SA-01", "Land-use table length", sa.name, True,
                      f"{len(rows)} rows sum to {total} m")
        if gaps:
            out.finding("SA-02", "Minor", "Land-use table has chainage gaps",
                        f"Gaps at {gaps[:3]}", [sa.name], pages,
                        {"gaps": gaps}, "Contiguous rows.", "Correct the table.",
                        reference="Schedule A, Annex I s.2")
        else:
            out.check("SA-02", "Land-use table contiguity", sa.name, True,
                      "No gaps")
        wl = [r for r in rows if r["groups"][1] == "Wildlife Sanctuary"]
        forest = sum(int(r["groups"][0]) for r in rows
                     if r["groups"][1] == "Forest")
        wl_len = sum(int(r["groups"][0]) for r in wl)
        iv_text, iv_off = sa.slice_between(r"Annex\s*-\s*IV", r"Appendix A-II")
        if wl and not re.search(r"wild\s*life|sanctuary|protected area", iv_text, re.I):
            out.finding(
                "SA-03", "Major",
                "Wildlife-sanctuary stretches are not addressed in the clearance statement",
                f"The land table shows {wl_len} m of Wildlife Sanctuary in "
                f"{len(wl)} stretches (and {forest} m of Forest), but "
                "Annex IV mentions only forest clearance and states that "
                "environmental clearance is not required.",
                [sa.name], sorted({r["page"] for r in wl} | {sa.page_at(iv_off)}),
                {"wildlife_sanctuary_m": wl_len,
                 "stretches": [f"{r['from']}-{r['to']}" for r in wl],
                 "forest_m": forest},
                "Clearance requirements stated for every protected-area stretch.",
                "Confirm whether wildlife / eco-sensitive-zone clearance is "
                "required and state it in Annex IV and Schedule A cl. 1.6.",
                reference="Schedule A, Annex I s.2 (Land) and Annex IV",
                category="Cross-Document Consistency")
        else:
            out.check("SA-03", "Protected-area clearance stated", sa.name,
                      True, "Clearance text covers protected areas")

    # Right of way table
    text, off = sa.slice_between(r"Right of Way \(RoW\)\s+The existing",
                                 r"PROW is attached")
    rows = parse_range_rows(sa, text, off, r"(\d+)\s+(\d+)")
    if rows and declared_m:
        total = sum(int(r["groups"][0]) for r in rows)
        if total != declared_m:
            out.finding("SA-04", "Minor", "RoW table does not add up to project length",
                        f"RoW rows total {total} m against {declared_m} m.",
                        [sa.name], [r["page"] for r in rows],
                        {"sum_of_rows_m": total, "declared_m": declared_m},
                        "Rows cover the full length.", "Correct the table.",
                        reference="Schedule A, Annexure II")
        else:
            out.check("SA-04", "RoW table length", sa.name, True,
                      f"{len(rows)} rows sum to {total} m")
        bad = rows_arithmetic(rows)
        if bad:
            for r, s, c in bad:
                out.finding("SA-04", "Minor", "RoW row length inconsistent",
                            f"Row {r['serial']} states {s} m; chainages give {c} m.",
                            [sa.name], [r["page"]], {"row": r["serial"]},
                            "to minus from.", "Correct the row.",
                            reference="Schedule A, Annexure II")

    # Carriageway table
    text, off = sa.slice_between(r"3\.\s*Carriageway\s+The existing road",
                                 r"4\.\s*Major Bridges")
    pattern = re.compile(rf"(?<![\d+.])(\d)\s+({CH})\s+({CH})\s+([\d.]+)")
    crow = [(m.group(2), m.group(3), float(m.group(4))) for m in pattern.finditer(text)]
    if crow and declared_m:
        total = round(sum(c[2] for c in crow))
        out.check("SA-05", "Existing carriageway table length", sa.name,
                  total == declared_m, f"{len(crow)} rows sum to {total} m")
        if total != declared_m:
            out.finding("SA-05", "Minor",
                        "Carriageway table does not add up to project length",
                        f"Rows total {total} m against {declared_m} m.",
                        [sa.name], [sa.page_at(off)], {"sum_m": total},
                        "Rows cover the full length.", "Correct the table.",
                        reference="Schedule A, Annex I s.3")

    # Project length consistency
    a = declared_m
    b = re.search(r"expansion of ([\d.]+)\s*km", sa.flat)
    if a and b:
        iv = round(float(b.group(1)) * 1000)
        if iv != a:
            out.finding(
                "SA-06", "Minor", "Project length differs within Schedule A",
                f"Annex I gives {a / 1000:.3f} km; Annex IV gives "
                f"{iv / 1000:.2f} km.", [sa.name],
                [sa.page_at(total_km.start()), sa.page_at(b.start())],
                {"annex_I_km": a / 1000, "annex_IV_km": iv / 1000},
                "One project length.",
                "Use a single length; confirm it also matches the design "
                "chainage range (116+670 to 172+900 = 56.230 km).",
                reference="Schedule A, Annex I s.1 and Annex IV")
        else:
            out.check("SA-06", "Project length consistent", sa.name, True,
                      f"{a / 1000:.3f} km")

    # Structure counts
    stated = {}
    for key, pat in (("minor", r"No\. of Minor Bridges\s+(\d+)"),
                     ("box", r"No\. of Box Culverts\s+(\d+)"),
                     ("pipe", r"No\. of Pipe Culverts\s+(\d+)"),
                     ("syphon", r"No\. of Canal Syphon\s+(\d+)")):
        m = re.search(pat, sa.flat)
        if m:
            stated[key] = (int(m.group(1)), sa.page_at(m.start()))

    mb_text, mb_off = sa.slice_between(r"8\.\s*Minor Bridges\s+The Site",
                                       r"9\.\s*Culverts")
    serials = {int(m.group(1)) for m in
               re.finditer(rf"(?<![\d+.])(\d{{1,2}})\s+{CH}", mb_text)}
    if serials and "minor" in stated:
        listed = len(serials)
        if listed != stated["minor"][0]:
            out.finding(
                "SA-07", "Minor", "Minor-bridge count does not match the list",
                f"Section 10 states {stated['minor'][0]} minor bridges; the "
                f"list in section 8 has {listed} entries.",
                [sa.name], [sa.page_at(mb_off), stated["minor"][1]],
                {"stated": stated["minor"][0], "listed": listed},
                "Stated count equals listed entries.",
                "Correct the count or the list.",
                reference="Schedule A, Annex I s.8 and s.10")
        else:
            out.check("SA-07", "Minor-bridge count", sa.name, True,
                      f"{listed} listed = stated")

    cv_text, cv_off = sa.slice_between(r"9\.\s*Culverts\s+The site",
                                       r"10\.\s*Total number of structures")
    crow = re.findall(rf"\d{{1,3}}\s+{CH}\s+(Pipe|Box) Culvert", cv_text)
    syph = len(re.findall(r"Canal Syphon", cv_text, re.I))
    if crow and stated:
        n_box, n_pipe_all = crow.count("Box"), crow.count("Pipe")
        n_pipe = n_pipe_all - syph
        for key, listed in (("box", n_box), ("pipe", n_pipe), ("syphon", syph)):
            if key in stated and stated[key][0] != listed:
                out.finding(
                    "SA-08", "Minor", f"{key.title()} culvert count does not match the list",
                    f"Section 10 states {stated[key][0]}; the culvert list gives {listed}.",
                    [sa.name], [sa.page_at(cv_off), stated[key][1]],
                    {"stated": stated[key][0], "listed": listed},
                    "Stated count equals listed entries.", "Correct the count.",
                    reference="Schedule A, Annex I s.9 and s.10")
            else:
                out.check("SA-08", f"{key.title()} culvert count", sa.name, True,
                          f"{listed} listed = stated")

    # Appendix A-IV (design vs existing chainage) must hold a table
    m = re.search(r"Appendix\s+A-IV", sa.flat)
    if m:
        tail = sa.flat[m.end():]
        if len(re.findall(CH, tail)) < 2:
            out.finding(
                "SA-09", "Major",
                "Existing-to-design chainage correspondence table is empty",
                "Appendix A-IV carries only its heading. Schedule A is "
                "written in existing chainage while Schedules B, C, D and "
                "the TCS use design chainage, so locations cannot be "
                "cross-referenced without it.",
                [sa.name], [sa.page_at(m.start())],
                {"chainages_found_after_heading": len(re.findall(CH, tail))},
                "A table mapping existing to design chainage.",
                "Insert the correspondence table.",
                reference="Schedule A, Appendix A-IV",
                category="Completeness")
        else:
            out.check("SA-09", "Appendix A-IV populated", sa.name, True,
                      "Table present")


# --------------------------------------------------------------------------
# TCS schedule vs TCS drawings
# --------------------------------------------------------------------------

def check_tcs_drawings(drawing_doc, tcs, refs, out):
    if not (drawing_doc and tcs and refs):
        out.check("TD-01", "TCS schedule vs drawing tables", "TCS", False,
                  "Inputs missing", skipped=True)
        return
    page_text = {p["page_number"]: " ".join(str(p["text"]).split())
                 for p in drawing_doc.pages}
    by_ref = {}
    for s in tcs:
        by_ref.setdefault(s["tcs"], []).append(s)

    row_pat = re.compile(rf"({CH})\s+({CH})\s+(\d+(?:\.\d+)?)")
    mism = 0
    for ref in refs["references"]:
        name, pages = ref["tcs_reference"], ref["pages"]
        sched = by_ref.get(name, [])
        draw_rows = {}
        for pg in pages:
            for m in row_pat.finditer(page_text.get(pg, "")):
                draw_rows[(m.group(1), m.group(2))] = float(m.group(3))
        s_rows = {(s["from"], s["to"]): s["length"] for s in sched}
        if not draw_rows:
            continue
        missing_in_draw = sorted(set(s_rows) - set(draw_rows))
        extra_in_draw = sorted(set(draw_rows) - set(s_rows))
        wrong_len = [(k, s_rows[k], draw_rows[k]) for k in s_rows
                     if k in draw_rows and int(draw_rows[k]) != s_rows[k]]
        if missing_in_draw or extra_in_draw or wrong_len:
            mism += 1
            out.finding(
                "TD-01", "Major",
                f"{name}: schedule and drawing location tables differ",
                f"Rows only in schedule: {missing_in_draw[:4]}; only in "
                f"drawing: {extra_in_draw[:4]}; length mismatches: {wrong_len[:4]}.",
                ["TCS Schedule", drawing_doc.name],
                {drawing_doc.name: pages,
                 "TCS Schedule": sorted({s["page"] for s in sched})},
                {"tcs": name, "only_in_schedule": missing_in_draw,
                 "only_in_drawing": extra_in_draw, "length_mismatch": wrong_len},
                "Identical chainage ranges and lengths in both documents.",
                "Reconcile the schedule with the drawing table.",
                reference=f"{name} location table",
                category="Cross-Document Consistency")
        tot = re.search(r"TOTAL LENGTH\s+(\d+(?:\.\d+)?)",
                        " ".join(page_text.get(pg, "") for pg in pages), re.I)
        if tot and int(float(tot.group(1))) != sum(s_rows.values()):
            mism += 1
            out.finding(
                "TD-02", "Major", f"{name}: drawing total differs from schedule",
                f"Drawing total {tot.group(1)} m; schedule rows sum to "
                f"{sum(s_rows.values())} m.", ["TCS Schedule", drawing_doc.name],
                {drawing_doc.name: pages}, {"tcs": name, "drawing_total": tot.group(1),
                        "schedule_total": sum(s_rows.values())},
                "Equal totals.", "Reconcile.", reference=f"{name}",
                category="Cross-Document Consistency")
    out.check("TD-01", "TCS schedule vs drawing location tables and totals",
              "TCS Schedule, TCS drawings", mism == 0,
              f"{len(refs['references'])} TCS types compared, {mism} mismatched")

    # Width stated in title vs dimension drawn vs schedule description
    w_pat = re.compile(r"(\d+(?:\.\d+)?)\s*M\.?\s+(?:WIDE\s+)?(?:SLIP|SERVICE|CONNECTING)",
                       re.I)
    flagged = 0
    for ref in refs["references"]:
        name, pages = ref["tcs_reference"], ref["pages"]
        text = " ".join(page_text.get(pg, "") for pg in pages)
        title_w = {float(m.group(1)) for m in w_pat.finditer(text)}
        dims = {int(x) for x in re.findall(r"(?<![\d.+])(\d{4,5})(?![\d.+])", text)}
        sched_w = set()
        for s in by_ref.get(name, []):
            for m in re.finditer(r"(\d+(?:\.\d+)?)\s*m\b", s["description"], re.I):
                sched_w.add(float(m.group(1)))
        for w in title_w:
            if int(w * 1000) not in dims:
                flagged += 1
                other = sorted(d for d in dims if d in (5500, 7000, 7500, 10000))
                out.finding(
                    "TD-03", "Major",
                    f"{name}: width in the drawing title is not dimensioned",
                    f"The title states a {w:g} m road but no {int(w * 1000)} "
                    f"mm dimension appears on the drawing; dimensions found "
                    f"include {other}.",
                    [drawing_doc.name], pages,
                    {"tcs": name, "title_width_m": w,
                     "dimensions_found_mm": sorted(dims)[:15]},
                    "Title width equals the dimensioned road width.",
                    "Correct the title or the dimension; check PROW, land "
                    "and quantities that follow from it.",
                    reference=f"{name} drawing",
                    category="Cross-Document Consistency")
        if title_w and sched_w and not (title_w & sched_w):
            flagged += 1
            out.finding(
                "TD-04", "Major",
                f"{name}: road width differs between schedule and drawing",
                f"TCS schedule describes {sorted(sched_w)} m; the drawing "
                f"title states {sorted(title_w)} m.",
                ["TCS Schedule", drawing_doc.name],
                {drawing_doc.name: pages,
                 "TCS Schedule": sorted({x["page"] for x in by_ref[name]})},
                {"tcs": name, "schedule_widths_m": sorted(sched_w),
                 "drawing_title_widths_m": sorted(title_w)},
                "Same width in both documents.", "Reconcile.",
                reference=f"{name}", category="Cross-Document Consistency")
        # single-side in schedule vs both sides in drawing title
        if re.search(r"BOTH\s+SIDE", text, re.I):
            for s in by_ref.get(name, [])[:1]:
                if re.search(r"\bon (LHS|RHS)\b", s["description"], re.I) and \
                        not re.search(r"both", s["description"], re.I):
                    flagged += 1
                    out.finding(
                        "TD-05", "Minor",
                        f"{name}: sides differ between schedule and drawing",
                        f"Schedule: '{s['description']}'. Drawing title: "
                        "slip road on both sides.",
                        ["TCS Schedule", drawing_doc.name],
                        {drawing_doc.name: pages, "TCS Schedule": [s["page"]]},
                        {"tcs": name, "schedule": s["description"]},
                        "Same configuration in both documents.", "Reconcile.",
                        reference=f"{name}",
                        category="Cross-Document Consistency")
    out.check("TD-03", "Road widths: title vs dimension vs schedule",
              "TCS Schedule, TCS drawings", flagged == 0,
              f"{flagged} discrepancies")


# --------------------------------------------------------------------------
# Shared helpers for the extended validators
# --------------------------------------------------------------------------

RAW_DIR = BASE_DIR / "data" / "raw"
SEVERITY_ORDER = {"Critical": 0, "Major": 1, "Minor": 2, "Advisory": 3}


def find_raw(pattern, suffixes=(".xlsx", ".kmz", ".pdf")):
    """Locate a raw input file (any sub-folder of data/raw) by regex on its name."""
    if not RAW_DIR.exists():
        return None
    for path in sorted(RAW_DIR.rglob("*")):
        if path.suffix.lower() in suffixes and \
                re.search(pattern, norm_name(path.stem)):
            return path
    return None


def save_result(out, filename, validation_type, documents):
    """Sort findings, number them with a prefix and write the JSON file."""
    out.findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["rule_id"]))
    prefix = Path(filename).stem.split("_")[0].upper()[:3]
    for i, f in enumerate(out.findings, 1):
        f["finding_id"] = f"{prefix}-{i:03d}"
    summary = {s: sum(f["severity"] == s for f in out.findings)
               for s in SEVERITY_ORDER}
    result = {
        "project": "NH-753B",
        "validation_type": validation_type,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "documents_checked": documents,
        "checks_run": out.checks,
        "checks_passed": sum(c["result"] == "PASS" for c in out.checks),
        "checks_failed": sum(c["result"] == "FAIL" for c in out.checks),
        "checks_skipped": sum(c["result"] == "SKIPPED" for c in out.checks),
        "severity_summary": summary,
        "findings": out.findings,
        "limitation": (
            "Rules read extracted file contents. Findings are review aids: "
            "each must be confirmed against the source by a qualified "
            "engineer."),
    }
    OBS_DIR.mkdir(parents=True, exist_ok=True)
    (OBS_DIR / filename).write_text(
        json.dumps(result, indent=4, ensure_ascii=False), encoding="utf-8")
    print(f"Checks run: {len(out.checks)} (pass {result['checks_passed']}, "
          f"fail {result['checks_failed']}, skipped {result['checks_skipped']})")
    print(f"Findings: {len(out.findings)}  {summary}")
    for f in out.findings:
        print(f"  {f['finding_id']} [{f['severity']}] {f['rule_id']}: {f['title']}")
    return result


def design_speed_sections(sd):
    """(from_m, to_m) of the 80 km/h stretches listed in Schedule D Annexure II."""
    text, off = sd.slice_between(r"Deviation in Design Speed", r"\Z")
    rows = parse_range_rows(sd, text, off, r"(\d+)\s+(\d+)\s*km/h")
    return [(ch2m(r["from"]), ch2m(r["to"])) for r in rows]


def load_tcs_sections():
    path = OBS_DIR / "tcs_sections.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def load_json(path):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def main():
    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - SCHEDULE CONSISTENCY VALIDATION")
    print("=" * 65)

    paths = {
        "A": find_processed(r"\bschedule a\b"),
        "C": find_processed(r"\bschedule c\b"),
        "D": find_processed(r"\bschedule d\b"),
        "TCS drawing": find_processed(r"\btcs\b(?!.*schedule)"),
    }
    docs = {k: Doc(v) for k, v in paths.items() if v}
    tcs = load_json(OBS_DIR / "tcs_sections.json")
    refs = load_json(OBS_DIR / "drawing_references.json")

    out = Collector()
    for key, fn in (("D", lambda d: (check_design_speed_table(d["D"], out),
                                     check_manual_reference(d["D"], out))),
                    ("C", lambda d: check_tree_table(d["C"], out)),
                    ("A", lambda d: check_schedule_a(d["A"], out))):
        if key in docs:
            fn(docs)
        else:
            out.check(f"SKIP-{key}", f"Schedule {key} checks", "-", False,
                      f"Schedule {key} not found in data/processed", skipped=True)
    if "C" in docs and "D" in docs:
        check_circular_dates(docs["C"], docs["D"], out)
    if "C" in docs:
        check_toll_and_facilities(docs["C"], tcs, out)
    check_tcs_drawings(docs.get("TCS drawing"), tcs, refs, out)

    order = {"Critical": 0, "Major": 1, "Minor": 2, "Advisory": 3}
    out.findings.sort(key=lambda f: (order[f["severity"]], f["rule_id"]))
    for i, f in enumerate(out.findings, 1):
        f["finding_id"] = f"SCV-{i:03d}"

    summary = {s: sum(f["severity"] == s for f in out.findings) for s in order}
    result = {
        "project": "NH-753B",
        "validation_type": "Schedule consistency and cross-document validation",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "documents_checked": {k: v.name for k, v in paths.items() if v},
        "checks_run": out.checks,
        "checks_passed": sum(c["result"] == "PASS" for c in out.checks),
        "checks_failed": sum(c["result"] == "FAIL" for c in out.checks),
        "checks_skipped": sum(c["result"] == "SKIPPED" for c in out.checks),
        "severity_summary": summary,
        "findings": out.findings,
        "limitation": (
            "Rules read extracted PDF text. Table parsing can fail on "
            "unusual layouts (see checks marked SKIPPED). Findings are "
            "review aids: each must be confirmed against the source page "
            "by a qualified engineer."),
    }
    OBS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(result, indent=4, ensure_ascii=False),
                           encoding="utf-8")

    print(f"Checks run: {len(out.checks)} "
          f"(pass {result['checks_passed']}, fail {result['checks_failed']}, "
          f"skipped {result['checks_skipped']})")
    print(f"Findings: {len(out.findings)}  {summary}")
    for f in out.findings:
        print(f"  {f['finding_id']} [{f['severity']}] {f['rule_id']}: {f['title']}")
    print(f"\nSaved to: {OUTPUT_FILE}")
    print("SCHEDULE CONSISTENCY VALIDATION COMPLETED")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nSCHEDULE CONSISTENCY VALIDATION FAILED: {error}")
        raise SystemExit(1)
