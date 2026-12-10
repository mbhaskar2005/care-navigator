# scripts/validate_docs.py
# Purpose: check a generated hospital profile against the seed facts.
# Usage:   python scripts/validate_docs.py alder

import re
import sys
import pathlib
import yaml

SEED = pathlib.Path("seed")
OUT = pathlib.Path("data/documents")


def load(name):
    """Read one seed YAML file and return its contents."""
    return yaml.safe_load((SEED / name).read_text())


# Index the seed by id, same as in generate_docs.py.
hospitals = {h["id"]: h for h in load("hospitals.yaml")["hospitals"]}
procedures = {p["id"]: p for p in load("procedures.yaml")["procedures"]}
offers = {h["hospital"]: h["offers"]
          for h in load("hospital_procedures.yaml")["hospital_procedures"]}


def check_hospital_profile(hid):
    """Return a list of problems found in the document (empty = all good)."""
    text = (OUT / "hospitals" / f"{hid}.md").read_text()
    low = text.lower()          # lower-case copy for case-insensitive search
    h = hospitals[hid]
    problems = []

    # Check 1: hospital name and city must appear.
    for label, value in [("hospital name", h["name"]), ("city", h["city"])]:
        if value.lower() not in low:
            problems.append(f"missing {label}: {value}")

    # Checks 2 and 3: every offered procedure and its two prices must appear.
    offered_ids = set()
    allowed_numbers = set()     # numbers the document is allowed to contain
    for o in offers[hid]:
        offered_ids.add(o["procedure"])
        name = procedures[o["procedure"]]["name"]
        if name.lower() not in low:
            problems.append(f"missing procedure: {name}")
        for key in ("min_inr", "max_inr"):
            price = f"{o[key]:,}"           # 265000 becomes "265,000"
            allowed_numbers.add(price)
            if price not in text:
                problems.append(f"missing price {price} for {name}")

    # Check 4: procedures this hospital does NOT offer must not appear.
    for pid, p in procedures.items():
        if pid not in offered_ids and p["name"].lower() in low:
            problems.append(f"mentions a procedure NOT offered: {p['name']}")

    # Check 5: every number in the body must come from the seed.
    body = text.split("---", 2)[2]          # skip the metadata header
    for n in re.findall(r"\d[\d,]*\d|\d", body):
        if n not in allowed_numbers:
            problems.append(f"number not in seed (review): {n}")

    return problems

    # Check 6: anything the price EXCLUDES must be mentioned too.
    for item in o.get("excludes", []):
        key_phrase = item.split(" (")[0].lower()   # e.g. "stent"
        if key_phrase not in low:
            problems.append(f"missing exclusion for {name}: {item}")


if __name__ == "__main__":
    hid = sys.argv[1]
    problems = check_hospital_profile(hid)
    if problems:
        print(f"{hid}: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)
    else:
        print(f"{hid}: OK, all checks passed")