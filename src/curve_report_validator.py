"""
HighwayGuard AI - Curve report validator (horizontal and vertical curves)

Cross-checks Curve_Reports_NH-753B.xlsx against Schedule D (design speed
sections) and Schedule C (curve signs). Minimum radius and minimum K are taken
from the workbook's own reference columns / K table - no values are assumed.

Output: outputs/observations/curve_findings.json
"""

import re
import sys

import numpy as np
import pandas as pd

from schedule_consistency_validator import (
    Collector, Doc, find_processed, find_raw, save_result,
    design_speed_sections
)


def station(value):
    m = re.match(r"\s*(\d+)\+([\d.]+)", str(value))
    return int(m.group(1)) * 1000 + float(m.group(2)) if m else np.nan


def number(value):
    m = re.match(r"\s*([\d.]+)", str(value))
    return float(m.group(1)) if m else np.nan


def sheet(xl, name):
    for s in xl.sheet_names:
        if s.strip().lower() == name.lower():
            return xl.parse(s, header=0)
    return None


def fmt(m):
    return f"{int(m // 1000)}+{int(round(m % 1000)):03d}"


def merge(intervals):
    intervals.sort()
    out = []
    for a, b in intervals:
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def main():
    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - CURVE REPORT VALIDATION")
    print("=" * 65)
    out = Collector("Geometric Design")
    path = find_raw(r"curve report", (".xlsx",))
    if not path:
        out.check("CV-00", "Curve report present", "-", False,
                  "No curve report in data/raw", skipped=True)
        save_result(out, "curve_findings.json", "Curve report validation", {})
        return
    src = path.name
    xl = pd.ExcelFile(path)
    hcr, vcr, ktab = sheet(xl, "HCR Data"), sheet(xl, "VCR DATA"), sheet(xl, "K Values")

    sd_path = find_processed(r"\bschedule d\b")
    sc_path = find_processed(r"\bschedule c\b")
    sd = Doc(sd_path) if sd_path else None
    sc = Doc(sc_path) if sc_path else None
    sections80 = design_speed_sections(sd) if sd else []

    # ---------------- horizontal curves ----------------
    h = hcr.copy()
    h["s"] = h["Start Station"].map(station)
    h["e"] = h["End Station"].map(station)
    h["V"] = h["Design Speed"].map(number)
    h["R"] = h["Radius"].map(number)
    h["minR"] = h["Minimum Radius"].map(number)
    h = h[h["e"] > h["s"]]

    both = h[h["R"].notna() & h["minR"].notna()]
    bad = both[both["R"] < both["minR"]]
    if len(bad):
        out.finding(
            "CV-01", "Major", "Horizontal curve radius below the minimum radius",
            f"{len(bad)} curves have a radius below the minimum radius stated in "
            "the same table.", [src], [], {"curves": [
                {"start": r["Start Station"], "radius": r["R"], "minimum": r["minR"]}
                for _, r in bad.head(5).iterrows()]},
            "Radius not less than the minimum radius for the design speed.",
            "Review the curve geometry.", reference="Curve report, sheet HCR Data")
    else:
        out.check("CV-01", "Curve radius vs minimum radius (workbook table)", src, True,
                  f"{len(both)} curves checked, none below minimum")

    # ---------------- design speed vs Schedule D ----------------
    if sections80:
        def overlap80(a, b):
            return sum(max(0, min(b, y) - max(a, x)) for x, y in sections80)

        mism = []
        for _, r in h.iterrows():
            length = r.e - r.s
            o = overlap80(r.s, r.e)
            bad_len = (length - o) if r.V == 80 else o
            if bad_len > 1:
                mism.append((r.s, r.e, int(r.V), bad_len))
        len80_hcr = float((h.e - h.s)[h.V == 80].sum())
        len80_sd = sum(b - a for a, b in sections80)
        stretches = merge([[a, b] for a, b, _, _ in mism])
        big = sorted(((a, b) for a, b in stretches if b - a >= 100),
                     key=lambda t: t[0] - t[1])[:8]
        total_mis = sum(m[3] for m in mism)
        if total_mis > 100:
            out.finding(
                "CV-02", "Major",
                "Design speed in the curve report disagrees with Schedule D",
                f"Schedule D Annexure II lists {len(sections80)} stretches at 80 km/h "
                f"({len(sections80) and round(len80_sd)} m); the horizontal curve "
                f"report carries 80 km/h on {len80_hcr:.0f} m. The two disagree on "
                f"about {total_mis:.0f} m in {len(stretches)} stretches, e.g. "
                + "; ".join(f"{fmt(a)}-{fmt(b)}" for a, b in big[:4]) + ".",
                [src, sd.name], {sd.name: [11]},
                {"schedule_d_80kmph_m": round(len80_sd),
                 "curve_report_80kmph_m": round(len80_hcr),
                 "disagreement_m": round(total_mis),
                 "largest_stretches": [f"{fmt(a)}-{fmt(b)}" for a, b in big]},
                "One design speed per chainage in every document.",
                "Reconcile Annexure II with the alignment design speeds, then check "
                "the K values, superelevation and widening derived from them.",
                reference="Schedule D, Annexure II; Curve report, HCR Data",
                category="Cross-Document Consistency")
        else:
            out.check("CV-02", "Design speed: curve report vs Schedule D", src, True,
                      "No material disagreement")

    # ---------------- vertical curves ----------------
    v = vcr.copy()
    v["s"] = v["PVI Station"].map(station)
    v["V"] = v["Design Speed"].map(number)
    v["K"] = pd.to_numeric(v["K Value"], errors="coerce")
    v = v[v["Profile Curve Type"].isin(["Crest", "Sag"])].copy()
    ssd = "Minimum K for Stopping Sight Distance"
    psd = "Minimum K for Passing Sight Distance"
    hsd = "Minimum K for Headlight Sight Distance"
    v["minK"] = np.where(v["Profile Curve Type"] == "Crest", v[psd], v[hsd])
    low = v[v["K"] < v["minK"] - 1e-6]
    if len(low):
        out.finding(
            "CV-03", "Major", "Vertical curve K value below the minimum K",
            f"{len(low)} vertical curves have K below the minimum K in the table.",
            [src], [], {"curves": [
                {"pvi": r["PVI Station"], "K": r["K"], "minimum": r["minK"]}
                for _, r in low.head(5).iterrows()]},
            "K not less than the minimum K.", "Review the profile.",
            reference="Curve report, sheet VCR DATA")
    else:
        out.check("CV-03", "Vertical curve K vs minimum K (workbook table)", src, True,
                  f"{len(v)} vertical curves checked, none below minimum")

    # label check: 'Passing' column vs the workbook's own K Values table
    if ktab is not None:
        kt = ktab.copy()
        kt.columns = [str(c) for c in kt.columns]
        speed_col = kt.columns[0]
        isd_col = next((c for c in kt.columns if "Intermediate" in c and "Summit" in c), None)
        osd_col = next((c for c in kt.columns if "Overtaking" in c and "Summit" in c), None)
        if isd_col and osd_col:
            kt["sp"] = pd.to_numeric(kt[speed_col], errors="coerce")
            lookup = {int(r.sp): (pd.to_numeric(r[isd_col], errors="coerce"),
                                  pd.to_numeric(r[osd_col], errors="coerce"))
                      for _, r in kt.dropna(subset=["sp"]).iterrows()}
            crest = v[v["Profile Curve Type"] == "Crest"]
            matches_isd = sum(1 for _, r in crest.iterrows()
                              if int(r.V) in lookup and abs(r[psd] - lookup[int(r.V)][0]) < 0.01)
            if len(crest) and matches_isd == len(crest):
                out.finding(
                    "CV-04", "Advisory",
                    "Crest-curve column labelled 'Passing Sight Distance' holds the intermediate-sight-distance K",
                    f"In {len(crest)} crest curves the column "
                    "'Minimum K for Passing Sight Distance' equals the Summit-curve "
                    "Intermediate Sight Distance K in the workbook's K Values sheet "
                    f"(e.g. {lookup[100][0]:g} at 100 km/h), not the Overtaking value "
                    f"({lookup[100][1]:g}).",
                    [src], [], {"crest_curves": len(crest),
                                "example_100kmph": {"column_value": lookup[100][0],
                                                   "overtaking_value": lookup[100][1]}},
                    "Column heading matches the sight-distance criterion used.",
                    "Relabel the column. Schedule D deviation 7 states that "
                    "Intermediate Sight Distance governs the vertical profile.",
                    reference="Curve report, VCR DATA and K Values; Schedule D Annexure I deviation 7")

    if sections80:
        wrong = []
        for _, r in v.iterrows():
            sd_speed = 80 if any(a <= r.s < b for a, b in sections80) else 100
            if r.V == 80 and sd_speed == 100:
                wrong.append(r["PVI Station"])
        if wrong:
            out.finding(
                "CV-05", "Minor",
                "Vertical curves use 80 km/h where Schedule D shows 100 km/h",
                f"{len(wrong)} of {len(v)} vertical curves are designed for "
                f"80 km/h at PVIs outside the Schedule D Annexure II 80 km/h "
                f"stretches (e.g. {', '.join(wrong[:3])}).",
                [src, sd.name], {sd.name: [11]},
                {"pvi_stations": wrong},
                "Vertical curve design speed equals the Schedule D design speed.",
                "Reconcile with Annexure II (see CV-02).",
                reference="Curve report, VCR DATA; Schedule D Annexure II",
                category="Cross-Document Consistency")
        else:
            out.check("CV-05", "Vertical curve design speed vs Schedule D", src,
                      True, "consistent")

    # ---------------- curve signs vs Schedule C ----------------
    if sc is not None:
        arcs = []
        seen = set()
        for _, r in hcr.iterrows():
            t = r["Type"]
            if t == "Curve":
                rad = number(r["Radius"])
                if rad == rad:
                    arcs.append(rad)
            elif t == "Spiral-Curve-Spiral":
                key = r["Number"]
                rad = number(r.get("Radius out"))
                if key not in seen and rad == rad:
                    seen.add(key)
                    arcs.append(rad)
        n_lt300 = sum(1 for a in arcs if a < 300)
        m_sign = re.search(r"Left/Right Curve (\d+)", sc.flat)
        m_ind = re.search(r"Roadway Indicators (\d+)", sc.flat)
        signs = int(m_sign.group(1)) if m_sign else None
        out.check("CV-06", "Curves with radius < 300 m vs Schedule C curve signs", src,
                  True if signs is None else signs >= n_lt300,
                  f"{n_lt300} curves with R<300 m of {len(arcs)}; "
                  f"Schedule C: {signs} curve signs, "
                  f"{m_ind.group(1) if m_ind else '-'} roadway indicators")
        if signs is not None and signs < n_lt300:
            out.finding(
                "CV-06", "Minor", "Fewer curve warning signs than sharp curves",
                f"The curve report has {n_lt300} curves with radius below 300 m; "
                f"Schedule C allows {signs} left/right curve signs.",
                [src, sc.name], {sc.name: [sc.page_at(m_sign.start())]},
                {"curves_below_300m": n_lt300, "curve_signs": signs},
                "At least one sign per curve with radius below 300 m.",
                "Check the signage plan.", reference="Schedule C, cl. 3.2 (Cautionary signs)",
                category="Cross-Document Consistency")

    save_result(out, "curve_findings.json", "Curve report validation",
                {"curve_report": src})
    print("CURVE REPORT VALIDATION COMPLETED")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nCURVE REPORT VALIDATION FAILED: {error}")
        raise SystemExit(1)
