# scripts/validate_docs.py
# Purpose: check a generated document against the seed facts.
# Usage:
#   python scripts/validate_docs.py hospital alder
#   python scripts/validate_docs.py procedure knee_replacement
#   python scripts/validate_docs.py policy payment_refund_v2
#   python scripts/validate_docs.py travel uae_visa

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
policies = {p["id"]: p for p in load("policies.yaml")["policies"]}

# Same travel facts as in generate_docs.py.
travel = load("fx_and_travel.yaml")["uae_travel"]
TRAVEL_DOCS = {
    "uae_visa": ("UAE Patients: Medical Travel Pass", travel["visa"]),
    "uae_documents": ("UAE Patients: Required Documents",
                      {"required_documents": travel["required_documents"]}),
    "uae_flights": ("UAE Patients: Flights and Fit-to-Fly", travel["flights"]),
    "uae_recovery_stay": ("UAE Patients: Recovery Stay in India",
                          travel["recovery_stay"]),
}
# The library covers UAE patients only, so no other country may appear.
OTHER_COUNTRIES = ["saudi", "qatar", "kuwait", "oman", "bahrain"]

# Reverse index: for each procedure, which hospitals offer it (and the offer).
offered_at = {}
for hid, offer_list in offers.items():
    for o in offer_list:
        offered_at.setdefault(o["procedure"], []).append((hid, o))


def body_of(text):
    """Return the document text without the metadata header."""
    return text.split("---", 2)[2]


def unknown_numbers(text, allowed):
    """List numbers in the body that are not in the allowed set."""
    body = body_of(text)
    # Remove list numbering such as "1. " or "2) " at the start of a line,
    # because those digits are formatting, not facts.
    body = re.sub(r"(?m)^\s*\d+[.)]\s", "", body)
    # "1 follow-up consultation" is the seed's "One follow-up consultation"
    # written with a digit, so it is not a new fact.
    body = re.sub(r"\b1 follow-up", "follow-up", body)
    return [n for n in re.findall(r"\d[\d,]*\d|\d", body) if n not in allowed]


def has_number(body, n):
    """True if the whole number n appears in the body (not inside a bigger one)."""
    return re.search(rf"(?<![\d,]){re.escape(n)}(?![\d,])", body) is not None


def fact_numbers(value):
    """Collect every number found anywhere inside a facts structure."""
    if isinstance(value, bool):          # True/False count as ints in Python
        return set()
    if isinstance(value, int):
        return {f"{value:,}"}            # 4000 becomes "4,000"
    if isinstance(value, float):         # 3.5 becomes "3.5" plus "3" and "5"
        return {str(value)} | set(str(value).split("."))
    if isinstance(value, str):           # digits inside text, e.g. "30 days"
        return set(re.findall(r"\d+", value))
    if isinstance(value, dict):
        items = value.values()
    elif isinstance(value, list):
        items = value
    else:
        return set()
    found = set()
    for v in items:
        found |= fact_numbers(v)
    return found


def short_strings(value, limit=30):
    """Collect short text facts (up to `limit` characters) from a structure."""
    if isinstance(value, str):
        return {value} if len(value) <= limit else set()
    if isinstance(value, dict):
        items = value.values()
    elif isinstance(value, list):
        items = value
    else:
        return set()
    found = set()
    for v in items:
        found |= short_strings(v, limit)
    return found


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


def check_policy(pid):
    """Return a list of problems in a policy document (empty = all good)."""
    text = (OUT / "policies" / f"{pid}.md").read_text()
    low = text.lower()
    body = body_of(text)
    p = policies[pid]
    problems = []

    # The title (without a bracketed suffix like "(old version)") must appear.
    title = p["title"].split(" (")[0]
    if title.lower() not in low:
        problems.append(f"missing title: {title}")

    # Numbers allowed: fact numbers, the version, and the date parts.
    allowed = fact_numbers(p["facts"]) | {str(p["version"])}
    allowed |= set(re.findall(r"\d+", str(p["effective_date"])))

    # Every number fact and every short text fact must appear in the body.
    for n in fact_numbers(p["facts"]):
        if not has_number(body, n):
            problems.append(f"missing number fact: {n}")
    for s in short_strings(p["facts"]):
        if s.lower() not in low:
            problems.append(f"missing fact text: {s}")

    # Status: an old policy must say it is superseded; a current one must not.
    if p["status"] == "superseded":
        if "superseded" not in low:
            problems.append("superseded policy has no 'superseded' notice")
        new = policies[p["superseded_by"]]
        allowed |= {str(new["version"])}
        allowed |= set(re.findall(r"\d+", str(new["effective_date"])))
    elif "superseded" in low:
        problems.append("current policy talks about being superseded")

    # A current policy must not repeat numbers that only the OLD version had.
    for old in policies.values():
        if old.get("superseded_by") == pid:
            old_only = fact_numbers(old["facts"]) - fact_numbers(p["facts"])
            for n in old_only:
                if has_number(body, n):
                    problems.append(f"contains old-policy number: {n}")

    for n in unknown_numbers(text, allowed):
        problems.append(f"number not in seed (review): {n}")
    return problems


def check_travel_doc(did):
    """Return a list of problems in a travel document (empty = all good)."""
    text = (OUT / "travel" / f"{did}.md").read_text()
    low = text.lower()
    body = body_of(text)
    title, facts = TRAVEL_DOCS[did]
    problems = []

    # The document must be about the UAE and no other country.
    if "uae" not in low:
        problems.append("does not mention the UAE")
    for country in OTHER_COUNTRIES:
        if country in low:
            problems.append(f"mentions out-of-scope country: {country}")

    # Every number fact and every short text fact must appear.
    for n in fact_numbers(facts):
        if not has_number(body, n):
            problems.append(f"missing number fact: {n}")
    for s in short_strings(facts, limit=40):
        if s.lower() not in low:
            problems.append(f"missing fact text: {s}")

    # Document-specific checks.
    if did == "uae_flights" and "fit-to-fly" not in low:
        problems.append("missing the fit-to-fly rule")
    if did == "uae_recovery_stay":
        if "not included" not in low:
            problems.append("must say apartment cost is 'not included'")
        # Each city's price must appear close after the city name.
        for city, price in facts["apartment_inr_per_night"].items():
            p = f"{price:,}"
            pattern = rf"{re.escape(city)}.{{0,60}}{re.escape(p)}"
            if not re.search(pattern, body, re.I | re.S):
                problems.append(f"{city} is not paired with INR {p}")

    for n in unknown_numbers(text, fact_numbers(facts)):
        problems.append(f"number not in seed (review): {n}")
    return problems


if __name__ == "__main__":
    kind, item_id = sys.argv[1], sys.argv[2]
    if kind == "hospital":
        problems = check_hospital_profile(item_id)
    elif kind == "procedure":
        problems = check_procedure_guide(item_id)
    elif kind == "policy":
        problems = check_policy(item_id)
    elif kind == "travel":
        problems = check_travel_doc(item_id)
    else:
        sys.exit("kind must be 'hospital', 'procedure', 'policy' or 'travel'")
    if problems:
        print(f"{item_id}: {len(problems)} problem(s)")
        for pr in problems:
            print("  -", pr)
    else:
        print(f"{item_id}: OK, all checks passed")