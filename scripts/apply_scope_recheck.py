#!/usr/bin/env python3
"""Resolve the papers held in data/scope-recheck.json, from a rulings file.

A paper reaches that list when it passed screening on its abstract and the extractor
then judged it outside the bar on the full text. It stays counted in the archive but
`build_site.py` skips it, so the public count runs short until someone rules.

A ruling is `keep` or `exclude`. Keep drops the paper from the list and changes nothing
else: the record was always valid, it was only held back. Exclude is the demotion the
list's own note describes, and it touches five places:

  1. data/papers/<citekey>.json   deleted
  2. data/text/<stem>.md          deleted (out-of-scope papers keep the PDF only)
  3. library/<stem>.pdf           moved to library/_out_of_scope/
  4. data/excluded.json           entry appended, count bumped
  5. data/screening.jsonl         verdict replaced, through common.record_screening

  uv run scripts/apply_scope_recheck.py RULINGS.json            # dry run
  uv run scripts/apply_scope_recheck.py RULINGS.json --apply

The rulings file is a JSON array of objects carrying at least citekey, outcome and
reason, and criterion on every exclusion. Rulings must cover the held list exactly:
a missing or unknown citekey stops the run before anything is written, as does a paper
whose PDF the ingest index cannot name.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import common  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LIBRARY = ROOT / "library"
OUT_OF_SCOPE = LIBRARY / "_out_of_scope"
TEXT = DATA / "text"


def by_doi() -> dict[str, dict]:
    """The ingest index, keyed by DOI: it names each paper's PDF, title, journal and year."""
    records = json.loads(pathlib.Path(common.INGEST).read_text())["records"]
    out: dict[str, dict] = {}
    for rec in records.values():
        doi = (rec.get("doi") or "").lower()
        if doi and not rec.get("is_supplementary"):
            out.setdefault(doi, rec)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rulings", help="JSON array of {citekey, outcome, criterion, reason}")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--run", default="scope_recheck", help="name recorded in the screening ledger")
    ap.add_argument("--screened-by", default="paper-screener/opus (scope recheck, full text)")
    args = ap.parse_args()

    held = json.loads((DATA / "scope-recheck.json").read_text())
    rulings = json.loads(pathlib.Path(args.rulings).read_text())
    ruled = {r["citekey"]: r for r in rulings}

    missing = sorted(set(held["papers"]) - set(ruled))
    unknown = sorted(set(ruled) - set(held["papers"]))
    if missing or unknown:
        for k in missing:
            print(f"  no ruling for {k}")
        for k in unknown:
            print(f"  {k} is not on the held list")
        print("Nothing written: the rulings must cover the held list exactly.")
        return 1

    no_code = sorted(k for k, r in ruled.items() if r["outcome"] == "exclude" and not r.get("criterion"))
    if no_code:
        print("Exclusions without a criterion: " + ", ".join(no_code))
        return 1

    index = by_doi()
    excluded = json.loads((DATA / "excluded.json").read_text())
    already = {(e.get("doi") or "").lower() for e in excluded["papers"]}

    keeps = sorted(k for k, r in ruled.items() if r["outcome"] == "keep")
    drops = sorted(k for k, r in ruled.items() if r["outcome"] == "exclude")
    entries, verdicts, moves, problems = [], [], [], []

    for key in drops:
        r = ruled[key]
        record = DATA / "papers" / f"{key}.json"
        if not record.exists():
            problems.append(f"{key}: no record at {record.relative_to(ROOT)}")
            continue
        doi = json.loads(record.read_text())["doi"]
        meta = index.get(doi.lower())
        if meta is None:
            problems.append(f"{key}: the ingest index does not know {doi}")
            continue
        pdf = LIBRARY / meta["file"]
        if not pdf.exists():
            problems.append(f"{key}: {pdf.relative_to(ROOT)} is missing")
            continue
        text = TEXT / f"{pdf.stem}.md"
        if doi.lower() not in already:
            entries.append(
                {
                    "criterion": r["criterion"],
                    "doi": doi,
                    "files": [pdf.name],
                    "journal": meta.get("journal"),
                    "pdfs_parked_in": "library/_out_of_scope/",
                    "reason": r["reason"],
                    "screened_by": args.screened_by,
                    "title": meta.get("title"),
                    "verdict": "not_relevant",
                    "year": meta.get("year"),
                }
            )
        verdicts.append(
            {
                "doi": doi,
                "verdict": "not_relevant",
                "criterion": r["criterion"],
                "reason": r["reason"],
                "resolved_by": "scope_recheck",
                "record_class": None,
                "under_current_criteria": True,
            }
        )
        moves.append((key, record, pdf, text if text.exists() else None))
        print(f"  exclude {key} ({r['criterion']}): record, "
              f"{'text, ' if text.exists() else 'no text, '}pdf -> _out_of_scope")

    for key in keeps:
        print(f"  keep {key}: off the held list, record untouched")

    if problems:
        print("\n" + "\n".join("  " + p for p in problems))
        print("Nothing written.")
        return 1

    print(f"\n{len(drops)} excluded, {len(keeps)} kept; {len(entries)} new in excluded.json")
    if not args.apply:
        print("Dry run. Pass --apply to write.")
        return 0

    OUT_OF_SCOPE.mkdir(parents=True, exist_ok=True)
    for _key, record, pdf, text in moves:
        record.unlink()
        if text is not None:
            text.unlink()
        shutil.move(str(pdf), str(OUT_OF_SCOPE / pdf.name))

    excluded["papers"].extend(entries)
    excluded["count"] = len(excluded["papers"])
    (DATA / "excluded.json").write_text(json.dumps(excluded, indent=1, sort_keys=True) + "\n")

    added, replaced = common.record_screening(verdicts, args.run)
    print(f"screening.jsonl: {added} added, {replaced} replaced")

    held["papers"] = {}
    (DATA / "scope-recheck.json").write_text(json.dumps(held, indent=1) + "\n")
    print("scope-recheck.json: the held list is now empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
