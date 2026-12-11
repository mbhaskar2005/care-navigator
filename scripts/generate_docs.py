# scripts/generate_docs.py
# Purpose: generate a synthetic Markdown document from the seed facts.
# Usage:
#   python scripts/generate_docs.py hospital alder
#   python scripts/generate_docs.py procedure knee_replacement
#   python scripts/generate_docs.py policy payment_refund_v2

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
policies = {p["id"]: p for p in load("policies.yaml")["policies"]}
# UAE travel facts. (The FX rate is used by the currency tool, not by documents.)
travel = load("fx_and_travel.yaml")["uae_travel"]

# The four travel documents: id -> (title, facts to give the model).
TRAVEL_DOCS = {
    "uae_visa": ("UAE Patients: Medical Travel Pass", travel["visa"]),
    "uae_documents": ("UAE Patients: Required Documents",
                      {"required_documents": travel["required_documents"]}),
    "uae_flights": ("UAE Patients: Flights and Fit-to-Fly", travel["flights"]),
    "uae_recovery_stay": ("UAE Patients: Recovery Stay in India",
                          travel["recovery_stay"]),
}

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


def policy_facts(policy_id):
    """Collect every fact the model may use for one policy document."""
    p = policies[policy_id]
    facts = {"title": p["title"], "version": p["version"],
             "effective_date": str(p["effective_date"]),
             "status": p["status"], "policy_terms": p["facts"]}
    # An old policy must point to the policy that replaced it.
    if "superseded_by" in p:
        new = policies[p["superseded_by"]]
        facts["superseded_by"] = {"title": new["title"],
                                  "version": new["version"],
                                  "effective_date": str(new["effective_date"])}
    return facts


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
POLICY_RULES = (
    "Write a policy document in Markdown for medical-tourism coordinators.\n"
    "RULES:\n"
    "- Use ONLY the facts below. Invent nothing: no legal references, "
    "contacts, fees, deadlines or exceptions that are not given.\n"
    "- Write every number as digits, for example '30 percent' or "
    "'10 working days'.\n"
    "- Near the top, state the version and the effective date exactly as "
    "given (for example 2026-07-01).\n"
    "- Turn true/false facts into plain sentences.\n"
    "- If status is 'superseded', begin with a clear notice that this "
    "version has been replaced by the policy named in superseded_by "
    "(give its title, version and effective date), and that coordinators "
    "must use the newer one.\n"
    "- Start with a '# ' title, then short sections. 200 to 300 words.\n\n"
)
TRAVEL_RULES = (
    "Write a travel guide in Markdown for medical-tourism coordinators "
    "helping patients from the UAE.\n"
    "RULES:\n"
    "- Use ONLY the facts below. Invent nothing: no real visa names, fees, "
    "airlines, embassies, websites or deadlines.\n"
    "- This is a fictional scheme. Cover only UAE patients and never mention "
    "any other country.\n"
    "- Write every number as digits. Write amounts like 'INR 4,000' and "
    "'INR 3,500 per night'. Write flight hours like '3.5 to 4.5 hours'.\n"
    "- Copy the pass name and every list item exactly as given.\n"
    "- Do not state a version or an effective date.\n"
        "- Do not add examples, sample stays, calculations or totals. Give only "
    "the per-night amounts as listed.\n"
    "- If the facts say something is NOT included in a price, write the "
    "words 'not included'.\n"
    "- Use the phrase 'fit-to-fly letter' where the facts mention it.\n"
    "- Start with a '# ' title (use document_title), then short sections. "
    "200 to 300 words.\n\n"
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
    elif kind == "policy":
        p = policies[item_id]
        facts, rules = policy_facts(item_id), POLICY_RULES
        # Version, date and status come straight from the seed.
        meta = {"doc_type": "policy", "hospital": None, "procedure": None,
                "country": None, "version": p["version"],
                "effective_date": str(p["effective_date"]),
                "status": p["status"]}
        path = OUT / "policies" / f"{item_id}.md"
        footer = "_Synthetic document: fictional policy, for training use only._"
    elif kind == "travel":
        title, details = TRAVEL_DOCS[item_id]
        facts = {"document_title": title, "country": "UAE", "details": details}
        rules = TRAVEL_RULES
        # country is set, so RAG can later filter documents by country.
        meta = {"doc_type": "travel_guide", "hospital": None,
                "procedure": None, "country": "UAE"}
        path = OUT / "travel" / f"{item_id}.md"
        footer = "_Synthetic document: fictional travel scheme, for training use only._"
    else:
        sys.exit("kind must be 'hospital', 'procedure', 'policy' or 'travel'")

    body = write_body(rules, facts)
    # Default metadata for kinds that do not carry their own version info.
    if "version" not in meta:
        meta.update({"version": 1, "effective_date": "2026-07-01",
                     "status": "current"})
    text = "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n\n" \
           + body.strip() + "\n\n" + footer + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)   # create folder if missing
    path.write_text(text)
    print("written:", path)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])   # e.g. policy payment_refund_v2