#!/usr/bin/env python3
"""Print the current state of the archive.

Every number is computed, so none is written into documents by hand.

  uv run scripts/status.py
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
from collections import Counter

from common import load_screening, DATA, LIBRARY, CANDIDATES, TEXT, TEXT_SUFFIX, read_json

OOS = LIBRARY / "_out_of_scope"


def main() -> int:
    man = (read_json(DATA / "manifest.json", {}) or {}).get("papers", {})
    cands = (read_json(DATA / "sweep-candidates.json", {}) or {}).get("candidates", {})
    v = load_screening()
    held = {(p.get("doi") or "").lower() for p in man.values()}

    print("ARCHIVE")
    print(f"  papers in the manifest      {len(man)}")
    for cls, n in Counter(p.get("record_class") for p in man.values()).most_common():
        print(f"      {cls or 'unclassified':22} {n}")
    print(f"  parked by a scope ruling    {sum(1 for x in v.values() if x.get('parked_class')):>5}"
          f"   (data/parked-regeneration.md)")

    print("\nFILES")
    lib = {p.stem for p in LIBRARY.glob("*.pdf")}
    txt = {p.stem for p in TEXT.glob(f"*{TEXT_SUFFIX}")}
    print(f"  library PDFs                {len(lib)}")
    print(f"  extracted markdown          {len(txt)}"
          f"   {'MISMATCH ' + str(len(lib ^ txt)) if lib ^ txt else '(1:1, clean)'}")
    print(f"  out of scope (parked PDFs)  {len(list(OOS.glob('*.pdf')))}")
    print(f"  candidates waiting          {len(list(CANDIDATES.glob('*.pdf')))}")

    print("\nSCREENING")
    print(f"  decisions recorded          {len(v)}")
    print(f"  sweep candidates harvested  {len(cands)}")
    undecided = [d for d in cands if d not in v and d not in held]
    print(f"  still unscreened            {len(undecided)}")
    unspec = [d for d, x in v.items() if x.get("verdict") == "unspecified"]
    print(f"  awaiting a decision         {len(unspec)}"
          f"   (data/needs-decision.md)")

    # No want-list number here. acquire.py owns that calculation: it dedups
    # against held titles as well as DOIs and re-applies the parts of the bar
    # that need no judgement, so a second implementation would disagree with it,
    # and wanted.csv goes stale as papers are filed.
    print("  want-list                   run acquire.py, then open data/wanted.html")

    print("\nEXTRACTION")
    recs = []
    for f in sorted((DATA / "papers").glob("*.json")):
        try:
            recs.append(json.loads(f.read_text()))
        except json.JSONDecodeError:
            print(f"  UNREADABLE {f.name}")
    print(f"  records in data/papers      {len(recs)} of {len(man)} papers")
    if recs:
        exposures = sum(len(r.get("exposures", [])) for r in recs)
        flags = sum(len(r.get("provenance", {}).get("flags", [])) for r in recs)
        stripped = sum(1 for r in recs for fl in r.get("provenance", {}).get("flags", []) if fl.get("reason", "").startswith("value removed"))
        second = [v for r in recs for v in (r.get("provenance", {}).get("second_pass") or {}).values()]
        human = sum(1 for r in recs if r.get("provenance", {}).get("human_edited"))
        print(f"  exposures                   {exposures}")
        print(f"  extractor flags             {flags}   (of which {stripped} values removed for a missing quote)")
        if second:
            dis = sum(1 for x in second if x == "disagree")
            print(f"  second pass                 {len(second)} fields, {dis} disagree ({100 * dis / len(second):.1f}%)")
            tb = [v for r in recs for v in (r.get("provenance", {}).get("tiebreak") or {}).values()]
            if tb:
                fixed = sum(1 for x in tb if x in ("second", "neither"))
                open_ = sum(1 for x in tb if x in ("both_defensible", "unresolvable"))
                print(f"  tie-break                   {len(tb)} fields ruled, {fixed} values corrected, {open_} left open")
        else:
            print("  second pass                 not run")
        print(f"  human-edited records        {human}")
        abstracts = sum(1 for r in recs if (read_json(DATA / "abstracts" / f"{r['citekey']}.json", {}) or {}).get("text"))
        print(f"  with an abstract            {abstracts}")
        print("  vocabulary tail             run vocab_report.py")
    print("  site data                   run build_site.py (writes into the website checkout); then `npm run build` there")

    return 0


if __name__ == "__main__":
    sys.exit(main())
