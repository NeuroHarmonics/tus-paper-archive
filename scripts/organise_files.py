#!/usr/bin/env python3
"""Make the on-disk corpus browsable: name each text file after its PDF, name
out-of-scope PDFs by the library convention, and delete redundant duplicates.

1. Text is named exactly like its PDF, `library/2014_Legon_Transcranial....pdf`
   and `data/text/2014_Legon_Transcranial....md`.

2. Out-of-scope PDFs are renamed to the same convention (`common.paper_stem`).

3. Byte-identical or same-DOI copies of a kept file are deleted unless
   --keep-duplicates; the manifest records that they existed.

  uv run scripts/organise_files.py            # dry run
  uv run scripts/organise_files.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

from common import (
    CANDIDATES, DATA, DOI_RE, LIBRARY, TEXT, TEXT_SUFFIX, text_path, clean_doi,
    paper_stem, read_json, write_json,
)
from common import INGEST

DUPES = LIBRARY / "_duplicates"
OUT_OF_SCOPE = LIBRARY / "_out_of_scope"


def first_family(rec: dict, cache: dict | None = None) -> str | None:
    """The first author's surname, from wherever it can be found.

    The exclusion ledger stores no author list, so fall back to the Crossref
    cache by DOI, or every out-of-scope paper is named "Unknown_".

    Returns None rather than "Unknown" when nothing is found, so the caller can
    tell "no author" apart from an author literally called Unknown, and so
    recover_identity() knows there is something left to look up.
    """
    authors = rec.get("authors") or []
    if not authors and cache and rec.get("doi"):
        msg = cache.get(rec["doi"]) or {}
        authors = [{"family": a.get("family") or a.get("name")}
                   for a in (msg.get("author") or [])
                   if a.get("family") or a.get("name")]
    fam = authors[0].get("family") if authors else None
    if not fam:
        # Last resort: the name the file already carries, in the old "YYYY - Surname - Title.pdf"
        # convention or the current "YYYY_Surname_Title.pdf" one. An arXiv paper has no Crossref
        # record, and without this its correctly named PDF was renamed to "Unknown".
        m = re.match(r"^\d{4}(?: - |_)([A-Za-z][A-Za-z'\-]+)", rec.get("file", "") or "")
        fam = m.group(1) if m and m.group(1) not in ("Unknown", "Anon") else None
    return fam


def _same_paper(old_stem: str, new_stem: str) -> bool:
    """Do two stems name the same paper under different conventions?

    "Bancel_2024_SustainedReduction..._supp" and
    "2024_Bancel_SustainedReduction..._supp" carry the same three fields in a
    different order, so compare them as an unordered set of lowercased fields.
    """
    a = {x.lower() for x in old_stem.split("_") if x}
    b = {x.lower() for x in new_stem.split("_") if x}
    return bool(a) and a == b


def stem_for(rec: dict, cache: dict | None = None) -> str:
    """This file's name under the one shared convention (see common.paper_stem)."""
    return paper_stem(rec.get("year"), first_family(rec, cache), rec.get("title"))


def doi_from_pdf(pdf: Path) -> str | None:
    """First plausible DOI on page 1, for files ingest.json no longer tracks."""
    try:
        txt = subprocess.run(["pdftotext", "-f", "1", "-l", "2", str(pdf), "-"],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return None
    for m in DOI_RE.finditer(txt):
        if (d := clean_doi(m.group(1))):
            return d
    return None


def sha16(p: Path) -> str:
    h = hashlib.sha1()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="override the mass-deletion brake on orphaned text")
    ap.add_argument("--keep-duplicates", action="store_true",
                    help="rename duplicates instead of deleting them")
    args = ap.parse_args()

    man = read_json(DATA / "manifest.json", {}) or {}
    papers = man.get("papers", {})
    ingest = (read_json(INGEST, {}) or {}).get("records", {})
    cache = read_json(DATA / "crossref-cache.json", {}) or {}
    excluded = {p["doi"]: p for p in
                (read_json(DATA / "excluded.json", {}) or {}).get("papers", [])
                if p.get("doi")}
    by_doi_rec = {r["doi"]: r for r in ingest.values() if r.get("doi")}

    # ---- 1. text named after the PDF ----------------------------------------
    entries = dict(papers)

    text_map, missing_text = {}, []
    for ck, p in entries.items():
        rec = by_doi_rec.get(p.get("doi"))
        key = rec.get("text_key") if rec else None
        src = text_path(key) if key else None
        if not (src and src.exists()):
            missing_text.append(ck)
            continue
        # Same stem as the PDF, so data/text/ and library/ line up 1:1.
        pdfname = (p.get("files") or {}).get("pdf")
        if not pdfname:
            # No files block in the manifest entry; locate the PDF by its ingest record.
            pdfname = (rec or {}).get("file") or f"{ck}.pdf"
            if not (LIBRARY / pdfname).exists():
                hit = [f for f in LIBRARY.glob("*.pdf")
                       if doi_from_pdf(f) == p.get("doi")]
                if hit:
                    pdfname = hit[0].name
        text_map[ck] = (src, text_path(pathlib.Path(pdfname).stem))

    # Supplementary files are held and extracted like any other PDF, but they are
    # not manifest records, so nothing above mirrors their text. Mirror them by
    # matching the stem directly: a supplement's text is named after the
    # supplement.
    for supp in LIBRARY.glob("*_supp.pdf"):
        dst = text_path(supp.stem)
        if dst.exists():
            continue
        # Its text is whichever file the PDF used to be called. The ingest record
        # for a supplement carries the original filename.
        for rec in ingest.values():
            if not rec.get("is_supplementary"):
                continue
            cand_src = text_path(rec.get("text_key") or "")
            if cand_src.exists() and _same_paper(cand_src.stem, supp.stem):
                text_map[f"_supp:{supp.stem}"] = (cand_src, dst)
                break


    # ---- 2. out-of-scope naming --------------------------------------------
    oos_renames = []
    for pdf in sorted(OUT_OF_SCOPE.glob("*.pdf")):
        rec = None
        for r in ingest.values():
            if r.get("file") == pdf.name:
                rec = r
                break
        if rec is None:
            # Filed under a renamed stem by an earlier pass; match on the
            # excluded ledger's recorded filenames instead.
            for doi, e in excluded.items():
                if pdf.name in (e.get("files") or []):
                    rec = by_doi_rec.get(doi) or {"doi": doi, **e}
                    break
        if rec is None:
            continue
        # The surname fallback reads the file's current name, not the download
        # name ingest.json recorded: a paper filed correctly by hand must keep it.
        want = f"{stem_for({**rec, 'file': pdf.name}, cache)}.pdf"
        if want != pdf.name and not (OUT_OF_SCOPE / want).exists():
            oos_renames.append((pdf, OUT_OF_SCOPE / want))

    # ---- 3. duplicates ------------------------------------------------------
    # A duplicate is redundant when the paper it copies is already in the
    # library -- byte-identity is too strict, since the same paper downloaded
    # twice (publisher proof vs final, different mirror) differs byte-wise while
    # carrying identical content. The manifest records that the duplicate
    # existed, so nothing is lost.
    kept_dois = {p["doi"] for p in papers.values() if p.get("doi")}
    # A merged preprint's DOI is no longer a manifest key, but its PDF belongs in
    # library/ under the name files.alternates gives it. A copy parked here is
    # redundant only once that file exists; until then it IS that file, and is
    # filed rather than deleted. Deleting it on the DOI alone would lose the
    # preprint.
    alternate_of = {p["preprint"]["doi"]: p["preprint"].get("pdf") for p in papers.values()
                    if (p.get("preprint") or {}).get("doi")}
    alternate_of |= {o["doi"]: o.get("pdf") for p in papers.values()
                     for o in p.get("other_preprints") or [] if o.get("doi")}
    kept_hashes = {sha16(p) for p in LIBRARY.glob("*.pdf")}
    dup_delete, dup_keep, dup_file = [], [], []
    for pdf in sorted(DUPES.glob("*.pdf")):
        rec = next((r for r in ingest.values() if r.get("file") == pdf.name), None)
        doi = rec.get("doi") if rec else None
        if doi is None:
            # Moved here by an earlier run, so ingest.json no longer keys it by
            # this filename. Read the DOI off the PDF itself.
            doi = doi_from_pdf(pdf)
        alt = alternate_of.get(doi)
        if alt and not (LIBRARY / alt).exists():
            dup_file.append((pdf, LIBRARY / alt))
            continue
        redundant = (doi in kept_dois or doi in alternate_of) if doi else (sha16(pdf) in kept_hashes)
        (dup_delete if redundant else dup_keep).append(pdf)

    # ---- report -------------------------------------------------------------
    print(f"text -> citekey       {len(text_map)} to mirror"
          f"{f', {len(missing_text)} with no cached text' if missing_text else ''}")
    print(f"out-of-scope renames  {len(oos_renames)} of "
          f"{len(list(OUT_OF_SCOPE.glob('*.pdf')))}")
    print(f"duplicates            {len(dup_delete)} redundant (the paper is in the "
          f"library), {len(dup_file)} preprints to file as alternates, "
          f"{len(dup_keep)} unresolved")
    if dup_keep:
        print("  unresolved -- no matching DOI in the library. Check before deleting:")
        for p in dup_keep[:10]:
            print(f"    {p.name[:74]}")
    for src, dst in oos_renames[:5]:
        print(f"  rename: {src.name[:44]}\n       -> {dst.name[:44]}")

    if not args.apply:
        print("\nDRY RUN. Re-run with --apply.")
        return 0

    # ---- execute ------------------------------------------------------------
    # Move, not copy, so each paper has one text file.
    n_text = 0
    for ck, (src, dst) in text_map.items():
        # A paper's existing text is never replaced: the source is an ingest record picked by DOI,
        # which can be a preprint's or a parked duplicate's (2026huangb, 2025schachtner). A source
        # left behind goes in the orphan sweep below.
        if src == dst or dst.exists():
            continue
        shutil.move(str(src), str(dst))
        n_text += 1

    # One text file per held PDF, same stem. The keep-list comes from the PDFs in
    # library/, so a PDF without a manifest entry keeps its text.
    live = {dst.name for _, dst in text_map.values()}
    live |= {f"{f.stem}{TEXT_SUFFIX}" for f in LIBRARY.glob("*.pdf")}
    # A pending candidate's extraction is not an orphan. Without this, --apply
    # deletes the text of every candidate not yet filed. The keep-list has to
    # describe every held PDF, not only the filed ones.
    live |= {f"{f.stem}{TEXT_SUFFIX}" for f in CANDIDATES.glob("*.pdf")}
    # Any extension: this also sweeps up .txt left by the pdftotext era.
    orphans = [f for f in TEXT.glob("*.*")
                if f.name not in live and f.is_file()
                and not f.name.startswith(".")]
    # Orphans (text whose PDF is no longer held) are deleted and each is named.
    # The keep-list above is the safeguard, not a quarantine folder.
    if orphans and len(orphans) > max(20, len(live) // 5) and not args.force:
        print(f"REFUSING to delete {len(orphans)} text files -- that is more than "
              f"a fifth of the corpus and is what a keep-list bug looks like, not "
              f"a tidy-up.", file=sys.stderr)
        print("  Check the keep-list, or pass --force if this is really intended.",
              file=sys.stderr)
        return 1
    for f in orphans:
        print(f"  deleting orphaned text (no PDF held): {f.name[:66]}")
        f.unlink()

    for src, dst in oos_renames:
        shutil.move(str(src), str(dst))
    for src, dst in dup_file:
        shutil.move(str(src), str(dst))
    n_del = 0
    if not args.keep_duplicates:
        for p in dup_delete:
            p.unlink()
            n_del += 1

    print(f"\nrenamed {n_text} text files to <citekey>{TEXT_SUFFIX}; removed {len(orphans)} orphaned files")
    print(f"renamed {len(oos_renames)} out-of-scope PDFs to the library convention")
    print(f"filed {len(dup_file)} parked preprints as alternates; "
          f"deleted {n_del} duplicates of papers held"
          f"{f'; {len(dup_keep)} variants kept for review' if dup_keep else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
