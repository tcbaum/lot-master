"""Rebuild inventory.json from inv.xlsx, keeping everything the pricing sync adds.

Run by .github/workflows/lot-master-data.yml whenever inv.xlsx is uploaded; also runnable by hand:
    python scripts/build_inventory.py inv.xlsx inventory.json

Sheets read (header row first, matched by name):
  INV.MANAGER   Manufacturer | Brand | Model | Type | Year | Weight | Length | Status
  Key Features  Manufacturer | Brand | Model | KF1..KF6
  Brochures     Manufacturer | Brand | Model | ... | Brochure   (a PDF name under brochures/, no .pdf)
  Specs         Manufacturer | Brand | Model | Sleeps | Slides | Hitch | GVWR | Awning | Fresh | Gray | Black | Features
                (optional; any blank cell is simply not set. Features = extra search words, separated by ;)

Brochure specs
  Grand Design floorplan PDFs carry real text: a spec row (length, UVW, hitch, GVWR, awning, fresh/gray/black tanks,
  sleeps) and a "Floorplan Specific" list. Those fill each unit's "specs" and "fpFeatures" automatically; a Specs-sheet
  value wins over the brochure. Length and weight still come from INV.MANAGER; where the brochure disagrees, the run
  summary lists it so the sheet can be corrected.

Rules
  - A unit is identified by Manufacturer + Brand + Model.
  - Existing units: specs, key features and brochure update from the sheet; every other field (stock, prices,
    availability, arrival dates, image path, tags...) is left exactly as it is, so the pricing sync's data survives.
  - New units are added next to their brand's other units, with the image path and id pattern of their siblings.
  - Units no longer in the sheet are KEPT (deleting one would wipe reps' study history) and listed in the summary.
"""
import json, os, re, subprocess, sys
from datetime import datetime, timezone

import openpyxl

TYPE = {"TT": "Travel Trailer", "FW": "Fifth Wheel", "FWTH": "Fifth Wheel Toy Hauler", "FWH": "Fifth Wheel Toy Hauler",
        "TTTH": "Travel Trailer Toy Hauler", "C": "Class C Motorhome", "MC": "Class C Motorhome",
        "B": "Class B Motorhome", "MB": "Class B Motorhome", "A": "Class A Motorhome"}


def clean(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def length(v):
    s = clean(v)
    if not s:
        return None
    s = (s.replace("’", "'").replace("‘", "'").replace("”", '"').replace("“", '"')
          .replace("\\", ""))
    s = re.sub(r'^(\d+) (\d+)"$', lambda m: f"{m.group(1)}' {m.group(2)}\"", s)   # 30 11"  -> 30' 11"
    return s


def number(v):
    if isinstance(v, (int, float)):
        return int(v)
    s = clean(v)
    if s is None:
        return None
    try:
        return int(float(s.replace(",", "")))
    except ValueError:
        return s                                               # keep "TBD" etc. as written


def rows(ws):
    data = [r for r in ws.iter_rows(values_only=True)]
    head = [clean(c) for c in data[0]]
    col = {h.lower(): i for i, h in enumerate(head) if h}
    out = []
    for r in data[1:]:
        get = lambda name, r=r: r[col[name]] if name in col and col[name] < len(r) else None   # bind this row
        if clean(get("manufacturer")) and clean(get("model")):
            out.append((r, get, col))
    return out


GD_ROW = re.compile(r"^\s*(?P<model>\S+)\s+(?P<len>\d+[’'](?:\s*\d+(?:\.\d+)?[”\"])?)\s+(?P<uvw>[\d,]+|TBD)\s+(?P<hitch>[\d,]+|TBD)\s+"
                    r"(?P<gvwr>[\d,]+|TBD)\s+(?P<awn>.+?)\s+(?P<f>\d+)\s*\(Gal\.?\)\s*(?P<g>\d+)\s*\(Gal\.?\)\s*(?P<w>\d+)\s*"
                    r"\(Gal\.?\)\s+(?P<sl>\d+|TBD)")


def brochure_specs(pdf, model):
    """Spec row + floorplan-specific bullets from a Grand Design single-floorplan PDF, or None."""
    try:
        text = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    lines = text.splitlines()
    row = None
    for l in lines:
        m = GD_ROW.match(l)
        if m and m["model"].upper() == model.upper():     # a shared sheet (Transcend Lite on the One's PDF) is a different unit: skip
            row = m
            break
    if not row:
        return None
    n = lambda v: None if v == "TBD" else int(v.replace(",", ""))
    ln = row["len"].replace("’", "'").replace("”", '"')
    ln = re.sub(r"(\d+)'\s*(\d+)\"", lambda q: f"{q.group(1)}' {q.group(2)}\"", ln)
    specs = {"sleeps": n(row["sl"]), "hitch": n(row["hitch"]), "gvwr": n(row["gvwr"]),
             "awning": re.sub(r"\s*,\s*", " + ", row["awn"].replace("’", "'").replace("”", "\"").strip()),
             "fresh": int(row["f"]), "gray": int(row["g"]), "black": int(row["w"])}
    feats = []
    hi = next((i for i, l in enumerate(lines) if re.search(r"FLOORPL\s?AN\s+SPECIFIC", l, re.I)), None)
    if hi is not None:
        col = max(0, re.search(r"FLOORPL", lines[hi]).start() - 4)
        right = " ".join(l[col:].strip() for l in lines[hi + 1:] if len(l) > col)
        for x in right.split("•"):
            x = re.sub(r"\s+", " ", x).strip(" .")
            x = re.sub(r"\s+(?:NEW\b.*|\d{2,4}[A-Z]{2,5})$", "", x)          # page-footer / next-column bleed
            if x and len(x) <= 120 and not re.search(r"without notice|total length", x, re.I):
                feats.append(x)
    return {"length": ln, "weight": n(row["uvw"]), "specs": {k: v for k, v in specs.items() if v not in (None, "")},
            "fpFeatures": feats}


# Alliance brand brochures list every floorplan as a block: MODEL / length / dry weight / hitch weight / gvwr / f/g/b tanks
AL_BLOCK = re.compile(r"(?P<model>[A-Z0-9]{3,8})(?:[ \t]+[A-Z][A-Z \-]{0,20}?)?\s*\n\s*length\s+(?P<ft>\d+)'\s*-?\s*(?P<inch>\d+)\"\s*\n"
                      r"\s*dry weight\s+(?P<dw>[\d,]+|TBD)\s*(?:LBS)?\s*\n\s*hitch weight\s+(?P<hw>[\d,]+|TBD)\s*(?:LBS)?\s*\n"
                      r"\s*gvwr\s+(?P<gv>[\d,]+|TBD)\s*(?:LBS)?\s*\n\s*f/g/b tanks\s+(?P<f>\d+)\s*/\s*(?P<g>\d+)\s*/\s*(?P<b>\d+)", re.I)
_al_cache = {}


def alliance_specs(pdf, model):
    """Spec block for one floorplan from an Alliance brand brochure, or None."""
    if pdf not in _al_cache:
        try:
            text = subprocess.run(["pdftotext", "-raw", pdf, "-"], capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            text = ""
        n = lambda v: None if v.upper() == "TBD" else int(v.replace(",", ""))
        _al_cache[pdf] = {m["model"].upper(): {
            "length": f"{m['ft']}' {m['inch']}\"" if m["inch"] != "0" else f"{m['ft']}'", "weight": n(m["dw"]),
            "specs": {k: v for k, v in {"hitch": n(m["hw"]), "gvwr": n(m["gv"]), "fresh": int(m["f"]),
                                         "gray": int(m["g"]), "black": int(m["b"])}.items() if v is not None},
            "fpFeatures": []} for m in AL_BLOCK.finditer(text)}
    return _al_cache[pdf].get(model.upper())


def key(get):
    return (clean(get("manufacturer")), clean(get("brand")), clean(get("model")))


def same_len(a, b):
    return (a or "").replace(" ", "") == (b or "").replace(" ", "")


def main(xlsx, inv_path):
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    inv = json.load(open(inv_path, encoding="utf-8"))
    units = inv["units"]
    by_key = {(u["manufacturer"], u["brand"], u["model"]): u for u in units}

    kf = {}
    if "Key Features" in wb.sheetnames:
        for r, get, col in rows(wb["Key Features"]):
            vals = [clean(get(f"kf{i}")) for i in range(1, 7)]
            kf[key(get)] = [v for v in vals if v]
    broch = {}
    if "Brochures" in wb.sheetnames:
        for r, get, col in rows(wb["Brochures"]):
            name = clean(get("brochure"))
            if name:
                broch[key(get)] = f"brochures/{name}.pdf"

    spec_rows = {}
    if "Specs" in wb.sheetnames:
        for r, get, col in rows(wb["Specs"]):
            vals = {}
            for f in ("sleeps", "slides", "hitch", "gvwr", "fresh", "gray", "black"):
                v = number(get(f))
                if isinstance(v, int):
                    vals[f] = v
            aw = clean(get("awning"))
            if aw:
                vals["awning"] = aw.replace("’", "'")
            feats = clean(get("features"))
            spec_rows[key(get)] = (vals, [x.strip() for x in feats.split(";") if x.strip()] if feats else [])

    added, updated, kf_changed = [], [], []
    seen = set()
    for r, get, col in rows(wb["INV.MANAGER"]):
        k = key(get)
        seen.add(k)
        spec = {"year": number(get("year")), "weight": number(get("weight")), "length": length(get("length")),
                "status": clean(get("status"))}
        u = by_key.get(k)
        if u is None:
            sib = next((x for x in units if x["manufacturer"] == k[0] and x["brand"] == k[1]), None)
            uid = None
            if sib and sib["id"].endswith(sib["model"].lower()):
                uid = sib["id"][: -len(sib["model"])] + k[2].lower()
            uid = uid or re.sub(r"[^a-z0-9]+", "-", f"{k[0]}-{k[1]}-{k[2]}".lower()).strip("-")
            img = None
            if sib and sib.get("imagePath") and sib["model"].lower() in sib["imagePath"].rsplit("/", 1)[-1]:
                folder, file = sib["imagePath"].rsplit("/", 1)
                img = f"{folder}/{file.replace(sib['model'].lower(), k[2].lower())}"
            if not img:   # first floorplan of a new brand line: its picture sits in the line's own folder
                folder = re.sub(r"[^a-z0-9]+", "-", f"{k[0]}-{k[1]}".lower()).strip("-")
                hit = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else [])
                             if re.search(rf"(^|[^a-z0-9]){re.escape(k[2].lower())}\.(png|jpe?g|webp)$", f.lower()))
                img = f"{folder}/{hit[0]}" if hit else None
            t = clean(get("type")) or ""
            u = {"id": uid, "manufacturer": k[0], "brand": k[1], "model": k[2], "type": TYPE.get(t, t),
                 "year": spec["year"], "price": None, "weight": spec["weight"], "length": spec["length"],
                 "imagePath": img, "status": spec["status"], "keyFeatures": kf.get(k) or None,
                 "brochure": broch.get(k)}
            last = max((i for i, x in enumerate(units) if x["manufacturer"] == k[0] and x["brand"] == k[1]),
                       default=len(units) - 1)
            units.insert(last + 1, u)
            by_key[k] = u
            added.append(k)
            continue
        changes = []
        for f in ("year", "weight", "status"):
            if spec[f] is not None and u.get(f) != spec[f]:
                changes.append(f"{f} {u.get(f)} -> {spec[f]}")
                u[f] = spec[f]
        if spec["length"] and not same_len(length(u.get("length")), spec["length"]):
            changes.append(f"length {u.get('length')} -> {spec['length']}")
            u["length"] = spec["length"]
        if k in broch and u.get("brochure") != broch[k]:
            changes.append(f"brochure -> {broch[k]}")
            u["brochure"] = broch[k]
        if changes:
            updated.append((k, changes))
        new_kf = kf.get(k)
        if new_kf and [s.strip() for s in (u.get("keyFeatures") or [])] != new_kf:
            u["keyFeatures"] = new_kf
            kf_changed.append(k)

    # brochure + Specs sheet -> specs / fpFeatures (Grand Design PDFs read automatically)
    spec_changed, mismatches = [], []
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # repo root (brochures/ lives there)
    for k, u in by_key.items():
        b = None
        pdf = os.path.join(root, u.get("brochure") or "")
        if u.get("manufacturer") == "Grand Design" and u.get("brochure") and os.path.isfile(pdf):
            b = brochure_specs(pdf, u["model"])
        elif u.get("manufacturer") == "Alliance" and u.get("brochure") and os.path.isfile(pdf):
            b = alliance_specs(pdf, u["model"])
        specs = dict(b["specs"]) if b else {}
        feats = list(b["fpFeatures"]) if b else []
        if k in spec_rows:
            specs.update(spec_rows[k][0])
            feats += [f for f in spec_rows[k][1] if f not in feats]
        if b:
            if b["weight"] and u.get("weight") != b["weight"]:
                mismatches.append((k, f"weight {u.get('weight')} (sheet) vs {b['weight']} (brochure UVW)"))
            if not same_len(length(u.get("length")), b["length"]):
                mismatches.append((k, f"length {u.get('length')} (sheet) vs {b['length']} (brochure)"))
        new_specs = specs or None
        if u.get("specs") != new_specs or (u.get("fpFeatures") or []) != feats:
            if new_specs:
                u["specs"] = new_specs
            else:
                u.pop("specs", None)
            if feats:
                u["fpFeatures"] = feats
            else:
                u.pop("fpFeatures", None)
            spec_changed.append(k)

    # Floorplan image repaths: when the file a unit points to is gone but the same floorplan sits in that folder
    # under another case or extension (e.g. foundation-42GD.jpeg re-uploaded as foundation-42gd.png), follow it.
    img_fixed = []
    for u in units:
        p = u.get("imagePath")
        if not p or os.path.exists(p) or "/" not in p:
            continue
        folder, file = p.rsplit("/", 1)
        stem = os.path.splitext(file)[0].lower()
        if not os.path.isdir(folder):
            continue
        hit = sorted(f for f in os.listdir(folder)
                     if os.path.splitext(f)[0].lower() == stem and os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".webp"))
        if hit:
            u["imagePath"] = f"{folder}/{hit[0]}"
            img_fixed.append((u, p))

    missing = [k for k in by_key if k not in seen]
    if added or updated or kf_changed or spec_changed or img_fixed:
        inv["unitCount"] = len(units)
        inv["version"] = f"inv-{datetime.now(timezone.utc):%Y.%m}-{len(units)}-brochures"
        with open(inv_path, "w", encoding="utf-8") as fh:
            json.dump(inv, fh, indent=2, ensure_ascii=False)
            fh.write("\n")

    name = lambda k: f"{k[0]} {k[1]} {k[2]}"
    lines = ["### inventory.json from inv.xlsx", "",
             f"- {len(units)} units · {len(added)} added · {len(updated)} spec updates · {len(kf_changed)} key-feature updates"
             f" · {sum(1 for u in units if u.get('specs'))} with brochure specs ({len(spec_changed)} changed)"]
    if added:
        lines += ["", "**Added**"] + [f"- {name(k)}" + ("" if by_key[k].get("imagePath") else " (no image path)") for k in added]
        no_img = [k for k in added if by_key[k].get("imagePath") and not os.path.exists(by_key[k]["imagePath"])]
        if no_img:
            lines += ["", "**Floorplan image still to upload**"] + [f"- `{by_key[k]['imagePath']}`" for k in no_img]
    if img_fixed:
        lines += ["", "**Floorplan image paths updated**"] + [f"- {u['manufacturer']} {u['brand']} {u['model']}: `{old}` -> `{u['imagePath']}`" for u, old in img_fixed]
    if missing:
        lines += ["", "**In the app but not in the sheet (kept, not deleted)**"] + [f"- {name(k)}" for k in missing]
    if mismatches:
        lines += ["", f"<details><summary>Sheet differs from the brochure ({len(mismatches)})</summary>", ""] + \
                 [f"- {name(k)}: {m}" for k, m in mismatches] + ["", "</details>"]
    if updated:
        lines += ["", "<details><summary>Spec changes</summary>", ""] + \
                 [f"- {name(k)}: " + "; ".join(c) for k, c in updated] + ["", "</details>"]
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "inv.xlsx", sys.argv[2] if len(sys.argv) > 2 else "inventory.json")
