#!/usr/bin/env python3
"""Schema 1.1 -> 1.2: the second vocabulary promotion (SCHEMA.md section 10).

`device.family` gains `greenvalley_braintech` and `deepson_bio`. GreenValley never reached
vocab_report.py's threshold because the papers spell it six different ways -- GreenValley
BrainTech, Green Valley Brain Medical Technology, Zhongke Green Valley -- and the report counts
each spelling separately; the model number GVBT-1-A001 links them. An exposure coded
`other_manufacturer` whose `device.manufacturer` names one of the two makers is relabelled;
nothing else changes and the free text stays, so the step is reversible. Exposures coded
`custom_built` or `not_reported` are left alone, as in 1.1: that coding was a reading of the
paper, not a vocabulary gap.

It also corrects, rather than promotes, the transducers whose maker is ndtXducer LLC: a
manufacturer naming NDT (but not Olympus NDT, which is Olympus) together with an IBP model
number is `ndtxducer`, a value 1.1 already added. Those four exposures sit under three
different families today, 2026niu and 2027zhu describing the same IBP0106 transducer. Here the
current family does not gate the change, because the maker is named in the record and the
disagreement is the error being fixed.

Every record's schema_version becomes "1.2". Idempotent: a second run changes nothing. Prints
every relabelling.

  uv run scripts/promote_vocab_1_2.py            # dry run
  uv run scripts/promote_vocab_1_2.py --apply
"""

from __future__ import annotations

import argparse
import json
import re

from common import DATA

# other_manufacturer -> the new family, on the maker named in device.manufacturer.
PROMOTE = {
    "greenvalley_braintech": re.compile(r"green\s*valley", re.I),
    "deepson_bio": re.compile(r"deep\s*son\b", re.I),
}

# The ndtXducer correction, applied whatever the current family. "Olympus NDT" is Olympus's own
# NDT division and keeps olympus_panametrics; its models are V- and A-series, never IBP.
NDT_MAKER = re.compile(r"(?<!olympus\s)\bndt\b", re.I)
NDT_MODEL = re.compile(r"\bIBP\s*[\d.]", re.I)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    relabelled = corrected = versioned = 0
    for f in sorted((DATA / "papers").glob("*.json")):
        rec = json.loads(f.read_text())
        changed = False
        for i, ex in enumerate(rec.get("exposures", [])):
            dev = ex.get("device") or {}
            maker, model = dev.get("manufacturer") or "", dev.get("model") or ""
            fam = dev.get("family")
            if fam != "ndtxducer" and NDT_MAKER.search(maker) and NDT_MODEL.search(model):
                print(f"  {rec['citekey']:22s} exposures[{i}]  {fam} -> ndtxducer  ({maker}, {model})")
                dev["family"] = "ndtxducer"
                corrected += 1
                changed = True
                continue
            if fam != "other_manufacturer":
                continue
            hits = [n for n, rx in PROMOTE.items() if rx.search(maker)]
            if len(hits) == 1:
                print(f"  {rec['citekey']:22s} exposures[{i}]  other_manufacturer -> {hits[0]}  ({maker})")
                dev["family"] = hits[0]
                relabelled += 1
                changed = True
        if rec.get("schema_version") != "1.2":
            rec["schema_version"] = "1.2"
            versioned += 1
            changed = True
        if changed and args.apply:
            f.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    print(f"\n{relabelled} exposures relabelled, {corrected} corrected to ndtxducer; "
          f"{versioned} records moved to schema 1.2"
          + ("" if args.apply else "  (dry run; --apply to write)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
