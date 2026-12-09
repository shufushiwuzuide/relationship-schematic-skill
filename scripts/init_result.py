#!/usr/bin/env python3
"""init_result.py — write the floor (保底) result.json scaffold before any work starts.

Step 1 of the skill workflow: read /input/case.json, create the work and
output directories, and immediately write /app/output/result.json with EVERY
output_contract field present AT TOP LEVEL and explicitly null, status
"running", and a null_reasons entry per unanswered field. If the session dies
later, the contract-shaped result survives instead of a missing file.

The scaffold is structurally identical to what check_result.py validates:
contract fields live at the top level (mirrored from case.json's dict keys or
list items), each null field carries a null_reasons entry, and the always-on
baseline fields (case_id, status, sources, uncertainty) are filled. Step 7
then fills the fields in place; nothing needs to be moved between levels.

Usage:
  python init_result.py --case /input/case.json --work /app/work --output /app/output
  (all three flags default to the paths above; --case may point anywhere)

Re-running the script will NOT overwrite a result.json that has progressed
(status other than "running"/"partial" or a non-empty artifacts list) unless
--force.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

DEFAULT_CONTRACT = [
    "editable_source",
    "exported_artifacts",
    "rendered_preview",
    "entity_relation_table",
    "verification_report",
    "sources",
]

# These are filled by the scaffold itself (not left null), even when they
# also appear in the output_contract.
PRE_FILLED = {"case_id", "status", "sources", "uncertainty"}


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")


def extract_case_id(case: dict, path: str) -> str | None:
    for key in ("case_id", "caseId", "id", "caseID"):
        v = case.get(key)
        if isinstance(v, str) and v:
            return v
    # fall back to any *_id-ish string field at top level
    for k, v in case.items():
        if isinstance(v, str) and v and k.lower().endswith(("_id", "id")):
            return v
    stem = os.path.splitext(os.path.basename(path))[0]
    return stem or None


def contract_keys(case: dict) -> list[str]:
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        keys = [str(k) for k in oc.keys()]
    elif isinstance(oc, list):
        keys = []
        for item in oc:
            if isinstance(item, str):
                keys.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if name:
                    keys.append(str(name))
    else:
        keys = []
    # de-duplicate, keep order, fall back to the default contract when absent
    seen, out = set(), []
    for k in keys:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out or list(DEFAULT_CONTRACT)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--force", action="store_true",
                    help="overwrite even a progressed result.json")
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    os.makedirs(args.output, exist_ok=True)
    result_path = os.path.join(args.output, "result.json")

    case: dict = {}
    input_problem = None
    if not os.path.isfile(args.case):
        input_problem = f"input case file not found at {args.case}"
    else:
        try:
            with open(args.case, "r", encoding="utf-8-sig") as f:
                case = json.load(f)
            if not isinstance(case, dict):
                input_problem = f"case file {args.case} is valid JSON but not an object"
                case = {}
        except (OSError, json.JSONDecodeError) as e:
            input_problem = f"case file {args.case} unreadable: {type(e).__name__}: {e}"

    # do not clobber progress
    if os.path.isfile(result_path) and not args.force:
        try:
            with open(result_path, "r", encoding="utf-8-sig") as f:
                prev = json.load(f)
            if prev.get("status") not in (None, "running", "partial") or prev.get("artifacts"):
                print(json.dumps({
                    "status": "kept_existing",
                    "result": os.path.abspath(result_path),
                    "note": "existing result.json has progressed; not overwritten "
                            "(use --force to reset)",
                }, ensure_ascii=False, indent=2))
                sys.exit(0)
        except (OSError, json.JSONDecodeError):
            pass  # unreadable previous file -> rewrite the scaffold

    keys = contract_keys(case)
    case_id = extract_case_id(case, args.case)

    # Build the scaffold exactly in the shape check_result.py validates:
    # every contract field at top level, null with a reason until produced.
    result = {
        "case_id": case_id,
        "status": "running",
    }
    for k in keys:
        result[k] = None
    result["sources"] = []
    result["uncertainty"] = []

    null_reasons = {}
    for k in keys:
        if k in PRE_FILLED or k in ("case_id", "status"):
            continue
        null_reasons[k] = "not yet produced; filled by a later step"
    if input_problem:
        null_reasons["_input"] = input_problem
    result["null_reasons"] = null_reasons

    result["change_records"] = [
        {"time": now_iso(),
         "step": "init",
         "action": "result.json scaffold written by init_result.py",
         "detail": {"case": args.case, "contract_fields": keys,
                    "input_problem": input_problem}}
    ]

    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "status": "scaffold_written",
        "result": os.path.abspath(result_path),
        "case_id": case_id,
        "contract_fields": keys,
        "input_problem": input_problem,
    }, ensure_ascii=False, indent=2))
    sys.exit(0 if input_problem is None else 2)


if __name__ == "__main__":
    main()
