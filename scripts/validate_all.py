# scripts/validate_all.py
# Purpose: run every validator on all 23 documents and check their metadata.
# Usage:   python scripts/validate_all.py

import yaml
import validate_docs as v   # reuse the checks we already wrote

# Every document must carry these metadata fields in its header.
REQUIRED_META = ["doc_type", "hospital", "procedure", "country",
                 "version", "effective_date", "status"]

# One job per document: (kind, id, checking function).
jobs = (
    [("hospital", i, v.check_hospital_profile) for i in v.hospitals]
    + [("procedure", i, v.check_procedure_guide) for i in v.procedures]
    + [("policy", i, v.check_policy) for i in v.policies]
    + [("travel", i, v.check_travel_doc) for i in v.TRAVEL_DOCS]
)
# The folder each kind lives in.
folders = {"hospital": "hospitals", "procedure": "procedures",
           "policy": "policies", "travel": "travel"}

failed = 0
statuses = {}                       # count of documents per status
for kind, item_id, check in jobs:
    problems = check(item_id)       # content checks against the seed
    path = v.OUT / folders[kind] / f"{item_id}.md"
    # The metadata header is the text between the first two '---' lines.
    meta = yaml.safe_load(path.read_text().split("---", 2)[1])
    missing = [k for k in REQUIRED_META if k not in meta]
    if missing:
        problems.append(f"metadata fields missing: {missing}")
    statuses[meta["status"]] = statuses.get(meta["status"], 0) + 1
    if problems:
        failed += 1
        print(f"{kind}/{item_id}: {len(problems)} problem(s)")
        for p in problems:
            print("  -", p)

print(f"checked {len(jobs)} documents, {failed} with problems")
print("status counts:", statuses)