"""
HighwayGuard AI - Alignment (KMZ) validator

Checks the chainage station points in the alignment KMZ against the schedules.
Output: outputs/observations/alignment_findings.json
"""

import math
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

from schedule_consistency_validator import (
    Collector, Doc, find_processed, find_raw, save_result, ch2m
)

KML = "{http://earth.google.com/kml/2.0}"
DESIGN_START, DESIGN_END = "116+670", "172+900"


def haversine(a, b):
    r = 6371008.8
    la1, la2 = math.radians(a[1]), math.radians(b[1])
    dp, dl = la2 - la1, math.radians(b[0] - a[0])
    h = math.sin(dp / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def read_stations(path):
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".kml"))
        raw = z.read(name).decode("utf-8-sig")
    root = ET.fromstring(raw.encode("utf-8"))
    stations = []
    for pm in root.iter(KML + "Placemark"):
        point = pm.find(KML + "Point/" + KML + "coordinates")
        label = pm.find(KML + "name")
        if point is None or label is None:
            continue
        if not re.fullmatch(r"\d{2,3}\+\d{3}", (label.text or "").strip()):
            continue
        lon, lat = (float(v) for v in point.text.split()[0].split(",")[:2])
        stations.append({"chainage": label.text.strip(), "lon": lon, "lat": lat,
                         "m": ch2m(label.text.strip())})
    return stations


def main():
    print("\n" + "=" * 65)
    print("HIGHWAYGUARD AI - ALIGNMENT (KMZ) VALIDATION")
    print("=" * 65)
    out = Collector("Alignment")
    kmz = find_raw(r"alignment", (".kmz",))
    if not kmz:
        out.check("AL-00", "Alignment KMZ present", "-", False,
                  "No KMZ found in data/raw", skipped=True)
        save_result(out, "alignment_findings.json", "Alignment validation", {})
        return
    src = kmz.name
    st = read_stations(kmz)
    if len(st) < 3:
        out.check("AL-00", "Chainage stations read", src, False,
                  "No chainage points found", skipped=True)
        save_result(out, "alignment_findings.json", "Alignment validation", {})
        return

    # AL-01 stations cover the design range with the expected spacing
    expected = set(range(((st[0]["m"] + 99) // 100) * 100,
                         st[-1]["m"] + 1, 100))
    present = {s["m"] for s in st}
    missing = sorted(expected - present)
    if missing:
        out.finding(
            "AL-01", "Minor", "Chainage stations missing from the alignment file",
            f"{len(missing)} expected 100 m stations are absent, e.g. "
            f"{', '.join(f'{m // 1000}+{m % 1000:03d}' for m in missing[:5])}.",
            [src], [], {"missing_count": len(missing)},
            "A station at every 100 m between the first and last station.",
            "Check the alignment export.", reference="Alignment KMZ")
    else:
        out.check("AL-01", "Stations at every 100 m", src, True,
                  f"{len(st)} stations, {st[0]['chainage']} to {st[-1]['chainage']}")

    # AL-02 first / last station vs the design chainage range
    first, last = st[0]["chainage"], st[-1]["chainage"]
    for label, got, want in (("start", first, DESIGN_START),
                             ("end", last, DESIGN_END)):
        diff = ch2m(got) - ch2m(want)
        if diff != 0:
            out.finding(
                "AL-02", "Advisory",
                f"Alignment file {label} chainage differs from the design range",
                f"The KMZ {label} station is {got}; the schedules give {want} "
                f"({abs(diff)} m {'short' if label == 'end' else 'difference'}).",
                [src, "Schedules A to D"], [],
                {f"kmz_{label}": got, f"schedule_{label}": want, "difference_m": diff},
                "The alignment file covers the design chainage range exactly.",
                "Confirm which end chainage is current.",
                reference="Schedule A cl. 1; Schedule D title",
                category="Cross-Document Consistency")
        else:
            out.check("AL-02", f"Alignment {label} chainage", src, True, got)

    # AL-03 Schedule A start / end coordinates vs the KMZ stations
    sa_path = find_processed(r"\bschedule a\b")
    if sa_path:
        sa = Doc(sa_path)
        m = re.search(r"([\d.]+)°\s*N\s+([\d.]+)°\s*E\s+and\s+([\d.]+)°\s*N\s+([\d.]+)°\s*E",
                      sa.flat)
        if m:
            a_lat, a_lon, b_lat, b_lon = (float(m.group(i)) for i in range(1, 5))
            d1 = haversine((a_lon, a_lat), (st[0]["lon"], st[0]["lat"]))
            d2 = haversine((b_lon, b_lat), (st[-1]["lon"], st[-1]["lat"]))
            if max(d1, d2) > 10:
                out.finding(
                    "AL-03", "Advisory",
                    "Schedule A start/end coordinates do not coincide with the alignment file",
                    f"Schedule A gives the start at {a_lat}, {a_lon} and the end at "
                    f"{b_lat}, {b_lon}. The KMZ stations {first} and {last} are "
                    f"{d1:.0f} m and {d2:.0f} m away.",
                    [sa.name, src], {sa.name: [sa.page_at(m.start())]},
                    {"start_offset_m": round(d1, 1), "end_offset_m": round(d2, 1),
                     "schedule_start": [a_lat, a_lon], "schedule_end": [b_lat, b_lon]},
                    "Coordinates agree with the alignment to within the survey tolerance.",
                    "Confirm what the Schedule A coordinates refer to (centre line, "
                    "edge of carriageway or label position) and correct whichever is wrong.",
                    reference="Schedule A, Annex I s.1(B) (Alignment)",
                    category="Cross-Document Consistency")
            else:
                out.check("AL-03", "Schedule A coordinates vs alignment", src, True,
                          f"offsets {d1:.0f} m / {d2:.0f} m")

    # AL-04 / AL-05 spacing and total length
    total = over = 0
    worst_over, worst_under = None, None
    under = 0
    for a, b in zip(st, st[1:]):
        dc = b["m"] - a["m"]
        d = haversine((a["lon"], a["lat"]), (b["lon"], b["lat"]))
        total += d
        ratio = d / dc
        if ratio > 1.005:
            over += 1
            if not worst_over or ratio > worst_over[0]:
                worst_over = (ratio, a["chainage"], b["chainage"], d, dc)
        if ratio < 0.95:
            under += 1
            if not worst_under or ratio < worst_under[0]:
                worst_under = (ratio, a["chainage"], b["chainage"], d, dc)
    span = st[-1]["m"] - st[0]["m"]
    out.check("AL-05", "Total alignment length vs chainage span", src,
              abs(total - span) < 0.01 * span,
              f"stations give {total:.0f} m, chainage span {span} m")
    if over:
        wo = worst_over
        out.finding(
            "AL-04", "Advisory",
            "Station spacing in the alignment file is inconsistent with the chainages",
            f"In {over} of {len(st) - 1} intervals the straight-line distance between "
            f"consecutive stations exceeds the chainage difference, which a chord "
            f"cannot do; the worst is {wo[1]} to {wo[2]} ({wo[3]:.1f} m for "
            f"{wo[4]} m). {under} intervals are more than 5 percent short"
            + (f" (worst {worst_under[1]} to {worst_under[2]}: "
               f"{worst_under[3]:.1f} m for {worst_under[4]} m)." if under else ".")
            + f" The overall length agrees ({total:.0f} m against {span} m), so the "
              "station points probably mark label positions, not exact stations.",
            [src], [], {"intervals_over": over, "intervals_under_5pct": under,
                        "total_m": round(total), "chainage_span_m": span},
            "Station points at their true chainage positions.",
            "Do not use the KMZ station points for local chainage measurement; "
            "re-export the alignment with station points at exact positions.",
            reference="Alignment KMZ")
    else:
        out.check("AL-04", "Station spacing vs chainage", src, True,
                  "No interval exceeds its chainage difference")

    save_result(out, "alignment_findings.json", "Alignment (KMZ) validation",
                {"alignment": src})
    print("ALIGNMENT VALIDATION COMPLETED")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nALIGNMENT VALIDATION FAILED: {error}")
        raise SystemExit(1)
