"""
HighwayGuard AI - Cost estimate validator

Checks the cost estimate workbook for (1) recap labels that disagree with their
formulas, (2) quantity x rate arithmetic on the abstract sheets, and
(3) quantities against Schedules B and C.

Output: outputs/observations/estimate_findings.json
"""

import re
import sys

import openpyxl

from schedule_consistency_validator import (
    Collector, Doc, find_processed, find_raw, save_result, ch2m, CH
)


def sheet_by_name(wb, name):
    for s in wb.sheetnames:
        if s.strip().lower() == name.lower():
            return wb[s]
    return None


def rows_of(ws, max_col=12):
    return list(ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=max_col,
                             values_only=True))


# ---------------------------------------------------------------------------
# CE-01 / CE-05: recap sheet - labels vs formulas
# ---------------------------------------------------------------------------

def check_recap(wb_f, wb_v, src, out):
    wf, wv = sheet_by_name(wb_f, "RECAP (HAM)"), sheet_by_name(wb_v, "RECAP (HAM)")
    if wf is None or wv is None:
        out.check("CE-01", "Recap labels vs formulas", src, False,
                  "Sheet 'RECAP (HAM)' not found", skipped=True)
        return
    label, formula, value = {}, {}, {}
    for r in range(1, 70):
        l = wv.cell(r, 2).value
        if l:
            label[r] = " ".join(str(l).split())
            formula[r] = wf.cell(r, 3).value
            value[r] = wv.cell(r, 3).value

    def row_like(pattern):
        return next((r for r, l in label.items() if re.search(pattern, l, re.I)), None)

    def refs(f):
        return {int(m) for m in re.findall(r"\bC(\d+)\b", str(f))} if f else set()

    r_civil = row_like(r"^Total Civil Cost:")
    r_A = row_like(r"^Total Civil Cost incl\. labour cess")
    r_B = row_like(r"^Total Estimated Civil Construction Cost with GST")
    page_note = "RECAP (HAM)"

    # base of '% on (A)' rows
    wrong_base = []
    for r, l in label.items():
        if re.search(r"(on|of)\s+\(A\)", l) and "Debt" not in l and r_A:
            if r_A not in refs(formula[r]) and formula[r] is not None:
                wrong_base.append(r)
    # debt rows: label says 70 percent of (A)
    for r, l in label.items():
        if re.search(r"Debt \(70% of \(A\)\)|on Debt", l) and r_A and r_civil:
            f = formula[r]
            if f and r_A not in refs(f) and r_civil in refs(f):
                wrong_base.append(r)
    for r in sorted(set(wrong_base)):
        v = value[r]
        diff = None
        if r_A and r_civil and isinstance(v, (int, float)):
            vc, va = value[r_civil], value[r_A]
            if vc and va:
                diff = v * (va / vc - 1)
        out.finding(
            "CE-01", "Major" if diff and abs(diff) > 1e6 else "Minor",
            f"Recap line '{label[r][:60]}' is calculated on a different base from its label",
            f"The label says the base is (A) 'Total Civil Cost incl. labour cess & "
            f"utility shifting' (row {r_A}), but the formula {formula[r]} uses row "
            f"{r_civil} 'Total Civil Cost'."
            + (f" On base (A) the line would be Rs {v + diff:,.0f} instead of "
               f"Rs {v:,.0f} (difference Rs {diff:,.0f})." if diff else ""),
            [src], [], {"sheet": page_note, "row": r, "label": label[r],
                        "formula": str(formula[r]), "value_rs": v,
                        "difference_rs": round(diff) if diff else None},
            "The formula references the base named in its label.",
            "Confirm the intended base and correct the label or the formula.",
            reference=f"Cost estimate, {page_note} row {r}")
    out.check("CE-01", "Recap '% on (A)' lines use base (A)", src, not wrong_base,
              f"{len(wrong_base)} lines use another base")

    # totals whose label lists components that the formula does not add
    def label_vs_formula(label_pat, forbidden_row, name, note):
        r = row_like(label_pat)
        if r and forbidden_row and forbidden_row in refs(formula[r]):
            out.finding(
                "CE-02", "Advisory", name, note.format(row=r),
                [src], [], {"sheet": page_note, "row": r, "label": label[r],
                            "formula": str(formula[r])},
                "Label and formula list the same components.",
                "Align the label with the formula.",
                reference=f"Cost estimate, {page_note} row {r}")

    label_vs_formula(
        r"^Total Estimated Project Cost \(A\+ii\+iii\+iv\)", r_B,
        "Recap total (C) label lists (A) but the formula adds (B)",
        "Row {row} is labelled (A+ii+iii+iv) but its formula adds row "
        f"{r_B} '(B) Total Estimated Civil Construction Cost with GST', not row "
        f"{r_A} (A), so GST is included in (C).")
    r_tot = row_like(r"^Total Project Cost \(B\+C\+D\+E\)")
    r_C = row_like(r"^Total Estimated Project Cost \(A\+ii")
    if r_tot and r_B and r_B not in refs(formula[r_tot]):
        out.finding(
            "CE-02", "Advisory",
            "Total Project Cost label lists (B) but the formula does not add it",
            f"Row {r_tot} is labelled (B+C+D+E); its formula {formula[r_tot]} adds "
            f"only (C)+(D)+(E). (C) already contains (B), so the formula avoids "
            "double counting but the label reads as if (B) were added again.",
            [src], [], {"sheet": page_note, "row": r_tot, "formula": str(formula[r_tot])},
            "Label and formula list the same components.",
            "Correct the label to (C+D+E).",
            reference=f"Cost estimate, {page_note} row {r_tot}")

    # escalation: label 'p.a.' but formula multiplies by a number of years
    for r, l in label.items():
        if re.search(r"Escalation @\s*[\d.]+%\s*p\.a\.", l) and formula[r] and \
                re.search(r"\*\s*2\b", str(formula[r]).replace(" ", "")):
            out.finding(
                "CE-02", "Advisory",
                "Price escalation line states a rate per annum but the formula applies two years",
                f"Row {r} reads '{l[:60]}' while its formula {formula[r]} multiplies "
                "by 2; the number of years is not stated in the label.",
                [src], [], {"sheet": page_note, "row": r, "formula": str(formula[r])},
                "The label states the number of years used.",
                "State the escalation period in the label.",
                reference=f"Cost estimate, {page_note} row {r}")

    # blank lines / typed constants
    blank = [label[r][:50] for r in label
             if re.search(r"^Cost of Utility shifting|Escalation @ 5% for 4 years", label[r])
             and not value[r]]
    hard = [(r, formula[r]) for r in label if re.search(r"Utility Shifting Excl", label[r])
            and isinstance(formula[r], str) and not re.search(r"[A-Z]+\d+", formula[r])]
    if blank or hard:
        out.finding(
            "CE-03", "Advisory",
            "Recap lines left blank and utility shifting entered as a typed constant",
            "Lines with no value: " + "; ".join(blank) + ". "
            + ("Utility shifting below is the typed constant " + hard[0][1]
               + " not linked to a utility estimate." if hard else ""),
            [src], [], {"blank_lines": blank,
                        "constant": hard[0][1] if hard else None},
            "Every recap line carries a value linked to its sub-estimate.",
            "Link the utility shifting amount to the utility sub-estimate or state "
            "its basis; remove or fill the blank lines.",
            reference=f"Cost estimate, {page_note}")

    # sub-estimate numbering
    nums = [int(m.group(1)) for l in label.values()
            for m in [re.match(r"Sub Estimate No\. (\d+)", l)] if m]
    gaps = [n for n in range(min(nums), max(nums) + 1) if n not in nums] if nums else []
    if gaps:
        out.finding(
            "CE-04", "Advisory", "Sub-estimate numbering has a gap",
            f"Sub-estimate numbers run {min(nums)} to {max(nums)} but "
            f"No. {', '.join(map(str, gaps))} is absent from the recap.",
            [src], [], {"missing": gaps},
            "Consecutive sub-estimate numbers, or a note explaining the omission.",
            "Confirm that nothing has been dropped from the estimate.",
            reference=f"Cost estimate, {page_note}")


# ---------------------------------------------------------------------------
# CE-06: quantity x rate = amount on the abstract sheets
# ---------------------------------------------------------------------------

def check_arithmetic(wb_v, src, out):
    checked, bad = 0, []
    for ws in wb_v.worksheets:
        if not ws.title.strip().lower().startswith("abs"):
            continue
        rows = rows_of(ws, 12)
        hdr = None
        for i, r in enumerate(rows[:30]):
            t = [str(c).strip().lower() if c is not None else "" for c in r]
            if "quantity" in t and "rate" in t and any(x.startswith("amount") for x in t):
                hdr = (i, t)
                break
        if not hdr:
            continue
        i, t = hdr
        q, rt = t.index("quantity"), t.index("rate")
        a = next(j for j, x in enumerate(t) if x.startswith("amount"))
        pr = t.index("per") if "per" in t else None
        dcol = next((j for j, x in enumerate(t) if x.startswith("description")), None)
        for n, r in enumerate(rows[i + 1:], i + 2):
            if dcol is not None and (r[dcol] is None
                                     or re.fullmatch(r"\s*\d+\s*", str(r[dcol]))):
                continue
            try:
                qv, rv, av = float(r[q]), float(r[rt]), float(r[a])
            except (TypeError, ValueError):
                continue
            per = 1.0
            if pr is not None and isinstance(r[pr], (int, float)) and r[pr]:
                per = float(r[pr])
            checked += 1
            if abs(qv * rv / per - av) > max(1.0, abs(av) * 1e-4):
                bad.append((ws.title.strip(), n, qv, rv, per, av,
                            round(qv * rv / per, 2)))
    for sh, n, qv, rv, per, av, calc in bad[:25]:
        out.finding(
            "CE-06", "Major" if abs(av - calc) > 100000 else "Minor",
            f"Quantity x rate does not equal the amount ({sh}, row {n})",
            f"Quantity {qv:g} x rate {rv:g}" + (f" / {per:g}" if per != 1 else "")
            + f" = {calc:,.2f}, but the amount is {av:,.2f}.",
            [src], [], {"sheet": sh, "row": n, "quantity": qv, "rate": rv,
                        "amount": av, "recomputed": calc},
            "Amount equals quantity x rate.", "Correct the row.",
            reference=f"Cost estimate, sheet {sh} row {n}")
    out.check("CE-06", "Abstract sheets: quantity x rate = amount", src, not bad,
              f"{checked} item rows checked, {len(bad)} differ")


# ---------------------------------------------------------------------------
# CE-07: estimate quantities vs Schedule C
# ---------------------------------------------------------------------------

def check_vs_schedule_c(wb_v, src, sc, out):
    ws = sheet_by_name(wb_v, "Abs-Furniture")
    wb_bus = sheet_by_name(wb_v, "Abs-Bus Bay")
    if ws is None or sc is None:
        out.check("CE-07", "Estimate vs Schedule C quantities", src, False,
                  "Sheet or Schedule C missing", skipped=True)
        return
    items = []
    for r in rows_of(ws, 7):
        if isinstance(r[1], (int, float)) and r[3]:
            items.append((str(r[3]), float(r[1])))

    def est(pattern):
        return next((q for d, q in items if re.search(pattern, d, re.I)), None)

    def sch(pattern):
        m = re.search(pattern, sc.flat)
        return int(m.group(1)) if m else None, (sc.page_at(m.start()) if m else None)

    pairs = [
        ("Kilometre stones", est(r"^(?!.*5th).*Kilo\s*Metre Stone"), sch(r"Kilometres Marker (\d+)"), "Minor"),
        ("Hectometre stones", est(r"Hecto\s*Metre Stone"), sch(r"Hectometre Marker (\d+)"), "Minor"),
        ("5th kilometre stones", est(r"5th kilometre stone"), sch(r"5th Kilometre Stone (\d+)"), "Minor"),
        ("Stop signs (90 cm octagon)", est(r"90 Cm Octagon"), sch(r"Octagon\) (\d+)"), "Minor"),
    ]
    for name, e, (s, page), sev in pairs:
        if e is None or s is None:
            out.check("CE-07", f"{name}: estimate vs Schedule C", src, False,
                      "item not found", skipped=True)
        elif int(e) != s:
            out.finding(
                "CE-07", sev, f"{name}: estimate quantity differs from Schedule C",
                f"The estimate (sheet Abs-Furniture) carries {int(e)}; Schedule C "
                f"states {s}.", [src, sc.name], {sc.name: [page]},
                {"item": name, "estimate": int(e), "schedule_c": s},
                "Estimate quantity equals the quantity in the schedule.",
                "Reconcile the estimate with Schedule C (or revise the schedule).",
                reference="Schedule C cl. 3; Cost estimate, Abs-Furniture",
                category="Cross-Document Consistency")
        else:
            out.check("CE-07", f"{name}: estimate vs Schedule C", src, True,
                      f"{int(e)} = {s}")

    # bus bays and shelters
    if wb_bus is not None:
        bus = [(str(r[3]), float(r[1])) for r in rows_of(wb_bus, 7)
               if isinstance(r[1], (int, float)) and r[3]]
        with_bay = next((q for d, q in bus if re.search(r"Bus Lay Bay", d, re.I)), None)
        shelter = next((q for d, q in bus if re.search(r"^Providing Bus Shelter", d, re.I)), None)
        s_bays, p1 = sch(r"Bus Bays shall be provided at (\d+)")
        text, off = sc.slice_between(r"6\.1\s*Bus Shelters", r"6\.2\s*Deleted")
        n_shelters = len(re.findall(rf"\d{{1,2}}\s+{CH}\s+(?:LHS|RHS)\s+1\b", text))
        if with_bay is not None and int(with_bay) != s_bays:
            out.finding(
                "CE-07", "Minor", "Bus bays: estimate differs from Schedule C",
                f"Estimate {int(with_bay)}; Schedule C {s_bays}.", [src, sc.name],
                {sc.name: [p1]}, {"estimate": int(with_bay), "schedule_c": s_bays},
                "Equal.", "Reconcile.", reference="Schedule C cl. 6",
                category="Cross-Document Consistency")
        if shelter is not None and with_bay is not None and n_shelters:
            total = int(with_bay + shelter)
            if n_shelters not in (int(shelter), total):
                out.finding(
                    "CE-07", "Minor", "Bus shelters: estimate differs from Schedule C",
                    f"Schedule C lists {n_shelters} bus shelter locations (and "
                    f"{s_bays} bus bays). The estimate has {int(with_bay)} bay-with-shelter "
                    f"items and {int(shelter)} shelter items ({total} shelters in all).",
                    [src, sc.name], {sc.name: [sc.page_at(off)]},
                    {"schedule_c_shelters": n_shelters, "estimate_bay_with_shelter": int(with_bay),
                     "estimate_shelter_only": int(shelter)},
                    "Estimate shelters equal the shelter locations in Schedule C.",
                    "Reconcile the shelter count.",
                    reference="Schedule C cl. 6.1; Cost estimate, Abs-Bus Bay",
                    category="Cross-Document Consistency")
            else:
                out.check("CE-07", "Bus shelters: estimate vs Schedule C", src, True,
                          f"{n_shelters} consistent")


# ---------------------------------------------------------------------------
# CE-08: estimate bridges vs Schedule B
# ---------------------------------------------------------------------------

def check_bridges(wb_v, src, sb, out):
    ws = sheet_by_name(wb_v, "Bridge")
    if ws is None or sb is None:
        out.check("CE-08", "Estimate bridges vs Schedule B", src, False,
                  "Sheet or Schedule B missing", skipped=True)
        return
    est = []
    for r in rows_of(ws, 9):
        if isinstance(r[1], (int, float)) and r[2] in ("Minor Bridge", "Major Bridge"):
            est.append({"ch": int(r[1]), "kind": r[2], "n": int(r[4]), "span": float(r[6])})
    start = re.search(r"7\.3\.1|Minor Bridge Sr\. No\. Design Chainage", sb.flat)
    seg_a = sb.flat.find("Minor Bridge Sr. No.")
    seg = sb.flat[seg_a: seg_a + 9000] if seg_a >= 0 else ""
    sb_rows = {}
    for m in re.finditer(rf"(?<![\d+.])(\d{{1,2}})\s+(?:Existing Ch\s+)?({CH})\s+(\d+)\s*x\s*([\d.]+)", seg):
        tail = seg[m.end(): m.end() + 14]
        if re.match(r"\s*(Canal|\d)", tail) and "Canal" in tail:
            continue
        sb_rows[ch2m(m.group(2))] = (int(m.group(3)), float(m.group(4)),
                                      sb.page_at(seg_a + m.start()))
    if not sb_rows:
        out.check("CE-08", "Estimate bridges vs Schedule B", src, False,
                  "Schedule B bridge table not parsed", skipped=True)
        return
    n_minor = sum(e["kind"] == "Minor Bridge" for e in est)
    n_major = sum(e["kind"] == "Major Bridge" for e in est)
    out.check("CE-08", "Bridge counts", src, True,
              f"estimate {n_minor} minor + {n_major} major; Schedule B rows parsed: {len(sb_rows)}")
    shifted, arrangement = 0, 0
    for e in est:
        near = min(sb_rows, key=lambda c: abs(c - e["ch"]))
        d = abs(near - e["ch"])
        if d > 60:
            continue
        n, span, page = sb_rows[near]
        if d > 10:
            shifted += 1
            out.finding(
                "CE-08", "Minor",
                f"Bridge chainage differs between the estimate and Schedule B ({e['ch'] // 1000}+{e['ch'] % 1000:03d})",
                f"The estimate places the {e['kind'].lower()} at "
                f"{e['ch'] // 1000}+{e['ch'] % 1000:03d}; Schedule B places it at "
                f"{near // 1000}+{near % 1000:03d} ({d} m apart).",
                [src, sb.name], {sb.name: [page]},
                {"estimate_chainage": e["ch"], "schedule_b_chainage": near,
                 "difference_m": d},
                "Same chainage in both documents.", "Reconcile.",
                reference="Schedule B cl. 7.3; Cost estimate, Bridge",
                category="Cross-Document Consistency")
        if (e["n"], round(e["span"], 2)) != (n, round(span, 2)):
            arrangement += 1
            same_len = abs(e["n"] * e["span"] - n * span) < 0.5
            out.finding(
                "CE-08", "Minor" if same_len else "Major",
                f"Bridge span arrangement differs between the estimate and Schedule B "
                f"({near // 1000}+{near % 1000:03d})",
                f"Estimate: {e['n']} x {e['span']:g} m ({e['n'] * e['span']:g} m); "
                f"Schedule B: {n} x {span:g} m ({n * span:g} m)"
                + (". Same total length, different arrangement." if same_len
                   else ". Different total length; the estimated cost is built on the estimate's arrangement."),
                [src, sb.name], {sb.name: [page]},
                {"chainage": near, "estimate": f"{e['n']} x {e['span']:g}",
                 "schedule_b": f"{n} x {span:g}"},
                "Same span arrangement in both documents.",
                "Confirm the arrangement against the GAD and update the estimate or the schedule.",
                reference="Schedule B cl. 7.3; Cost estimate, Bridge",
                category="Cross-Document Consistency")
    out.check("CE-08", "Bridge chainage and span arrangement vs Schedule B", src,
              shifted + arrangement == 0,
              f"{shifted} chainage and {arrangement} arrangement differences")


# ---------------------------------------------------------------------------
# CE-09: broken references (#REF!, #N/A ...) in the workbook
# ---------------------------------------------------------------------------

ERRORS = ("#REF!", "#N/A", "#DIV/0!", "#VALUE!", "#NAME?", "#NUM!", "#NULL!")


def check_errors(wb_v, wb_f, src, out):
    recap = sheet_by_name(wb_f, "RECAP (HAM)")
    feeding = set()
    if recap is not None:
        for r in range(1, 70):
            f = recap.cell(r, 3).value
            if isinstance(f, str):
                for m in re.findall(r"'?([^'!=+*/(),]+)'?!", f):
                    feeding.add(m.strip().lower())
    found, row_desc = {}, {}
    for ws in wb_v.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.strip() in ERRORS:
                    name = ws.title.strip()
                    found.setdefault(name, []).append(
                        f"{c.coordinate} {c.value.strip()}")
                    if name not in row_desc:
                        texts = [str(x.value) for x in row[:8]
                                 if isinstance(x.value, str)
                                 and x.value.strip() not in ERRORS and len(x.value) > 12]
                        row_desc[name] = max(texts, key=len)[:90] if texts else ""
    stale = {}
    for sheet, cells in sorted(found.items()):
        live = sheet.lower() in feeding
        if not live:
            stale[sheet] = len(cells)
            continue
        item = f" on the row of the item '{row_desc[sheet]}'" if row_desc.get(sheet) else ""
        out.finding(
            "CE-09", "Major",
            f"Broken references in estimate sheet '{sheet}' (feeds the recap)",
            f"{len(cells)} cells show errors (e.g. {', '.join(cells[:4])}){item}. "
            "The sheet feeds the recap; check that the affected item is included in "
            "the cost.",
            [src], [], {"sheet": sheet, "error_cells": len(cells),
                        "examples": cells[:6], "affected_item": row_desc.get(sheet)},
            "No error values in sheets that feed the recap.",
            "Repair the references and confirm the item is included in the total.",
            reference=f"Cost estimate, sheet {sheet}")
    if stale:
        out.finding(
            "CE-09", "Advisory",
            f"{len(stale)} estimate sheets that do not feed the recap contain error values",
            "Sheets with #REF!/#N/A cells: "
            + ", ".join(f"{k} ({v})" for k, v in stale.items()) + ".",
            [src], [], {"sheets": stale},
            "No error values in the workbook.",
            "Repair or delete stale working sheets before the estimate is issued.",
            reference="Cost estimate")
    out.check("CE-09", "Workbook free of #REF!/#N/A errors", src, not found,
              f"{len(found)} sheets with errors, "
              f"{sum(1 for s in found if s.lower() in feeding)} feed the recap")


def main():
    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - COST ESTIMATE VALIDATION")
    print("=" * 65)
    out = Collector("Cost Estimate")
    path = find_raw(r"cost estimate", (".xlsx",))
    if not path:
        out.check("CE-00", "Cost estimate present", "-", False,
                  "No cost estimate in data/raw", skipped=True)
        save_result(out, "estimate_findings.json", "Cost estimate validation", {})
        return
    src = path.name
    wb_v = openpyxl.load_workbook(path, data_only=True, read_only=False)
    wb_f = openpyxl.load_workbook(path, data_only=False, read_only=False)
    sc_p, sb_p = find_processed(r"\bschedule c\b"), find_processed(r"\bschedule b\b")
    sc = Doc(sc_p) if sc_p else None
    sb = Doc(sb_p) if sb_p else None

    check_recap(wb_f, wb_v, src, out)
    check_arithmetic(wb_v, src, out)
    check_vs_schedule_c(wb_v, src, sc, out)
    check_bridges(wb_v, src, sb, out)
    check_errors(wb_v, wb_f, src, out)

    save_result(out, "estimate_findings.json", "Cost estimate validation",
                {"cost_estimate": src})
    print("COST ESTIMATE VALIDATION COMPLETED")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nCOST ESTIMATE VALIDATION FAILED: {error}")
        raise SystemExit(1)
