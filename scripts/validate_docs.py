# scripts/validate_docs.py
# Purpose: check a generated document against the seed facts.
# Usage:
#   python scripts/validate_docs.py hospital alder
#   python scripts/validate_docs.py procedure knee_replacement

import re
import sys
import pathlib
import yaml

SEED = pathlib.Path("seed")
OUT = pathlib.Path("data/documents")


def load(name):
    """Read one seed YAML file and return its contents."""
    return yaml.safe_load((SEED / name).read_text())


hospitals = {h["id"]: h for h in load("hospitals.yaml")["hospitals"]}
procedures = {p["id"]: p for p in load("procedures.yaml")["procedures"]}
offers = {h["hospital"]: h["offers"]
          for h in load("hospital_procedures.yaml")["hospital_procedures"]}
offered_at = {}
for hid, offer_list in offers.items():
    for o in offer_list:
        offered_at.setdefault(o["procedure"], []).append((hid, o))


def unknown_numbers(text, allowed):
    """List numbers in the body that are not in the allowed set."""
    body = text.split("---", 2)[2]          # skip the metadata header
    # Remove list numbering such as "1. " or "2) " at the start of a line,
    # because those digits are formatting, not facts.
    body = re.sub(r"(?m)^\s*\d+[.)]\s", "", body)
    # "1 follow-up consultation" is the seed's "One follow-up consultation"
    # written with a digit, so it is not a new fact.
    body = re.sub(r"\b1 follow-up", "follow-up", body)
    return [n for n in re.findall(r"\d[\d,]*\d|\d", body) if n not in allowed]


def check_offer(o, name, text, low, allowed, problems):
    """Shared check: prices and exclusions for one hospital-procedure offer."""
    for key in ("min_inr", "max_inr"):
        price = f"{o[key]:,}"               # 265000 becomes "265,000"
        allowed.add(price)
        if price not in text:
            problems.append(f"missing price {price} for {name}")
    for item in o.get("excludes", []):
        key_phrase = item.split(" (")[0].lower()   # e.g. "stent"
        if key_phrase not in low:
            problems.append(f"missing exclusion for {name}: {item}")


def check_hospital_profile(hid):
    """Return a list of problems in a hospital profile (empty = all good)."""
    text = (OUT / "hospitals" / f"{hid}.md").read_text()
    low = text.lower()
    h = hospitals[hid]
    problems = []
    for label, value in [("hospital name", h["name"]), ("city", h["city"])]:
        if value.lower() not in low:
            problems.append(f"missing {label}: {value}")
    offered_ids, allowed = set(), set()
    for o in offers[hid]:
        offered_ids.add(o["procedure"])
        name = procedures[o["procedure"]]["name"]
        if name.lower() not in low:
            problems.append(f"missing procedure: {name}")
        check_offer(o, name, text, low, allowed, problems)
    # Procedures this hospital does NOT offer must not appear.
    for pid, p in procedures.items():
        if pid not in offered_ids and p["name"].lower() in low:
            problems.append(f"mentions a procedure NOT offered: {p['name']}")
    for n in unknown_numbers(text, allowed):
        problems.append(f"number not in seed (review): {n}")
    return problems


def check_procedure_guide(pid):
    """Return a list of problems in a procedure guide (empty = all good)."""
    text = (OUT / "procedures" / f"{pid}.md").read_text()
    low = text.lower()
    p = procedures[pid]
    problems = []
    if p["name"].lower() not in low:
        problems.append(f"missing procedure name: {p['name']}")
    # Numbers allowed besides prices: the stay lengths.
    total = p["hospital_days"] + p["recovery_days"]
    allowed = {str(p["hospital_days"]), str(p["recovery_days"]), str(total)}
    # Every offering hospital must appear, with its prices and exclusions.
    offering = set()
    for hid, o in offered_at[pid]:
        offering.add(hid)
        hname = hospitals[hid]["name"]
        if hname.lower() not in low:
            problems.append(f"missing hospital: {hname}")
        check_offer(o, hname, text, low, allowed, problems)
    # Hospitals that do NOT offer it must not be mentioned.
    for hid, h in hospitals.items():
        if hid not in offering and h["name"].lower() in low:
            problems.append(f"mentions a hospital that does NOT offer it: {h['name']}")
    for n in unknown_numbers(text, allowed):
        problems.append(f"number not in seed (review): {n}")
    return problems


if __name__ == "__main__":
    kind, item_id = sys.argv[1], sys.argv[2]
    if kind == "hospital":
        problems = check_hospital_profile(item_id)
    elif kind == "procedure":
        problems = check_procedure_guide(item_id)
    else:
        sys.exit("kind must be 'hospital' or 'procedure'")
    if problems:
        print(f"{item_id}: {len(problems)} problem(s)")
        for pr in problems:
            print("  -", pr)
    else:
        print(f"{item_id}: OK, all checks passed")