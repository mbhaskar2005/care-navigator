# scripts/generate_docs.py
# Purpose: generate a synthetic Markdown document from the seed facts.
# Usage:   python scripts/generate_docs.py alder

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


def write_body(facts):
    """Ask Haiku to write the document body from the facts only."""
    prompt = (
        "Write a hospital profile in Markdown for an internal knowledge base.\n"
        "RULES:\n"
        "- Use ONLY the facts below. Invent nothing: no doctors, addresses, "
        "years, awards, statistics or accreditations.\n"
        "- Write prices exactly as given, like 'INR 265,000 to 400,000'.\n"
        "- If something is not in the facts, leave it out.\n"
        "- Start with a '# ' title, then short sections. 250 to 350 words.\n\n"
        "FACTS:\n" + yaml.safe_dump(facts, sort_keys=False)
    )
    resp = client.messages.create(
        model=MODEL, max_tokens=4000,   # raised: thinking tokens count too
        messages=[{"role": "user", "content": prompt}],
    )
    # Warn if the reply was cut off by the token limit.
    if resp.stop_reason == "max_tokens":
        print("WARNING: reply was cut off, raise max_tokens")
    # Keep only the blocks of type "text"; skip any "thinking" blocks.
    return "".join(b.text for b in resp.content if b.type == "text")


def main(hospital_id):
    body = write_body(hospital_facts(hospital_id))
    # Metadata is written by OUR code, never by the model.
    meta = {"doc_type": "hospital_profile", "hospital": hospital_id,
            "procedure": None, "country": None,
            "version": 1, "effective_date": "2026-07-01", "status": "current"}
    footer = "_Synthetic document: fictional hospital, for training use only._"
    text = "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n\n" \
           + body.strip() + "\n\n" + footer + "\n"
    path = OUT / "hospitals" / f"{hospital_id}.md"
    path.write_text(text)
    print("written:", path)


if __name__ == "__main__":
    main(sys.argv[1])   # the hospital id typed after the script name