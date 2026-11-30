#!/usr/bin/env python3
"""Find TUS papers the archive does not yet hold.

Two strategies, because neither alone has adequate recall:
  1. Query harvest across Europe PMC and PubMed, and OpenAlex with
     --use-openalex. The field's terminology is fragmented
     (TUS/tFUS/LIFU/LIFUP/ultrasonic neuromodulation), so a single phrase
     misses badly.
  2. Citation chaining from every included paper: its references and the works
     that cite it. This finds papers whose titles contain none of those phrases,
     which query harvesting cannot do.

Output is a candidate list for screening. This script never fetches a PDF and
never attempts to bypass a paywall.

Finished work is saved as it completes (--state, by default under ~/.cache), so a
stopped run, or one with failed requests, resumes where it stopped when the same
command is run again. Progress is printed every 20 seconds during chaining.

  uv run scripts/sweep.py [--no-chain] [--use-openalex] [--since YYYY-MM-DD] [--max-per-query N]
                          [--workers 8] [--fresh]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

from common import DATA, MAILTO, read_json, write_json
from common import INGEST

OPENALEX = "https://api.openalex.org/works"
EPMC_BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
EPMC = f"{EPMC_BASE}/search"
PUBMED = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_SUM = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

# Neuromodulation phrases only. Deliberately no skull-acoustics, cavitation or
# transducer-design terms: INCLUSION.md puts that enabling physics out of
# scope (E2), and it is shared infrastructure across ablation, BBB opening,
# imaging and sonothrombolysis -- searching it pulls in all of those fields.
# Sonogenetics is likewise omitted (E6).
QUERIES = [
    "transcranial ultrasound stimulation",
    "transcranial focused ultrasound",
    "low-intensity focused ultrasound",
    "low intensity transcranial ultrasound",
    "ultrasound neuromodulation",
    "ultrasonic neuromodulation",
    "ultrasonic neurostimulation",
    "transcranial pulsed ultrasound",
    "focused ultrasound neuromodulation",
    "ultrasound brain stimulation",
    "acoustic neuromodulation",
    "transcranial ultrasonic stimulation",
    "low intensity focused ultrasound pulsation",
    "ultrasound neural stimulation",
    "focused ultrasound brain modulation",
    # Bare, so it also catches "Transcranial ultrasound (TUS) effects on ...",
    # which the longer exact phrases cannot match.
    "transcranial ultrasound",
]

# Europe PMC only: boolean title queries, which the other two sources do not
# take in this syntax. Exact phrases require the words adjacent and in order, so
# no phrase can reach "Focused ultrasound effects on nerve action potential" or
# "Ultrasound can modulate neuronal development". Each of these was measured
# against the papers the phrase-only sweep failed to re-find, and kept only if it
# actually recovered one; a dozen plausible-sounding phrases recovered nothing
# and were dropped rather than added on intuition.
EPMC_BOOLEAN = [
    '(TITLE:"ultrasound" AND TITLE:"stimulation")',
    '(TITLE:"ultrasound" AND TITLE:"nerve")',
    '(TITLE:"ultrasound" AND TITLE:"neural")',
    '(TITLE:"ultrasound" AND TITLE:"neuronal")',
    '(TITLE:"ultrasound" AND TITLE:"retinal")',
    '(TITLE:"ultrasound" AND TITLE:"cortex")',
]


def norm_doi(d: str | None) -> str | None:
    if not d:
        return None
    d = d.strip().lower()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/)", "", d)
    return d if d.startswith("10.") else None


def strip_tags(s: str | None) -> str | None:
    if not s:
        return None
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())[:1400]


def inverted_to_text(inv: dict | None) -> str | None:
    """OpenAlex serves abstracts as an inverted index; rebuild the prose."""
    if not inv:
        return None
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))[:1400] or None


class Harvester:
    def __init__(self, max_per_query: int) -> None:
        self.client = httpx.Client(
            timeout=40.0, follow_redirects=True,
            headers={"User-Agent": f"tus-paper-archive/0.1 (mailto:{MAILTO})"},
        )
        self.max = max_per_query
        self.hits: dict[str, dict] = {}
        self.no_doi: list[dict] = []
        self.openalex_exhausted = False
        self.incomplete: list[str] = []
        self.coverage: list[dict] = []
        # Per query, what each source says it HAS -- so a harvest can be
        # compared against the truth instead of against our own limit.
        self.available: dict[str, dict] = {}
        # When a list, every record added is copied into it, so a finished query
        # can be saved to the run's state and replayed on restart.
        self.journal: list | None = None

    def add(self, rec: dict, found_by: str) -> None:
        if self.journal is not None:
            self.journal.append([dict(rec), found_by])
        doi = norm_doi(rec.get("doi"))
        if not doi:
            rec["found_by"] = [found_by]
            self.no_doi.append(rec)
            return
        if doi in self.hits:
            fb = self.hits[doi]["found_by"]
            if found_by not in fb:
                fb.append(found_by)
            # Keep whichever copy has an abstract; screening needs one.
            if not self.hits[doi].get("abstract") and rec.get("abstract"):
                self.hits[doi]["abstract"] = rec["abstract"]
            return
        rec["doi"] = doi
        rec["found_by"] = [found_by]
        self.hits[doi] = rec

    # -- sources ------------------------------------------------------------
    def openalex(self, query: str, since: str | None) -> int:
        if self.openalex_exhausted:
            return 0
        n, cursor = 0, "*"
        flt = f"title_and_abstract.search:{query}"
        if since:
            flt += f",from_publication_date:{since}"
        while cursor and n < self.max:
            j = None
            for attempt in range(4):
                try:
                    r = self.client.get(OPENALEX, params={
                        "filter": flt, "per-page": 200, "cursor": cursor,
                        "mailto": MAILTO,
                    })
                    if r.status_code == 429:
                        # OpenAlex is metered (daily budget, resets midnight UTC).
                        # A quota failure must not look like "no more results".
                        if "budget" in r.text.lower():
                            self.openalex_exhausted = True
                            print("    *** OpenAlex DAILY BUDGET EXHAUSTED -- "
                                  "results incomplete. Resets midnight UTC. ***",
                                  file=sys.stderr)
                            return n
                        time.sleep(3.0 * (attempt + 1))
                        continue
                    r.raise_for_status()
                    j = r.json()
                    break
                except httpx.HTTPStatusError as e:
                    if e.response.status_code >= 500:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    print(f"    openalex HTTP {e.response.status_code}", file=sys.stderr)
                    return n
                except Exception as e:
                    print(f"    openalex {type(e).__name__}, retrying", file=sys.stderr)
                    time.sleep(2.0 * (attempt + 1))
            if j is None:
                print(f"    openalex gave up on {query!r} after retries", file=sys.stderr)
                self.incomplete.append(f"openalex:{query}")
                break
            for w in j.get("results", []):
                loc = w.get("best_oa_location") or w.get("primary_location") or {}
                self.add({
                    "doi": w.get("doi"),
                    "title": w.get("display_name"),
                    "year": w.get("publication_year"),
                    "journal": ((w.get("primary_location") or {}).get("source") or {}
                                ).get("display_name"),
                    "type": w.get("type"),
                    "abstract": inverted_to_text(w.get("abstract_inverted_index")),
                    "oa_pdf_url": (w.get("best_oa_location") or {}).get("pdf_url"),
                    "is_oa": bool(w.get("open_access", {}).get("is_oa")),
                    "publisher_url": loc.get("landing_page_url"),
                    "cited_by": w.get("cited_by_count"),
                }, f"openalex:{query}")
                n += 1
            cursor = (j.get("meta") or {}).get("next_cursor")
            time.sleep(0.15)
        return n

    def europepmc(self, query: str) -> int:
        """Page with cursorMark. `page` is silently ignored by this API: every
        page returns the same first 100 records.

        cursorMark is the documented deep-paging mechanism and ends exactly on
        hitCount. Only records new to this run are counted, so the cap flag
        means a real cap.
        """
        n, cursor, seen_pages = 0, "*", 0
        self.available[query] = self.available.get(query, {})
        while n < self.max:
            try:
                j = self._get_json(EPMC, {
                    # A boolean query is passed through as written; a plain
                    # phrase is quoted so it stays an exact-phrase search.
                    "query": query if query.startswith("(") else f'"{query}"',
                    "format": "json",
                    "pageSize": 1000, "cursorMark": cursor, "resultType": "core",
                })
                res = j.get("resultList", {}).get("result", [])
            except Exception as e:
                print(f"    epmc error {type(e).__name__} on {query!r}", file=sys.stderr)
                self.incomplete.append(f"epmc:{query}")
                break
            self.available[query]["epmc"] = j.get("hitCount")
            if not res:
                break
            for w in res:
                self.add({
                    "doi": w.get("doi"),
                    "title": w.get("title"),
                    "year": int(w["pubYear"]) if str(w.get("pubYear", "")).isdigit() else None,
                    "journal": (w.get("journalInfo") or {}).get("journal", {}).get("title"),
                    "type": w.get("pubType"),
                    "abstract": strip_tags(w.get("abstractText")),
                    "pmid": w.get("pmid"),
                    "is_oa": w.get("isOpenAccess") == "Y",
                }, f"epmc:{query}")
                n += 1
            nxt = j.get("nextCursorMark")
            seen_pages += 1
            # No cursor, or a cursor that does not move, means the end.
            if not nxt or nxt == cursor:
                break
            cursor = nxt
        return n

    def pubmed(self, query: str) -> int:
        # esearch reports the true count, so page with retstart until all of it
        # is fetched rather than stopping at one retmax.
        ids: list[str] = []
        try:
            while len(ids) < self.max:
                r = self.client.get(PUBMED, params={
                    "db": "pubmed", "term": f'"{query}"', "retmode": "json",
                    "retmax": 500, "retstart": len(ids),
                })
                r.raise_for_status()
                esr = r.json()["esearchresult"]
                self.available.setdefault(query, {})["pubmed"] = int(esr.get("count", 0))
                batch = esr.get("idlist", [])
                if not batch:
                    break
                ids.extend(batch)
                if len(ids) >= int(esr.get("count", 0)):
                    break
                time.sleep(0.2)
        except Exception as e:
            print(f"    pubmed error {type(e).__name__} on {query!r}", file=sys.stderr)
            self.incomplete.append(f"pubmed:{query}")
            if not ids:
                return 0
        n = 0
        for i in range(0, len(ids), 200):
            chunk = ids[i:i + 200]
            try:
                r = self.client.get(PUBMED_SUM, params={
                    "db": "pubmed", "id": ",".join(chunk), "retmode": "json",
                })
                r.raise_for_status()
                res = r.json().get("result", {})
            except Exception:
                self.incomplete.append(f"pubmed:{query}")
                continue
            for pmid in chunk:
                w = res.get(pmid)
                if not isinstance(w, dict):
                    continue
                doi = next((a["value"] for a in w.get("articleids", [])
                            if a.get("idtype") == "doi"), None)
                yr = re.match(r"(\d{4})", w.get("pubdate", "") or "")
                self.add({
                    "doi": doi, "title": w.get("title"), "pmid": pmid,
                    "year": int(yr.group(1)) if yr else None,
                    "journal": w.get("fulljournalname"),
                    "type": ", ".join(w.get("pubtype", []) or []),
                    "abstract": None,
                }, f"pubmed:{query}")
                n += 1
            time.sleep(0.2)
        return n

    # -- citation chaining, via Europe PMC ----------------------------------

    def _get_json(self, url: str, params: dict, tries: int = 4) -> dict:
        """GET with retries on network errors, 429 and 5xx. Raises after the last try,
        so a failure is never mistaken for an empty answer."""
        for attempt in range(tries):
            try:
                r = self.client.get(url, params=params)
                if r.status_code == 429 or r.status_code >= 500:
                    raise httpx.HTTPStatusError(f"HTTP {r.status_code}", request=r.request, response=r)
                r.raise_for_status()
                return r.json()
            except Exception:
                if attempt == tries - 1:
                    raise
                time.sleep(2.0 * (attempt + 1))
        raise RuntimeError("unreachable")

    def _epmc_ids(self, dois: list[str]) -> dict[str, tuple[str, str]]:
        """The Europe PMC (source, id) pair for each DOI it holds, 25 DOIs per request.
        A DOI with no row is not in Europe PMC."""
        q = " OR ".join(f'DOI:"{d}"' for d in dois)
        j = self._get_json(EPMC, {"query": f"({q})", "format": "json", "pageSize": 100})
        out: dict[str, tuple[str, str]] = {}
        for r in (j.get("resultList") or {}).get("result") or []:
            d, src, rid = (r.get("doi") or "").lower(), r.get("source"), r.get("id")
            # A DOI can have a MEDLINE row and a preprint row; MEDLINE carries the links.
            if d in dois and src and rid and (d not in out or src == "MED"):
                out[d] = (src, rid)
        return out

    def _linked_ids(self, src: str, rid: str, endpoint: str) -> list[str]:
        """PMIDs of a paper's references, or of the papers citing it.

        Unlike /search, these endpoints honour `page`. Entries with no id are
        references Europe PMC does not index (books, theses) and are skipped.
        """
        out: set[str] = set()
        key = "referenceList" if endpoint == "references" else "citationList"
        item = "reference" if endpoint == "references" else "citation"
        for page in range(1, 11):                     # 1,000 links per direction
            j = self._get_json(f"{EPMC_BASE}/{src}/{rid}/{endpoint}",
                               {"format": "json", "pageSize": 100, "page": page})
            rows = (j.get(key) or {}).get(item) or []
            out |= {str(x.get("id")) for x in rows if str(x.get("id") or "").isdigit()}
            if len(rows) < 100:
                break
        return sorted(out)

    def _links(self, doi: str, src: str, rid: str) -> dict:
        return {"doi": doi, "pmids": sorted(set(self._linked_ids(src, rid, "references"))
                                            | set(self._linked_ids(src, rid, "citations")))}

    def _resolve(self, ids: list[str]) -> dict:
        q = " OR ".join(f"EXT_ID:{x}" for x in ids)
        j = self._get_json(EPMC, {"query": f"({q})", "format": "json",
                                  "pageSize": 1000, "resultType": "core"})
        return {"ids": ids, "rows": [{
            "doi": w.get("doi"),
            "title": w.get("title"),
            "year": int(w["pubYear"]) if str(w.get("pubYear", "")).isdigit() else None,
            "journal": (w.get("journalInfo") or {}).get("journal", {}).get("title"),
            "type": w.get("pubType"),
            "abstract": strip_tags(w.get("abstractText")),
            "pmid": w.get("pmid"),
            "is_oa": w.get("isOpenAccess") == "Y",
        } for w in (j.get("resultList") or {}).get("result") or []]}

    def _pool(self, label: str, jobs: list, fn, state: "SweepState | None", name: str,
              workers: int) -> list[dict]:
        """Run fn over jobs in parallel. Each finished result is written to the state
        file as it arrives, so a stopped run loses only the requests in flight. A job
        that fails after its retries is not recorded, and is tried again on restart."""
        done: list[dict] = []
        t0, last = time.time(), 0.0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(fn, *job): job for job in jobs}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    res = f.result()
                except Exception as e:
                    k = f"{name}_error_{type(e).__name__}"
                    self.chain_failures[k] = self.chain_failures.get(k, 0) + 1
                    continue
                done.append(res)
                if state:
                    state.append(name, res)
                now = time.time()
                if now - last > 20 or i == len(jobs):
                    last = now
                    rate = i / max(now - t0, 1e-6)
                    eta = (len(jobs) - i) / rate / 60 if rate else 0
                    print(f"    {label}: {i}/{len(jobs)}  {(now - t0) / 60:.1f} min, "
                          f"about {eta:.0f} min left", flush=True)
        return done

    def chain(self, seed_dois: list[str], state: "SweepState | None" = None,
              workers: int = 8) -> int:
        """References and citing works of the seeds, via Europe PMC.

        The higher-recall half of the sweep: it reaches papers that use none of
        the query phrases (Fry 1958, "Production of Reversible Changes in the
        Central Nervous System"). Europe PMC's endpoints are key-free and
        unmetered, so chaining runs on every seed every time.

        Three stages, each resumable from `state`: find each seed's Europe PMC id
        (25 DOIs per request), fetch its reference and citation lists, and resolve
        the linked PMIDs to records (100 per request).
        """
        self.chain_failures: dict[str, int] = {}
        seeds = sorted({d.lower() for d in seed_dois})

        # 1. Europe PMC ids.
        ids = {r["doi"]: r for r in (state.load("seed_ids") if state else [])}
        todo = [d for d in seeds if d not in ids]
        batches = [(todo[i:i + 25],) for i in range(0, len(todo), 25)]
        print(f"  seed ids: {len(seeds) - len(todo)} from the saved state, {len(todo)} to look up", flush=True)
        def lookup(dois):
            got = self._epmc_ids(dois)
            return {"rows": [{"doi": d, "src": got[d][0], "rid": got[d][1]} if d in got
                             else {"doi": d, "missing": True} for d in dois]}
        for res in self._pool("seed ids", batches, lookup, None, "seed_ids", workers):
            for r in res["rows"]:
                ids[r["doi"]] = r
                if state:
                    state.append("seed_ids", r)
        missing = [d for d in seeds if ids.get(d, {}).get("missing")]
        if missing:
            self.chain_failures["seed_not_in_epmc"] = len(missing)

        # 2. Reference and citation lists.
        links = {r["doi"]: r["pmids"] for r in (state.load("links") if state else [])}
        todo = [(d, ids[d]["src"], ids[d]["rid"]) for d in seeds
                if d in ids and not ids[d].get("missing") and d not in links]
        print(f"  links: {len(links)} seeds from the saved state, {len(todo)} to fetch", flush=True)
        for r in self._pool("links", todo, self._links, state, "links", workers):
            links[r["doi"]] = r["pmids"]
        pmids = sorted({x for v in links.values() for x in v})

        # 3. Records for the linked PMIDs.
        n = 0
        resolved: set[str] = set()
        for r in (state.load("resolved") if state else []):
            resolved |= set(r["ids"])
            for w in r["rows"]:
                self.add(w, "epmc-chain"); n += 1
        todo_ids = [x for x in pmids if x not in resolved]
        batches = [(todo_ids[i:i + 100],) for i in range(0, len(todo_ids), 100)]
        print(f"  records: {len(pmids)} linked PMIDs, {len(resolved)} from the saved state, "
              f"{len(todo_ids)} to resolve", flush=True)
        for r in self._pool("records", batches, self._resolve, state, "resolved", workers):
            for w in r["rows"]:
                self.add(w, "epmc-chain"); n += 1
        return n


class SweepState:
    """Append-only record of a sweep's finished work, so a stopped run resumes where
    it stopped. One JSON line per finished unit (a query, a seed's links, a batch of
    records). Deleted when the sweep writes its output."""

    def __init__(self, path: Path, fresh: bool, max_age_days: float) -> None:
        stamp = path / "started"
        if path.exists() and (fresh or not stamp.exists()
                              or time.time() - stamp.stat().st_mtime > max_age_days * 86400):
            print(f"discarding the saved state in {path}"
                  + ("" if fresh else f" (older than {max_age_days:g} days)"))
            shutil.rmtree(path)
        resumed = stamp.exists()
        path.mkdir(parents=True, exist_ok=True)
        if not resumed:
            stamp.touch()
        self.path = path
        if resumed:
            print(f"resuming from the saved state in {path}")

    def load(self, name: str) -> list[dict]:
        f = self.path / f"{name}.jsonl"
        out = []
        if f.exists():
            for line in f.read_text().splitlines():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass                              # a line cut short by a kill
        return out

    def append(self, name: str, obj: dict) -> None:
        with open(self.path / f"{name}.jsonl", "a") as fh:
            fh.write(json.dumps(obj, ensure_ascii=False) + "\n")

    def clear(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="ISO date; incremental sweep for the monthly run")
    ap.add_argument("--no-chain", action="store_true")
    ap.add_argument("--replace", action="store_true",
                    help="discard the previous harvest instead of merging into it")
    ap.add_argument("--use-openalex", action="store_true",
                    help="opt in to OpenAlex. Off by default: the free tier is "
                         "metered, runs out part-way through one sweep and then "
                         "returns 429 for the rest of the day, so it made "
                         "coverage depend on the time of day. Europe PMC and "
                         "PubMed carry the harvest; Europe PMC carries chaining.")
    ap.add_argument("--skip-openalex", action="store_true",
                    help="Europe PMC + PubMed only. Use when the OpenAlex "
                         "daily budget is spent.")
    ap.add_argument("--max-per-query", type=int, default=5000,
                    help="per-query result cap. The default is deliberately high: "
                         "a low cap silently biases coverage toward older, "
                         "more-cited work.")
    ap.add_argument("--workers", type=int, default=8,
                    help="parallel Europe PMC requests during chaining")
    ap.add_argument("--state", type=Path,
                    default=Path.home() / ".cache" / "tus-paper-archive" / "sweep-state",
                    help="where finished work is saved, so a stopped run resumes")
    ap.add_argument("--fresh", action="store_true",
                    help="discard any saved state and start over")
    ap.add_argument("--max-age-days", type=float, default=7,
                    help="saved state older than this is discarded")
    args = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    state = SweepState(args.state, args.fresh, args.max_age_days)
    t_start = time.time()

    ingest = read_json(INGEST, {}) or {}
    manifest = read_json(DATA / "manifest.json", {}) or {}
    excluded = read_json(DATA / "excluded.json", {}) or {}

    held = {r["doi"] for r in ingest.get("records", {}).values() if r.get("doi")}
    held |= {p["doi"] for p in manifest.get("papers", {}).values() if p.get("doi")}
    decided = {p["doi"] for p in excluded.get("papers", [])}
    print(f"already held: {len(held)}   previously excluded: {len(decided)}")

    h = Harvester(args.max_per_query)

    # Queries finished in an earlier, stopped run are replayed from the state.
    saved = {r["query"]: r for r in state.load("queries")}
    for r in saved.values():
        for rec, fb in r["hits"]:
            h.add(rec, fb)
        h.available[r["query"]] = r["coverage"].get("available", {})

    def run_query(q: str, fn) -> dict | None:
        """Run one query, or replay it. Saved only when every source finished."""
        if q in saved:
            return saved[q]["coverage"]
        h.journal, before = [], len(h.incomplete)
        cov = fn()
        hits, h.journal = h.journal, None
        if len(h.incomplete) == before:
            state.append("queries", {"query": q, "coverage": cov, "hits": hits})
        return cov

    print(f"\n--- query harvest ({len(saved)} queries from the saved state) ---")
    capped = []
    for q in QUERIES:
        def one(q=q):
            a = h.openalex(q, args.since) if args.use_openalex else 0
            b = h.europepmc(q)
            c = h.pubmed(q)
            return {"query": q, "openalex": a, "epmc": b, "pubmed": c,
                    "available": h.available.get(q, {})}
        cov = run_query(q, one)
        a, b, c = cov["openalex"], cov["epmc"], cov["pubmed"]
        avail = cov["available"]
        # A cap is real only when a source says it holds more than was fetched,
        # not when the count reaches max_per_query.
        short = {src: avail[src] for src, got in (("epmc", b), ("pubmed", c))
                 if avail.get(src) and got < avail[src]}
        hit_cap = bool(short) or a >= args.max_per_query
        h.coverage.append({"query": q, "openalex": a, "epmc": b, "pubmed": c,
                           "available": avail, "hit_cap": hit_cap,
                           "short_of": short})
        if hit_cap:
            capped.append(q)
        flag = ("  << SHORT: " + ", ".join(f"{k} {short[k]} available" for k in short)
                if short else ("  << OPENALEX CAP" if hit_cap else ""))
        print(f"  {q:44s} oa={a:4d} epmc={b:4d} pm={c:4d}  "
              f"unique={len(h.hits)}{flag}")

    print("\n--- europe pmc boolean title queries ---")
    for q in EPMC_BOOLEAN:
        cov = run_query(q, lambda q=q: {"query": q, "openalex": 0, "epmc": h.europepmc(q),
                                        "pubmed": 0, "available": h.available.get(q, {})})
        h.coverage.append({**cov, "hit_cap": False, "epmc_only": True})
        print(f"  {q:52s} epmc={cov['epmc']:5d}  unique={len(h.hits)}")

    # A silent cap reads as complete coverage. It is not: OpenAlex returns
    # results in its own order, which is not year-neutral, so truncating drops
    # papers non-randomly -- and in practice it drops the least-cited, which
    # means the most recent.
    if capped:
        print(f"\n  *** {len(capped)} of {len(QUERIES)} queries HIT THE CAP of "
              f"{args.max_per_query}. Coverage is incomplete and biased. ***")
        print("  Re-run with a much higher --max-per-query (or no cap) before")
        print("  treating this harvest as representative.")

    if not args.no_chain:
        # Snowballing from every included paper: its references and the works that cite it.
        seeds = sorted({p_["doi"] for p_ in manifest.get("papers", {}).values() if p_.get("doi")})
        print(f"\n--- citation chaining from {len(seeds)} seed papers ---")
        n = h.chain(seeds, state, args.workers)
        print(f"  visited {n} related works; total unique now {len(h.hits)}")
        if h.chain_failures:
            print(f"  failures: {h.chain_failures}")

    # A run with failed requests is kept resumable: the next run retries only
    # what failed, and the output is not written until nothing is missing.
    failed = {k: v for k, v in getattr(h, "chain_failures", {}).items()
              if k != "seed_not_in_epmc"}
    if h.incomplete or failed:
        print(f"\nINCOMPLETE after {(time.time() - t_start) / 60:.0f} min: "
              f"{sorted(set(h.incomplete))} {failed}")
        print(f"Finished work is saved in {args.state}. Run the same command again to "
              "retry only what failed; data/sweep-candidates.json is unchanged.")
        return 1

    new = {d: r for d, r in h.hits.items() if d not in held and d not in decided}
    print(f"\nunique DOIs seen   {len(h.hits)}")
    print(f"already held/decided {len(h.hits) - len(new)}")
    print(f"NEW to screen      {len(new)}")
    print(f"hits with no DOI   {len(h.no_doi)} (not carried forward)")

    # Recall check. Measured against INCLUDED papers only: papers we screened out
    # (skull acoustics, cavitation, sonogenetics) are ones the query set is
    # *supposed* to miss, so counting them would manufacture a permanent warning.
    included = {p["doi"] for p in manifest.get("papers", {}).values() if p.get("doi")}
    target = included or held
    label = "included" if included else "held (manifest not built yet)"
    # Measured against this run's hits, deliberately. The accumulated candidate
    # file is the to-screen queue and EXCLUDES everything already held, so
    # scoring recall against it returns 0/350 and means nothing. A run where one
    # source is out of budget will score low, and should: that is the fact the
    # check exists to surface.
    seen_dois = set(h.hits)
    refound = len(target & seen_dois)
    missed = sorted(target - seen_dois)

    if target:
        pct = 100 * refound / len(target)
        print(f"\nRECALL CHECK: re-found {refound}/{len(target)} {label} papers ({pct:.0f}%)")
        if pct < 95:
            print("  WARNING: below the 95% target -- the query set is too narrow.")
        # Naming the misses is what makes this actionable; a bare percentage is not.
        if missed:
            print(f"  {len(missed)} not re-found:")
            byname = {p["doi"]: p for p in manifest.get("papers", {}).values()}
            for d in missed[:20]:
                t = (byname.get(d, {}).get("title") or "")[:62]
                print(f"    {d}  {t}")

    # ACCUMULATE, never replace. Sources are complementary, not redundant:
    # Europe PMC's exact-phrase search finds papers OpenAlex misses and vice
    # versa. A partial run -- OpenAlex out of budget, a source timing out --
    # must not destroy prior harvest. Pass --replace only to deliberately start
    # over.
    if not args.replace:
        prior = (read_json(DATA / "sweep-candidates.json", {}) or {}).get("candidates", {})
        merged = 0
        for d, rec in prior.items():
            if d in new:
                continue
            if d not in held and d not in decided:
                new[d] = rec
                merged += 1
        if merged:
            print(f"merged {merged} candidates from the previous harvest "
                  f"(total now {len(new)})")

    write_json(DATA / "sweep-candidates.json", {
        "note": "Raw sweep output awaiting screening, ACCUMULATED across runs. "
                "Not a want-list yet.",
        "coverage": h.coverage,
        "recall_check": {
            "measured_against": label, "target": len(target),
            "refound": refound, "missed": missed,
        },
        "count": len(new),
        "candidates": dict(sorted(new.items())),
    })
    state.clear()
    print(f"\nwrote data/sweep-candidates.json ({len(new)} to screen) "
          f"in {(time.time() - t_start) / 60:.0f} min")
    print("Next: screen with paper-hunter/paper-screener, then write data/wanted.csv.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
