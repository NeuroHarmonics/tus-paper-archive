#!/usr/bin/env python3
"""Fill in abstracts for sweep candidates that have none.

A paper is not screened on its title alone, so a candidate without an abstract
waits. Most such candidates come from PubMed, because the harvester reads PubMed
through esummary, which carries no abstract. Europe PMC has them, keyed by the
PMID already held, and its EXT_ID query takes 40 ids at a time.

  uv run scripts/enrich_abstracts.py            # dry run
  uv run scripts/enrich_abstracts.py --apply
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from common import DATA, MAILTO, read_json, write_json

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
BATCH = 40


def strip_tags(s: str | None) -> str | None:
    if not s:
        return None
    import html
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())[:1400] or None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, help="stop after this many batches")
    ap.add_argument("--workers", type=int, default=8, help="parallel Europe PMC requests")
    args = ap.parse_args()

    blob = read_json(DATA / "sweep-candidates.json", {}) or {}
    cands = blob.get("candidates", {})

    todo = [(d, str(v["pmid"])) for d, v in cands.items()
            if not v.get("abstract") and str(v.get("pmid") or "").isdigit()]
    no_pmid = sum(1 for v in cands.values()
                  if not v.get("abstract") and not str(v.get("pmid") or "").isdigit())

    print(f"candidates            {len(cands)}")
    print(f"missing an abstract   {sum(1 for v in cands.values() if not v.get('abstract'))}")
    print(f"  of which have a PMID we can look up  {len(todo)}")
    print(f"  of which have no PMID (cannot fix)   {no_pmid}")

    if not args.apply:
        print(f"\nDRY RUN. {(len(todo) + BATCH - 1) // BATCH} requests. Re-run with --apply.")
        return 0

    client = httpx.Client(timeout=60.0, follow_redirects=True,
                          headers={"User-Agent": f"tus-paper-archive/0.1 (mailto:{MAILTO})"})
    by_pmid = {p: d for d, p in todo}
    filled = failed = 0
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    if args.limit:
        batches = batches[: args.limit]

    def lookup(batch: list[tuple[str, str]]) -> tuple[list | None, list[str]]:
        """One Europe PMC request: its rows, or None when it failed twice, and what went wrong."""
        q = " OR ".join(f"EXT_ID:{p}" for _, p in batch)
        # A Europe PMC reply without hitCount is a failed request, not an empty result (seen
        # intermittently on batched queries). Never let the two look the same: retry once, then
        # count the batch as failed.
        notes = []
        for attempt in range(2):
            try:
                r = client.get(EPMC, params={
                    "query": f"({q})", "format": "json",
                    "pageSize": 100, "resultType": "core",
                })
                j = r.json() if r.status_code == 200 else {}
                if "hitCount" in j:
                    return (j.get("resultList") or {}).get("result") or [], notes
                notes.append(f"HTTP {r.status_code}, no hitCount")
            except Exception as e:
                notes.append(type(e).__name__)
            time.sleep(1.5)
        return None, notes

    # Requests run in parallel; the candidates are only written to from this thread.
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for n, (batch, (rows, notes)) in enumerate(zip(batches, pool.map(lookup, batches)), 1):
            for note in notes:
                print(f"  batch {n}: {note}{'; gave up' if rows is None else '; retried'}", file=sys.stderr)
            if rows is None:
                failed += len(batch)
                continue
            for w in rows:
                doi = by_pmid.get(str(w.get("pmid") or ""))
                if not doi or doi not in cands:
                    continue
                rec = cands[doi]
                if (abst := strip_tags(w.get("abstractText"))):
                    rec["abstract"] = abst
                    filled += 1
                # Fill the other gaps too; esummary is thin.
                rec.setdefault("journal", (w.get("journalInfo") or {}).get("journal", {}).get("title"))
                if w.get("isOpenAccess") == "Y":
                    rec["is_oa"] = True
            if n % 20 == 0:
                print(f"  {n}/{len(batches)} batches, {filled} abstracts filled", flush=True)

    blob["candidates"] = cands
    write_json(DATA / "sweep-candidates.json", blob)
    still = sum(1 for v in cands.values() if not v.get("abstract"))
    print(f"\nfilled {filled} abstracts ({failed} lookups failed); "
          f"{still} candidates still have none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
