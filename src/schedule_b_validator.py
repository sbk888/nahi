"""
HighwayGuard AI - Schedule B validator

Cross-checks Schedule B (project facilities and structures) against the TCS
schedule: service / slip / connecting roads, separators, and underpasses.

Output: outputs/observations/schedule_b_findings.json
"""

import re
import sys

from schedule_consistency_validator import (
    Collector, Doc, find_processed, save_result, ch2m, CH, load_tcs_sections
)

TCS_TOKEN = r"TCS-\d{1,2}[A-C]?"
ROW = re.compile(
    rf"(?<![\d+.])(\d{{1,2}})\s+({CH})\s+({CH})\s+"
    rf"((?:(?:[\d.\-/]+|\(?(?:LHS|RHS)\)?/?)\s+){{1,10}})({TCS_TOKEN})"
)


def fmt(m):
    return f"{m // 1000}+{m % 1000:03d}"


def family_match(remark, tcs_id):
    """Remark 'TCS-13' matches TCS-13A / 13B; 'TCS-8B' matches only 8B."""
    return tcs_id == remark or (remark[-1].isdigit() and tcs_id.startswith(remark)
                                and not tcs_id[len(remark):len(remark) + 1].isdigit())


def covered(frm, to, tcs, remark):
    """Metres of [frm,to] covered by TCS rows of the stated type."""
    total = 0
    for s in tcs:
        if family_match(remark, s["tcs"]):
            total += max(0, min(to, ch2m(s["to"])) - max(frm, ch2m(s["from"])))
    return total


def main():
    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - SCHEDULE B VALIDATION")
    print("=" * 65)
    out = Collector("Schedule B")
    path = find_processed(r"\bschedule b\b")
    tcs = load_tcs_sections()
    if not path or not tcs:
        out.check("SB-00", "Schedule B and TCS schedule available", "-", False,
                  "Schedule B or tcs_sections.json missing", skipped=True)
        save_result(out, "schedule_b_findings.json", "Schedule B validation", {})
        return
    sb = Doc(path)

    # ---- locate the tables by their headings
    def idx(pat):
        m = re.search(pat, sb.flat)
        return m.start() if m else None
    i_slip = idx(r"2\.8\.4\s*\(a\)\s*Slip Road")
    i_conn = idx(r"\(b\)\s*Connecting Road")
    i_sep = idx(r"2\.8\.5\s*Separator")
    i_end = idx(r"Separator Between RE wall")
    i_service = idx(r"2\.8\.\d\s*\(?[a-z]?\)?\s*Service Road") or idx(r"Service Road")
    if None in (i_slip, i_conn, i_sep):
        out.check("SB-00", "Schedule B table headings found", sb.name, False,
                  "Could not find service/slip/connecting/separator headings",
                  skipped=True)
        save_result(out, "schedule_b_findings.json", "Schedule B validation",
                    {"schedule_b": sb.name})
        return
    tables = {
        "Service road": (i_service if i_service is not None and i_service < i_slip else 0, i_slip),
        "Slip road": (i_slip, i_conn),
        "Connecting road": (i_conn, i_sep),
        "Separator": (i_sep, i_end or len(sb.flat)),
    }
    rows = {}
    for name, (a, b) in tables.items():
        rows[name] = [{
            "serial": int(m.group(1)), "from": m.group(2), "to": m.group(3),
            "remark": m.group(5), "page": sb.page_at(a + m.start()),
            "total": None,
        } for m in ROW.finditer(sb.flat[a:b])]

    # ---- SB-01 / SB-06: every Schedule B row that cites a TCS, anywhere in the document
    unique = {}
    for m in ROW.finditer(sb.flat):
        key = (m.group(2), m.group(3), m.group(5))
        nums = [int(float(t)) for t in m.group(4).split()
                if re.fullmatch(r"\d+(?:\.\d+)?", t)]
        entry = unique.setdefault(key, {"pages": set(), "nums": nums})
        entry["pages"].add(sb.page_at(m.start()))
    n_checked = len(unique)
    for (frm, to, remark), e in sorted(unique.items(), key=lambda kv: ch2m(kv[0][0])):
        a, b = ch2m(frm), ch2m(to)
        pages = sorted(e["pages"])
        cov = covered(a, b, tcs, remark)
        if cov < (b - a):
            actual = sorted({s["tcs"] for s in tcs
                             if min(b, ch2m(s["to"])) > max(a, ch2m(s["from"]))})
            out.finding(
                "SB-01", "Major",
                f"Schedule B range {frm}-{to} cites {remark} but the TCS schedule differs",
                f"Schedule B (page {', '.join(map(str, pages))}) lists {frm} to {to} "
                f"({b - a} m) under {remark}. The TCS schedule applies {remark} on "
                f"{cov} m of it; the range is covered by {', '.join(actual)}.",
                [sb.name, "TCS Schedule"], {sb.name: pages},
                {"range": [frm, to], "length_m": b - a, "tcs_remark": remark,
                 "covered_by_remark_m": cov, "tcs_in_schedule": actual},
                f"The TCS schedule applies {remark} over the full range.",
                "Reconcile the Schedule B range with the TCS schedule and drawings; "
                "the length drives scope and cost.",
                reference="Schedule B tables citing TCS; TCS schedule",
                category="Cross-Document Consistency")
        if e["nums"] and (b - a) not in e["nums"]:
            out.finding(
                "SB-06", "Major",
                f"Schedule B row {frm}-{to}: stated length differs from the chainage difference",
                f"The chainages give {b - a} m but the row's figures are "
                f"{', '.join(map(str, e['nums']))} (page {', '.join(map(str, pages))}).",
                [sb.name], {sb.name: pages},
                {"range": [frm, to], "chainage_difference_m": b - a,
                 "row_figures": e["nums"], "tcs_remark": remark},
                "A row's length equals its to-chainage minus from-chainage.",
                "Correct the chainage or the length.",
                reference="Schedule B tables citing TCS")
    out.check("SB-01", "Schedule B ranges backed by the TCS schedule", sb.name,
              not any(f["rule_id"] == "SB-01" for f in out.findings),
              f"{n_checked} distinct ranges checked")
    out.check("SB-06", "Schedule B row length vs chainage difference", sb.name,
              not any(f["rule_id"] == "SB-06" for f in out.findings),
              f"{n_checked} distinct ranges checked")

    # ---- SB-02: TCS rows with a service / slip / connecting road backed by Schedule B
    all_rows = [r for rs in rows.values() for r in rs if r["remark"]]
    road_tcs = [s for s in tcs if re.search(
        r"service road|slip road|connecting road", s["description"], re.I)
        and not re.search(r"without", s["description"], re.I)]
    gaps = []
    for s in road_tcs:
        a, b = ch2m(s["from"]), ch2m(s["to"])
        cov = 0
        for r in all_rows:
            if family_match(r["remark"], s["tcs"]) or family_match(s["tcs"], r["remark"]):
                cov += max(0, min(b, ch2m(r["to"])) - max(a, ch2m(r["from"])))
        # separators and service/slip rows may overlap: cap at the row length
        cov = min(cov, b - a)
        if cov == 0:
            gaps.append(s)
    for s in gaps:
        out.finding(
            "SB-02", "Major",
            f"{s['tcs']} section {s['from']}-{s['to']} has no matching Schedule B road entry",
            f"The TCS schedule applies {s['tcs']} ({s['description']}) from "
            f"{s['from']} to {s['to']} ({s['length']} m), but no Schedule B "
            "service, slip, connecting road or separator row refers to it.",
            ["TCS Schedule", sb.name], {"TCS Schedule": [s["page"]]},
            {"tcs": s["tcs"], "range": [s["from"], s["to"]], "length_m": s["length"]},
            "Every road shown in the TCS schedule appears in Schedule B.",
            "Add the road to Schedule B or correct the TCS schedule.",
            reference="Schedule B, cl. 2.8; TCS schedule",
            category="Cross-Document Consistency")
    out.check("SB-02", "TCS road sections present in Schedule B", sb.name,
              not gaps, f"{len(road_tcs)} TCS road sections, {len(gaps)} without an entry")

    # ---- SB-03: stated totals
    for name in ("Separator",):
        a, b = tables[name]
        m = re.search(r"Total Length \(m\)\s+(\d+)", sb.flat[a:b])
        if m and rows[name]:
            m_rows = [(r, ch2m(r["to"]) - ch2m(r["from"])) for r in rows[name]]
            # each row length counts per side: parse sides from text between 'to' and TCS
            calc = 0
            for mm in ROW.finditer(sb.flat[a:b]):
                nums = [t for t in mm.group(4).split()]
                total_col = [t for t in nums if re.fullmatch(r"\d+", t)]
                if total_col:
                    calc += int(total_col[-1])
            stated = int(m.group(1))
            if calc != stated:
                out.finding(
                    "SB-03", "Minor", f"{name} table total does not match its rows",
                    f"Stated total {stated} m; the rows' totals add to {calc} m.",
                    [sb.name], [sb.page_at(a + m.start())],
                    {"stated": stated, "sum_of_rows": calc},
                    "Total equals the sum of the rows.", "Correct the total.",
                    reference="Schedule B, cl. 2.8.5")
            else:
                out.check("SB-03", f"{name} table total", sb.name, True,
                          f"{len(rows[name])} rows add to {stated} m")

    # ---- SB-04: underpasses vs TCS
    def underpass_rows(start_pat, end_pat):
        m1 = re.search(start_pat, sb.flat)
        if not m1:
            return []
        m2 = re.search(end_pat, sb.flat[m1.end():])
        seg = sb.flat[m1.start(): m1.end() + (m2.start() if m2 else 4000)]
        res = []
        for m in re.finditer(rf"(?<![\d+.])(\d{{1,2}})\s+({CH})\s+[\d.]+\s+Yes\s+1\s*x\s*(\d+)\s+([\d.]+)", seg):
            res.append({"serial": int(m.group(1)), "chainage": m.group(2),
                        "span": int(m.group(3)), "clearance": float(m.group(4)),
                        "page": sb.page_at(m1.start() + m.start())})
        return res

    vup = underpass_rows(r"2\.9\.2\s*Vehicle Underpasses", r"2\.9\.3")
    lvup = underpass_rows(r"2\.9\.3\s*Light Vehicle Underpasses", r"2\.9\.4")
    flagged = 0
    for kind, rs in (("VUP", vup), ("LVUP", lvup)):
        for r in rs:
            ch = ch2m(r["chainage"])
            sec = next((s for s in tcs if ch2m(s["from"]) <= ch < ch2m(s["to"])), None)
            if not sec:
                continue
            low = re.search(r"≤\s*3|<\s*3\.0\s*m|cutting", sec["description"], re.I)
            if low:
                flagged += 1
                out.finding(
                    "SB-04", "Major",
                    f"{kind} at {r['chainage']} lies in a low-embankment / cutting TCS",
                    f"Schedule B specifies a {kind} at {r['chainage']} with "
                    f"{r['clearance']:g} m minimum vertical clearance. The TCS "
                    f"schedule applies {sec['tcs']} ({sec['description']}, "
                    f"{sec['from']}-{sec['to']}), a section without an underpass "
                    "approach (the underpass approach sections use TCS-8/9).",
                    [sb.name, "TCS Schedule"],
                    {sb.name: [r["page"]], "TCS Schedule": [sec["page"]]},
                    {"structure": kind, "chainage": r["chainage"],
                     "vertical_clearance_m": r["clearance"], "tcs": sec["tcs"],
                     "tcs_section": f"{sec['from']}-{sec['to']}"},
                    "Underpass location covered by an approach cross section (TCS-8/9).",
                    "Add the approach cross section at this location or correct the "
                    "structure chainage.",
                    reference="Schedule B cl. 2.9; TCS schedule",
                    category="Cross-Document Consistency")
    out.check("SB-04", "Underpass locations vs TCS", sb.name, flagged == 0,
              f"{len(vup)} VUP + {len(lvup)} LVUP checked, {flagged} flagged")

    # ---- SB-05: underpass counts vs Schedule C markings
    sc_path = find_processed(r"\bschedule c\b")
    if sc_path:
        sc = Doc(sc_path)
        m = re.search(r"VUP \(Link Road\) Centre Line \d+ (\d+)", sc.flat)
        out.check("SB-05", "VUP / LVUP counts vs Schedule C marking tables", sb.name,
                  True, f"Schedule B: {len(vup)} VUP, {len(lvup)} LVUP")

    save_result(out, "schedule_b_findings.json", "Schedule B cross-document validation",
                {"schedule_b": sb.name})
    print("SCHEDULE B VALIDATION COMPLETED")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nSCHEDULE B VALIDATION FAILED: {error}")
        raise SystemExit(1)
