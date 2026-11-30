#!/usr/bin/env python3
"""Schema 1.0 -> 1.1: the first vocabulary promotion (SCHEMA.md section 10).

`device.family` gains six makers, and `conditions` two conditions, that vocab_report.py found as `other_manufacturer` in three
or more papers. An exposure coded `other_manufacturer` whose `device.manufacturer` text names one
of them is relabelled; nothing else about it changes, and the free text stays, so the step is
reversible. Exposures the extractor coded `custom_built` or `not_reported` are left alone, since
that coding was a reading of the paper, not a vocabulary gap. Every record's schema_version
becomes "1.1". Idempotent: a second run changes nothing. Prints every relabelling.

  uv run scripts/promote_vocab_1_1.py            # dry run
  uv run scripts/promote_vocab_1_1.py --apply
"""

from __future__ import annotations

import argparse
import json
import re
import sys

from common import DATA

PROMOTE = {
    "neurgear": re.compile(r"\bneurgear\b", re.I),
    "acoustic_medsystems": re.compile(r"acoustic\s*med\s*systems", re.I),
    "ndtxducer": re.compile(r"ndtxducer", re.I),
    "fus_instruments": re.compile(r"\bfus\s+instruments\b", re.I),
    "navifus": re.compile(r"\bnavifus\b", re.I),
    "doppler_electronic": re.compile(r"doppler\s+electronic", re.I),
}

# conditions: `other` with this condition named in condition_other. The condition must open the
# text, so an autism study with comorbid ADHD stays `other`, and an ADHD study in hypertensive
# rats, or "blood pressure reduction (hypertension-relevant)" in normotensive rats, is not
# relabelled hypertension.
PROMOTE_CONDITION = {
    "adhd": re.compile(r"^\s*(adhd\b|attention.deficit)", re.I),
    "hypertension": re.compile(r"^\s*hypertension\b", re.I),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    relabelled = versioned = 0
    for f in sorted((DATA / "papers").glob("*.json")):
        rec = json.loads(f.read_text())
        changed = False
        for i, ex in enumerate(rec.get("exposures", [])):
            dev = ex.get("device") or {}
            if dev.get("family") != "other_manufacturer":
                continue
            hits = [fam for fam, rx in PROMOTE.items() if rx.search(dev.get("manufacturer") or "")]
            if len(hits) == 1:
                print(f"  {rec['citekey']:22s} exposures[{i}]  other_manufacturer -> {hits[0]}  ({dev.get('manufacturer')})")
                dev["family"] = hits[0]
                relabelled += 1
                changed = True
        conds = rec.get("conditions") or []
        if "other" in conds:
            hits = [c for c, rx in PROMOTE_CONDITION.items() if rx.search(rec.get("condition_other") or "")]
            if len(hits) == 1:
                print(f"  {rec['citekey']:22s} conditions    other -> {hits[0]}  ({rec.get('condition_other')})")
                rec["conditions"] = [c for c in conds if c != "other"] + [hits[0]]
                relabelled += 1
                changed = True
        if rec.get("schema_version") != "1.1":
            rec["schema_version"] = "1.1"
            versioned += 1
            changed = True
        if changed and args.apply:
            f.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    print(f"\n{relabelled} exposures relabelled; {versioned} records moved to schema 1.1"
          + ("" if args.apply else "  (dry run; --apply to write)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
