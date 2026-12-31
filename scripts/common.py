"""Shared helpers. Paths, JSON I/O, citekeys, text normalisation."""

from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from pathlib import Path
from string import ascii_lowercase

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "candidates"
LIBRARY = ROOT / "library"
DATA = ROOT / "data"
TEXT = DATA / "text"
# The extraction ledger (which PDF became which text, with hashes) lives beside the text in the
# private corpus repo, reached through the data/text symlink. Falls back to data/ when the corpus
# is not linked in; that copy is ignored by git.
TEXT_INDEX = (TEXT.resolve().parent if TEXT.is_symlink() else DATA) / "text-index.json"
# The other ledgers that describe the private corpus rather than the papers live beside it: the
# identification of every PDF (original file names included), the open-access fetch log, failed
# fetches, and PDFs not yet identified.
CORPUS = TEXT_INDEX.parent
INGEST = CORPUS / "ingest.json"
FETCHED_FILES = CORPUS / "fetched-files.json"
FETCH_ATTEMPTS = CORPUS / "fetch-attempts.json"
UNIDENTIFIED = CORPUS / "unidentified.json"
PAPERS = DATA / "papers"
SCREENING = DATA / "screening.jsonl"  # one screening verdict per DOI; see load_screening()


def website_repo() -> Path | None:
    """The website repository checkout that receives the compiled site data.

    The archive site lives in that repo (pages/tus-archive); build_site.py writes
    into its public/tus-archive/data/. $TUS_WEBSITE_REPO first, then a clone named `website` beside
    this repo. None if neither holds a package.json.
    """
    env = os.environ.get("TUS_WEBSITE_REPO")
    for cand in ([Path(env).expanduser()] if env else []) + [ROOT.parent / "website"]:
        if (cand / "package.json").exists():
            return cand
    return None


# Where build_site.py writes, relative to the website repo. Served at neuroharmonics.com/tus-archive/data/.
WEBSITE_DATA_REL = Path("public") / "tus-archive" / "data"

# Extracted full text is markdown, produced by MinerU (docs/text-extraction.md).
# Pages are separated by form feeds, so code that needs the first pages splits
# on "\f".
TEXT_SUFFIX = ".md"


def text_path(stem: str):
    """The extracted text for a PDF stem. One name, two extensions."""
    return TEXT / f"{stem}{TEXT_SUFFIX}"


def name_case(s: str | None) -> str | None:
    """A name for display. Some publishers register authors in capitals ("CHEN", "XI");
    those are recased word by word ("Chen", "Chevidikunnan", "Henneman"). Any name with a
    lower-case letter is left exactly as registered, so "McDonald" or "van der Berg" survive."""
    if not s or not s.isupper():
        return s
    return re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), s.lower())


def display_authors(authors: list[dict] | None) -> list[dict]:
    """The manifest's author list with all-capital names recased for display. The manifest keeps
    the names as the publisher registered them."""
    return [{**a, **{k: name_case(a[k]) for k in ("family", "given", "name") if a.get(k)}}
            for a in (authors or []) if isinstance(a, dict)]


# Contact address sent to Crossref, Europe PMC, PubMed, Unpaywall and OpenAlex for polite-pool
# identification. Set it in the shell (`export TUS_MAILTO=...`); it is never written into the
# repository. Unset, Crossref, Europe PMC and PubMed still answer; Unpaywall does not, so
# acquire.py stops with a message rather than list every paper as paywalled.
MAILTO = os.environ.get("TUS_MAILTO", "")

# A DOI in running text. Trailing punctuation is stripped separately: a naive greedy
# match swallows the full stop that ends the sentence, and sometimes a following word.
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+)")

# Publisher boilerplate that looks like a DOI but identifies the journal or a
# reference, not this paper. Checked as a prefix against the captured DOI.
DOI_BLOCKLIST = (
    "10.1016/j.brs.0000",  # placeholder seen in some Elsevier proofs
)


def datacite(doi: str) -> dict | None:
    """Title, year, authors and abstract for a DOI registered with DataCite.

    arXiv, Zenodo and OSF DOIs are not in Crossref, so a Crossref lookup returns
    nothing and the paper loses its authors. DataCite is key-free. Returns None on any failure; the callers already treat a missing
    record as "not found" and try elsewhere.
    """
    import httpx

    try:
        r = httpx.get(f"https://api.datacite.org/dois/{doi}", timeout=30,
                      headers={"User-Agent": f"tus-paper-archive/1.0 (mailto:{MAILTO})"})
        r.raise_for_status()
        a = r.json()["data"]["attributes"]
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    authors = [{"family": c.get("familyName") or c.get("name"), "given": c.get("givenName")}
               for c in a.get("creators") or [] if c.get("familyName") or c.get("name")]
    abstract = next((d.get("description") for d in a.get("descriptions") or []
                     if d.get("descriptionType") == "Abstract"), None)
    return {"title": (a.get("titles") or [{}])[0].get("title"),
            "year": a.get("publicationYear"), "journal": a.get("publisher"),
            "authors": authors, "abstract": abstract}


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj) -> None:
    """Write pretty, stable JSON. Sorted keys so diffs are meaningful in review."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


# Every dash Unicode offers that is not the ASCII hyphen a DOI is allowed.
DASHES = str.maketrans({c: "-" for c in
                        "\u2010\u2011\u2012\u2013\u2014\u2015\u2043\u2212\u00ad\ufe58\ufe63\uff0d"})


def clean_doi(raw: str) -> str | None:
    """Normalise a DOI captured from PDF text.

    PDF text extraction mangles DOIs in predictable ways, and each fix here
    corresponds to a real failure seen in this corpus.
    """
    d = raw.strip().lower()
    # Typographic dashes where a DOI can only contain an ASCII hyphen. Publishers
    # and PDF extraction both introduce them: one candidate arrived as
    # "10.3969/j.issn.1672\u20436731.2022.04.006" with U+2043 HYPHEN BULLET, which
    # resolves nowhere and matched nothing.
    d = d.translate(DASHES)
    d = d.rstrip(").,;:'\"]}>")           # sentence punctuation swallowed by the match
    d = re.sub(r"\s+", "", d)              # line-wrap inside the suffix
    # Trailing words glued on by a missing space, e.g. ".../j.brs.2024.04.013Received"
    d = re.sub(r"(received|accepted|published|available|downloaded|http).*$", "", d)
    if d.endswith("."):
        d = d[:-1]
    if any(d.startswith(b) for b in DOI_BLOCKLIST):
        return None
    if not re.fullmatch(r"10\.\d{4,9}/\S+", d):
        return None
    if len(d) < 12:  # implausibly short: almost certainly a truncated capture
        return None
    return d


def normalise_title(t: str | None) -> str:
    """Fold a title to a comparison key: lowercase alphanumerics only.

    Used for duplicate detection when a DOI is unavailable, and to cross-check a
    Crossref hit against the PDF's own embedded title.
    """
    if not t:
        return ""
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", t.lower())


def surname_slug(surname: str) -> str:
    """ASCII, lowercase, alphabetic-only surname for a citekey.

    Hyphens and particles collapse: "Butts Pauly" -> buttspauly,
    "Jiménez-Gambín" -> jimenezgambin.
    """
    s = unicodedata.normalize("NFKD", surname)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z]", "", s.lower())


def compact_title(title: str, max_words: int = 8) -> str:
    """CamelCase compact title for filenames, matching the corpus convention."""
    stop = {
        "a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on",
        "or", "the", "to", "with", "is", "are", "its", "via", "using", "based",
    }
    t = unicodedata.normalize("NFKD", title)
    t = "".join(c for c in t if not unicodedata.combining(c))
    # A title set entirely in capitals is a typesetting choice, not a title full
    # of acronyms. Left alone, the acronym rule below keeps every short word
    # uppercase and produces
    # "EFFECTHIGHFREQUENCYSOUNDWAVESHEARTMUSCLE", which cannot be read at all.
    # Lowercase it first so the normal capitalisation applies; mixed-case titles
    # are untouched, so a real acronym in one still survives.
    if t.isupper():
        t = t.title()
    words = re.findall(r"[A-Za-z0-9]+", t)
    kept = [w for w in words if w.lower() not in stop] or words
    out = []
    for w in kept[:max_words]:
        out.append(w if w.isupper() and len(w) <= 6 else w[:1].upper() + w[1:])
    return "".join(out)


def paper_stem(year, surname: str | None, title: str | None) -> str:
    """The filename for a paper, and for its extracted markdown.

        2021_Collins_InhibitoryThermalEffectsFocusedUltrasound

    Year first, so a directory listing sorts chronologically -- which is how this
    corpus is actually read.

    This is the only place the convention is written; rename.py, organise_files.py
    and prep_folder.py all call it, so in-scope and out-of-scope files cannot
    drift apart.

    Underscore separates the fields and never appears inside one: surname_slug
    collapses "Butts-Pauly" to "buttspauly" and compact_title strips punctuation,
    so a stem always splits into exactly three parts. `_supp` is appended by the
    caller for supplementary files.
    """
    fam = surname_slug(surname or "").capitalize() or "Unknown"
    return f"{year or 'nd'}_{fam}_{compact_title(title or 'Untitled')}"


def citekey_base(year, surname: str | None) -> str:
    """The citekey stem: 2014legon. A collision suffix is added by the caller.

    Year first to match paper_stem, so a citekey and a filename sort the same way
    and can be read against each other at a glance.
    """
    return f"{year or 'nd'}{surname_slug(surname or '') or 'anon'}"


# Preprint servers. A preprint whose published version is held or listed must not be fetched twice,
# and a preprint has no journal to count.
PREPRINT_DOI = re.compile(
    r"^10\.(1101|64898|21203|2139|48550|31234|20944|36227|22541)/|^10\.2196/preprints\.", re.I)


def released_manifest() -> dict[str, dict]:
    """The manifest papers of the most recent release tag, or {} if there is none. A released
    citekey is public, so it decides which paper owns a key."""
    try:
        tags = subprocess.run(["git", "-C", str(ROOT), "tag", "--list", "v*", "--sort=-creatordate"],
                              capture_output=True, text=True, check=True).stdout.split()
        if not tags:
            return {}
        out = subprocess.run(["git", "-C", str(ROOT), "show", f"{tags[0]}:data/manifest.json"],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return {}
    return json.loads(out).get("papers", {})


def assign_citekeys(groups: dict[str, list[str]], released: dict[str, str],
                    working: dict[str, str]) -> dict[str, str]:
    """Citekeys from citekey_base groups ({base: [doi, ...]}); `released` and `working` map
    lowercased DOI -> key. A paper keeps its own key (base, or base plus one letter), the released
    one first. A newcomer takes its bare base when alone, else the first free letter in DOI order.

    Every released key is reserved, even after its paper is excluded or merged, and a suffix that
    spells another group's base is skipped (a 2026 Chen paper must not take 2026cheng)."""
    bases = set(groups)
    citekey: dict[str, str] = {}
    taken: set[str] = set(released.values())

    def own(key: str | None, base: str, crossing_ok: bool = False) -> bool:
        return bool(key) and (key == base or (key[:-1] == base and key[-1] in ascii_lowercase
                                               and (crossing_ok or key not in bases)))

    # Released keys first (even one that spells another base), then bare, then suffixed.
    kept = []
    for base, dois in groups.items():
        for doi in dois:
            r, w = released.get(doi.lower()), working.get(doi.lower())
            if own(r, base, crossing_ok=True):
                kept.append((0, r, doi))
            elif own(w, base):
                kept.append((1 if w == base else 2, w, doi))
    claimed = set()
    for _, key, doi in sorted(kept):
        if key not in claimed:
            citekey[doi] = key
            claimed.add(key)
            taken.add(key)

    for base, dois in sorted(groups.items()):
        newcomers = sorted(d for d in dois if d not in citekey)
        if not newcomers:
            continue
        if len(dois) == 1 and base not in taken:
            citekey[newcomers[0]] = base
            taken.add(base)
            continue
        for doi in newcomers:
            key = next((f"{base}{c}" for c in ascii_lowercase
                        if f"{base}{c}" not in taken and f"{base}{c}" not in bases), None)
            if key is None:
                raise SystemExit(f"citekey: no free suffix letter left for {base} ({doi})")
            citekey[doi] = key
            taken.add(key)
    return citekey


# --- language of the full text (E10) -----------------------------------------
# Function words common in each language. A garbled English extraction (letters spaced out,
# words run together) scores low on every list and so stays English: only a text where another
# language clearly wins, or where non-Latin script dominates, is judged not English.
_STOPWORDS = {
    "en": "the and of was were with that this from which are have been these those than".split(),
    "de": "der die das und nicht mit von den dem des ist wurde wurden eine einer bei auch sich".split(),
    "es": "el la los las del que y por para con una como fue se al sus".split(),
    "fr": "le les des et une dans par pour sur est sont au aux du avec".split(),
    "pt": "os as do da dos das que para com uma não foi pelo pela".split(),
    "it": "il lo gli della delle degli che per con una sono è nel nella".split(),
    "hu": "és hogy nem az egy volt mint vagy csak meg".split(),
}


# PubMed's mark for an article not written in English: the English title is a translation and is
# printed in square brackets ("[Effects of transcranial magneto-acoustic ...]"). It is the only
# language signal the sweep carries before a PDF exists, so it lets E10 act before a fetch.
TRANSLATED_TITLE = re.compile(r"^\s*\[.+\]\.?\s*$", re.S)


def text_language(text: str) -> str:
    """'en', a two-letter code for another Latin-script language, or 'non-latin'. Used for E10.
    Calibrated on the held corpus so that badly extracted English text passes."""
    letters = sum(c.isalpha() for c in text) or 1
    nonlatin = sum(1 for c in text if c.isalpha()
                   and not ("a" <= c.lower() <= "z" or "\u00c0" <= c <= "\u024f")) / letters
    if nonlatin > 0.3:
        return "non-latin"
    words = re.findall(r"[^\W\d_]+", text.lower())
    n = len(words) or 1
    share = {k: sum(w in set(v) for w in words) / n for k, v in _STOPWORDS.items()}
    best = max((k for k in share if k != "en"), key=share.get)
    return best if share[best] > 0.04 and share[best] > 2 * share["en"] else "en"


# --- conference output -------------------------------------------------------
# All conference output is out (E8), abstracts and full proceedings papers alike.
# A boundary that needs judgement is applied inconsistently, so this one is
# applied in code.

# IEEE conference series. IEEE also publishes journals (TBME, TUFFC, TMI) under
# the same 10.1109 prefix, so the series name is what distinguishes them.
_CONF_DOI = re.compile(
    r"^10\.1109/(embc|iembs|ius|ultsym|uffc|smc|ner|bhi|embs|mems|isbi)"
    r"|^10\.1145/"          # ACM
    r"|^10\.1115/(dmd|imece|detc|sbc|ipack|icone)"  # ASME conference series; ASME journals are 10.1115/1.*
    r"|^10\.1117/12\."      # SPIE proceedings; SPIE JOURNALS are 10.1117/1.*
    r"|^10\.32470/ccn"      # CCN
    # Experimental Biology meeting abstracts, published as supplements to Physiology and
    # (before 2023) the FASEB Journal: 10.1152/physiol.2024.39.S1.1940, 10.1096/fasebj.2020.34.s1.04362.
    r"|^10\.1152/physiol\.\d{4}\.\d+\.s1\."
    r"|^10\.1096/fasebj\.\d{4}\.\d+\.s1\.",
    re.I)

_CONF_VENUE = re.compile(
    r"\bconference\b|\bsymposium\b|\bcongress\b|annual meeting|\bworkshop\b"
    r"|proceedings of (the )?(ieee|spie|\d+)|conference series|meeting abstracts?\b",
    re.I)

# Venues whose names contain a conference word but are ordinary journals. Without
# this, "Proceedings of the National Academy of Sciences" reads as a conference
# and PNAS papers are thrown out.
_NOT_CONF_VENUE = re.compile(r"national academy of sciences|neurophotonics", re.I)


def is_conference(doi: str | None = None, journal: str | None = None,
                  record_class: str | None = None) -> bool:
    """Is this conference output -- abstract, poster or full proceedings paper?"""
    if journal and _NOT_CONF_VENUE.search(journal):
        return False
    # Our own classes, and the registry types OpenAlex and Crossref use.
    if (record_class or "").lower() in ("conference_abstract", "proceedings_article", "conference-paper",
                                         "conference-abstract", "proceedings-article", "conference_paper"):
        return True
    return bool(_CONF_DOI.match(doi or "")) or bool(_CONF_VENUE.search(journal or ""))


# ---------------------------------------------------------------------------
# The screening ledger
# ---------------------------------------------------------------------------

def load_screening() -> dict[str, dict]:
    """The screening ledger, keyed by lower-case DOI: one row per paper ever screened.

    Each row carries doi, verdict (relevant | not_relevant | unspecified), criterion, reason,
    record_class, the run that decided it, and, where an earlier run decided differently,
    a `history` list of the superseded {run, verdict, criterion}.
    """
    out: dict[str, dict] = {}
    if SCREENING.exists():
        for line in SCREENING.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                out[row["doi"].lower()] = row
    return out


def write_screening(ledger: dict[str, dict]) -> None:
    lines = [json.dumps(ledger[k], ensure_ascii=False, sort_keys=True) for k in sorted(ledger)]
    SCREENING.write_text("\n".join(lines) + "\n", encoding="utf-8")


def record_screening(rows, run: str, ledger: dict[str, dict] | None = None, write: bool = True) -> tuple[int, int]:
    """Merge verdict rows into the ledger under the name of the run that produced them.

    A row for a DOI already present replaces it, and the old verdict is kept under `history`
    unless it is the same run and verdict. Rows without a doi or a verdict are ignored.
    A person's decision is never replaced by a model's `unspecified`; each one kept is named.
    Returns (added, replaced).
    """
    ledger = load_screening() if ledger is None else ledger
    added = replaced = 0
    for r in rows:
        if not isinstance(r, dict) or not r.get("doi") or not r.get("verdict"):
            continue
        doi = r["doi"].lower()
        new = {k: v for k, v in r.items() if k != "history"}
        new["doi"] = doi
        new["run"] = run
        # E9 is a reversible scope ruling: build_parked.py lists every row that carries this,
        # and a verdict file never does, so a re-screen would otherwise drop it from the list.
        if new.get("criterion") == "E9":
            new.setdefault("parked_class", "neural_regeneration")
        old = ledger.get(doi)
        if (old is not None and old.get("resolved_by") == "human" and old["verdict"] != "unspecified"
                and new["verdict"] == "unspecified" and new.get("resolved_by") != "human"):
            print(f"  kept the person's decision on {doi} ({old['verdict']}); {run} returned unspecified")
            continue
        if old is not None:
            hist = old.get("history", [])
            same = old.get("run") == run and old.get("verdict") == new.get("verdict") and old.get("criterion") == new.get("criterion")
            if not same:
                hist = hist + [{k: old[k] for k in ("run", "verdict", "criterion") if old.get(k) is not None}]
                replaced += 1
            if hist:
                new["history"] = hist
        else:
            added += 1
        ledger[doi] = new
    if write:
        write_screening(ledger)
    return added, replaced
