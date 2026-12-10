# scripts/check_seed.py
# Purpose: load the seed file and print a summary, to catch typos early.

import yaml

# Read and parse the YAML file into Python lists and dictionaries.
with open("seed/hospitals.yaml") as f:
    data = yaml.safe_load(f)

hospitals = data["hospitals"]
print("hospitals:", len(hospitals))

# Count how many hospitals offer each specialty.
counts = {}
for h in hospitals:
    for s in h["specialties"]:
        counts[s] = counts.get(s, 0) + 1
print("per specialty:", counts)

# --- Procedures ---
with open("seed/procedures.yaml") as f:
    procedures = yaml.safe_load(f)["procedures"]
print("procedures:", len(procedures))

# Every procedure's specialty must exist among the hospital specialties.
known = set(counts)
for p in procedures:
    if p["specialty"] not in known:
        print("UNKNOWN specialty:", p["id"], p["specialty"])

# Count procedures per specialty (expect 3 each).
per_spec = {}
for p in procedures:
    per_spec[p["specialty"]] = per_spec.get(p["specialty"], 0) + 1
print("procedures per specialty:", per_spec)


# --- FX and travel ---
with open("seed/fx_and_travel.yaml") as f:
    travel = yaml.safe_load(f)

rate = travel["fx"]["inr_per_aed"]
print("inr_per_aed:", rate)
# Example conversion: 4,00,000 INR into AED.
print("400000 INR in AED:", round(400000 / rate, 2))
print("required documents:", len(travel["uae_travel"]["required_documents"]))


# --- Policies and traps ---
with open("seed/policies.yaml") as f:
    policies = yaml.safe_load(f)["policies"]
with open("seed/traps.yaml") as f:
    traps = yaml.safe_load(f)["traps"]

print("policies:", len(policies))
statuses = {}
for p in policies:
    statuses[p["status"]] = statuses.get(p["status"], 0) + 1
print("policy status:", statuses)

types = {}
for t in traps:
    types[t["type"]] = types.get(t["type"], 0) + 1
print("traps:", len(traps), types)