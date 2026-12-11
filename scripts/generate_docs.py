# scripts/generate_docs.py
# Purpose: generate a synthetic Markdown document from the seed facts.
# Usage:
#   python scripts/generate_docs.py hospital alder
#   python scripts/generate_docs.py procedure knee_replacement

import sys
import pathlib
import yaml
import anthropic

MODEL = "claude-haiku-5-5"
SEED = pathlib.Path("seed")
OUT = pathlib.Path("data/documents")
client = anthropic.Anthropic()


def load(name):
    """Read one seed YAML file and return its contents."""
    return yaml.safe_load((SEED / name).read_text())


# Load the seed and index it by id so we can look things up quickly.
hospitals = {h["id"]: h for h in load("hospitals.yaml")["hospitals"]}
procedures = {p["id"]: p for p in load("procedures.yaml")["procedures"]}
offers = {h["hospital"]: h["offers"]
          for h in load("hospital_procedures.yaml")["hospital_procedures"]}

# Reverse index: for each procedure, which hospitals offer it (and the offer).
offered_at = {}
for hid, offer_list in offers.items():
    for o in offer_list:
        offered_at.setdefault(o["procedure"], []).append((hid, o))


def hospital_facts(hospital_id):
    """Collect every fact the model may use for one hospital profile."""
    h = hospitals[hospital_id]
    offered = []
    for o in offers[hospital_id]:
        offered.append({
            "procedure": procedures[o["procedure"]]["name"],
            "price_range_inr": f'{o["min_inr"]:,} to {o["max_inr"]:,}',
            "includes": o["includes"],
            "excludes": o.get("excludes", []),   # empty if none
        })
    return {"hospital": h["name"], "city": h["city"],
            "specialties": h["specialties"], "procedures_offered": offered}


def procedure_facts(procedure_id):
    """Collect every fact the model may use for one procedure guide."""
    p = procedures[procedure_id]
    where = []
    for hid, o in offered_at[procedure_id]:
        where.append({
            "hospital": hospitals[hid]["name"],
            "city": hospitals[hid]["city"],
            "price_range_inr": f'{o["min_inr"]:,} to {o["max_inr"]:,}',
            "includes": o["includes"],
            "excludes": o.get("excludes", []),
        })
    return {"procedure": p["name"], "specialty": p["specialty"],
            "hospital_days": p["hospital_days"],
            "recovery_days": p["recovery_days"],
            "total_days_in_city": p["hospital_days"] + p["recovery_days"],
            "offered_at": where}


# The rules differ per kind of document.
HOSPITAL_RULES = (
    "Write a hospital profile in Markdown for an internal knowledge base.\n"
    "RULES:\n"
    "- Use ONLY the facts below. Invent nothing: no doctors, addresses, "
    "years, awards, statistics or accreditations.\n"
    "- Write prices exactly as given, like 'INR 265,000 to 400,000'.\n"
    "- If something is not in the facts, leave it out.\n"
    "- Start with a '# ' title, then short sections. 250 to 350 words.\n\n"
)
PROCEDURE_RULES = (
    "Write a procedure guide in Markdown for medical-tourism coordinators.\n"
    "RULES:\n"
    "- Use ONLY the facts below, except for one or two generic plain-language "
    "sentences saying what the procedure is.\n"
    "- No statistics, success rates, risks, recovery claims or medical advice.\n"
    "- Mention only hospitals listed under offered_at. Never mention any "
    "other hospital.\n"
    "- Write all numbers as digits (for example '5 days'). Write prices "
    "exactly like 'INR 265,000 to 400,000'.\n"
    "- Show the typical stay: days in hospital, recovery days in the city, "
    "and the total.\n"
    "- If hospital_days is 0, say it is outpatient with no admission.\n"
    "- If a price excludes something, say so clearly beside that hospital.\n"
    "- Start with a '# ' title, then short sections. 300 to 400 words.\n\n"
)


def write_body(rules, facts):
    """Ask Haiku to write the document body from the rules and facts."""
    prompt = rules + "FACTS:\n" + yaml.safe_dump(facts, sort_keys=False)
    resp = client.messages.create(
        model=MODEL, max_tokens=4000,   # thinking tokens count too
        messages=[{"role": "user", "content": prompt}],
    )
    # Warn if the reply was cut off by the token limit.
    if resp.stop_reason == "max_tokens":
        print("WARNING: reply was cut off, raise max_tokens")
    # Keep only the blocks of type "text"; skip any "thinking" blocks.
    return "".join(b.text for b in resp.content if b.type == "text")


def main(kind, item_id):
    # Decide the facts, rules, metadata and file path for this kind.
    if kind == "hospital":
        facts, rules = hospital_facts(item_id), HOSPITAL_RULES
        meta = {"doc_type": "hospital_profile", "hospital": item_id,
                "procedure": None, "country": None}
        path = OUT / "hospitals" / f"{item_id}.md"
        footer = "_Synthetic document: fictional hospital, for training use only._"
    elif kind == "procedure":
        facts, rules = procedure_facts(item_id), PROCEDURE_RULES
        meta = {"doc_type": "procedure_guide", "hospital": None,
                "procedure": item_id, "country": None}
        path = OUT / "procedures" / f"{item_id}.md"
        footer = "_Synthetic document: fictional data, for training use only._"
    else:
        sys.exit("kind must be 'hospital' or 'procedure'")

    body = write_body(rules, facts)
    # Common metadata is written by OUR code, never by the model.
    meta.update({"version": 1, "effective_date": "2026-07-01",
                 "status": "current"})
    text = "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n\n" \
           + body.strip() + "\n\n" + footer + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)   # create folder if missing
    path.write_text(text)
    print("written:", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])   # e.g. procedure knee_replacement