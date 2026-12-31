# Operating the archive

Procedures for running the pipeline, its conventions and its operating rules. The README describes the archive and what each script does.

For the current state, run `uv run scripts/status.py`. Counts are never written into documents by hand.

## Environment

- `uv` for Python. `pdftotext` (poppler) is the fallback text extractor only.
- MinerU is provisioned by `scripts/extract_text.py` on first run into `~/.cache/tus-paper-archive/mineru-venv`, outside the repository. See [text-extraction.md](text-extraction.md).
- No API keys. Crossref, Europe PMC, PubMed and Unpaywall are key-free and are sent a `mailto`, read from the `TUS_MAILTO` environment variable (`MAILTO` in `scripts/common.py`); set it in your shell profile before a run. OpenAlex is metered, so it is off by default (`--use-openalex`) and nothing depends on it.
- The PDFs and text are held in a private repository and reached through the `library/` and `data/text/` symlinks; its README has the two `ln -s` lines. Commit there after any ingest.

## Screening wave

1. `uv run scripts/sweep.py` then `uv run scripts/enrich_abstracts.py --apply` and `uv run scripts/prescreen.py --apply --crossref`. The sweep chains from every included paper, its references and the works that cite it, through Europe PMC. A full run took 31 minutes in November 2026 and prints its progress; a stopped run resumes where it stopped when the same command is run again.
2. `uv run scripts/build_batches.py --out <dir>` writes year-stratified batches.
3. Launch one `paper-screener` agent per batch with the prompt in [screening-prompt.md](screening-prompt.md), substituting the batch path and an output path in a scratch directory. The output contract is in the prompt, not only in the agent definition.
4. `uv run scripts/check_verdicts.py --batches <dir> --verdicts <files> --apply`. It exits non-zero on a file that is short, has extras, or omits a DOI, and records nothing in that case; when every file passes, `--apply` records the verdicts in `data/screening.jsonl` under the file's name.
5. Second read. `uv run scripts/build_second_read.py --out <dir> --audit 100 --audit-from <batches dir>` writes batches of every `unspecified` verdict and every title-only candidate, each with its abstract fetched by DOI and, where Europe PMC holds one, the open-access full text with the methods first. Launch one `paper-screener` per batch on the stronger model, with the screening prompt plus a sentence saying it is a second read on fuller text and that a record with no text stays `unspecified`. The audit batches hold a random sample of the first read's exclusions exactly as the first screener saw them; screen those with the ordinary prompt, record nothing from them, and report how many the second reader would have included. Validate and apply the second-read files with `check_verdicts.py` as in step 4. Candidates held as PDFs are screened from their full text: give the screener the path to the Markdown.
6. `uv run scripts/build_decisions.py` lists the `unspecified` verdicts that remain for a person. `uv run scripts/build_title_review.py` lists candidates with no abstract and a relevant title, which are not decided by a model (INCLUSION.md). A person's decisions are written as a verdict file and recorded in the same way; they replace the earlier model verdict.
7. `uv run scripts/acquire.py --fetch` downloads the open-access papers and writes `data/wanted.html`, the list for a person with institutional access. `data/fetch-to-screen.json` is the hand-kept list of title-only papers worth fetching; before a release, remove its entries that are now held or decided, since their outcomes are in the ledger and the manifest. Papers obtained by hand go into `candidates/`. A Safari `.pdf.download` bundle is a directory holding the finished PDF; move the PDF out.

## Ingest

`uv run scripts/extract_text.py`, `uv run scripts/identify.py`, then `uv run scripts/build_candidate_batch.py --out <dir>` for hand-added PDFs that have no verdict yet, screen them, and `uv run scripts/rename.py --apply`. `rename.py` preserves existing citekeys and keeps a merged preprint as an alternate of its version of record. A released citekey never moves to another paper and is never reissued; `uv run scripts/test_citekeys.py` checks the manifest against the latest release tag. `uv run scripts/fetch_paper_abstracts.py` fetches abstracts for the new records. Then `uv run scripts/audit_scope.py`, the deterministic scope backstop; it must stay clean, and a paper it flags that has been reviewed and kept goes into `data/scope-audit-acknowledged.json`.

Preprints are included as soon as they appear and are replaced by the version of record when it is published. At every update, `uv run scripts/link_preprints.py --find-published` asks Crossref afresh for a published version of each preprint record. Each one it finds is obtained into `candidates/` and ingested as above; `uv run scripts/link_preprints.py --apply` then merges the pair under the version of record's citekey, with the preprint's DOI and PDF kept on it. The preprint's record in `data/papers/` is deleted and the version of record is extracted as a new record, because its quotes must occur in the text of the file it is filed under. Journals often change the title, and some pairs are not linked by any metadata. `uv run scripts/link_preprints.py --similar` lists held preprints that share most authors and much of their abstract with another held paper. Read each pair, since papers from one group can be similar, and merge the confirmed ones with `--apply --confirm PREPRINT=PUBLISHED`.

`acquire.py` applies the same checks before writing the want-list: a preprint whose published version is held or listed is dropped, the published version of a held preprint is listed with a note to replace it, a preprint that resembles a held paper is marked "check first", and verdicts that predate the prescreen's grey-literature and conference rules are re-tested against them.

## Extraction wave

1. `uv run scripts/build_extract_batches.py --out <scratch>/bulk --size 5` writes one batch file per five citekeys that have no record yet.
2. Launch one `paper-extractor` agent per batch, about ten at a time. The agent prompt is short: read `docs/extraction-prompt.md`, substitute `<REPO>`, `<BATCH>` and `<OUT_DIR>` (a scratch directory, never `data/papers`), write one file per citekey, run `check_records.py --batch <BATCH> --dir <OUT_DIR> --no-strip` at most twice and fix between runs, keep helper scripts in a per-batch scratch subdirectory, and reply with the file list. Tell it to copy quotes from the Markdown by splitting on the newline character, not `splitlines()`: MinerU emits Unicode line separators that `splitlines()` treats as line breaks.
3. When the wave's files exist: `uv run scripts/check_records.py --batches <scratch>/bulk --dir <scratch>/bulk/out --promote-to data/papers`. Only records that pass are copied. A killed agent leaves no file and the promote step finds it missing; re-run the same command after relaunching.

A paper the extractor judges out of scope on reading the full text goes into `data/scope-recheck.json` by hand; `build_site.py` keeps those off the site until a decision is made: the entry is removed (keep), or the paper is moved to `excluded.json` and its record deleted (exclude). Rule on them in one pass with `uv run scripts/apply_scope_recheck.py RULINGS.json --apply`, where the rulings file is a JSON array of `{citekey, outcome, criterion, reason}` covering the held list exactly. It deletes each excluded record and its text, parks the PDF in `library/_out_of_scope/`, appends to `excluded.json`, replaces the verdict in `screening.jsonl` and empties the held list; it refuses to write anything if a citekey is missing, unknown, or has no PDF in the ingest index. Follow it with `rename.py --apply` to rewrite the manifest, then `derive.py`, `validate.py` and `build_site.py`.

## Second pass and tie-break

Every numeric field is read twice by different models, and a third model settles the fields on which the two disagree. No step in this section requires a person. A record is edited by hand only in response to a reader's report, and that edit carries `human_edited: true`.

1. `uv run scripts/build_second_pass.py --out <scratch>/second` writes one skeleton per record (the exposure structure with every number replaced by `?`, and no quotes, protocol text or flags), batch files of five, and renders `docs/second-pass-prompt.md`. With `--citekeys` it does so for the named records only, which is how records from a monthly wave are handled.
2. Launch one `paper-verifier` agent per batch, about ten at a time, with that prompt and its three placeholders substituted. The agent is a different model from the first reader, never opens `data/papers`, and runs `check_second_pass.py --batch <BATCH> --dir <OUT_DIR> --no-strip` at most twice. Give each agent its own `_scratch/batch_NNN/` folder.
3. `uv run scripts/check_second_pass.py --batches <scratch>/second --dir <scratch>/second/records` removes any second-read number whose quote is not in the text. Then `uv run scripts/validate.py --strip-unquoted` applies the mechanical applicability rules to the records, and `uv run scripts/compare_records.py --a data/papers --b <scratch>/second/records --numeric-only --write-second-pass` writes `provenance.second_pass` into every record.
4. `uv run scripts/build_tiebreak.py --second <scratch>/second/records --out <scratch>/tiebreak` writes a case file for every record with an unruled disagreement, giving both values and both quotes per field, packs batches of about fifteen disputed fields, and renders `docs/tiebreak-prompt.md`. Launch one agent per batch on the strongest model available, again about ten at a time; it runs `check_tiebreak.py` at most twice.
5. `uv run scripts/apply_tiebreak.py --cases <scratch>/tiebreak/cases --verdicts <scratch>/tiebreak/verdicts` writes each ruling into `provenance.tiebreak` and corrects the value where the ruling went against the published one. It settles two consequences within the exposure: an in situ block whose numbers are all null has null method fields, and a continuous-wave exposure that now carries a PRF or duty cycle is pulsed. Then `uv run scripts/derive.py` and `uv run scripts/validate.py`.
6. The second reader's records and the verdict files are kept outside the public repository, in the private corpus repository under `second-pass-<date>/`; they are the only copy of the reading that was not adopted.

## Vocabulary patches

After a wave, `uv run scripts/vocab_report.py` tallies the free text behind every `other`. Promotion follows SCHEMA.md section 10: edit SCHEMA.md and `schema/paper.schema.json`, write an idempotent `scripts/promote_vocab_<version>.py` that relabels the affected records by string match on their free text and prints every change, run it, and add the changelog line.

## Release

`uv run scripts/release.py` shows the version it would cut, and refuses while TUS-like candidates are unscreened or undecided or relevant papers are not held; run `acquire.py` first, because a want-list older than the ledger is refused too. `--accept-gaps` releases anyway and writes the counts into the changelog entry. `--apply` writes `VERSION`, rebuilds the site data into the website checkout, prepends the changelog entry, commits and tags. Then push with tags, and in the website repository commit `public/tus-archive/data` on a branch, merge and deploy. `uv run scripts/monthly_summary.py --format linkedin` writes the text for a post from the same diff.

## Conventions

- Filenames and citekeys are year first: `2021_Collins_InhibitoryThermalEffects….pdf` and `2021collins`, with a letter suffix when a year and surname repeat. `common.paper_stem()` is the only place the convention is written.
- One name, two extensions: `library/<stem>.pdf` and `data/text/<stem>.md`. `status.py` checks the one-to-one invariant.
- Three-state values, source quotes and title-only screening follow SCHEMA.md sections 1.5 and 1.6 and INCLUSION.md.
- Device strings carry a quote where one was found (`scripts/backfill_device_quotes.py`); it is optional for them.
- `provenance.human_edited = true` protects a record from re-extraction.
- Track what costs money or judgement to produce (the screening ledger, manifest, the exclusion file, records). Ignore what a script rebuilds (want-lists, review lists, sweep output).

## Operating rules

Each of these guards against a failure that produces wrong data without an error.

**An error path and an empty result must never produce the same value.** Crossref answers an unsupported `select` field with HTTP 400 and a rate limit with 429; either read as "no results" turns every lookup into a false negative.

**An agent's output file is checked by a script; its report is not relied on.** A verdict or record file can be short, carry papers not in its batch, or omit the DOI, with nothing in the agent's reply to say so. `check_verdicts.py` and `check_records.py` exist for this.

**The output contract goes in the prompt.** A running session reads the agent definition once; a change to the prompt reaches every agent launched after it.

**Exclusions take precedence over the inclusion criterion.** MRgFUS thalamotomy, blood-brain barrier opening and nanoparticle stimulation all satisfy "ultrasound applied to neural tissue" literally. `audit_scope.py` is the deterministic backstop.

**Derived state must not overwrite durable state.** `excluded.json` is append-only. Rebuilding it from the screening ledger would lose the exclusions whose PDFs have since been parked.

**A sweep never bypasses a paywall.** Open access is fetched; everything else is listed for a person.

**PDFs and extracted text are never committed.** `.gitignore` enforces it. Abstracts are published on paper pages with their source recorded and are kept out of the bulk download.

**Nothing that cannot be re-acquired for free is deleted by a script.** Excluded PDFs are parked in `library/_out_of_scope/`. `organise_files.py` refuses to delete more than a fifth of the extracted text in one run.

## Reference examples for the timing fields

Martin et al. 2024, Tables 2.1 to 2.3, give worked ITRUSST timing examples for Johnstone, Zeng and Gaur/Mohammadjavadi. All three papers are in the corpus. Any change to the extraction prompt should be checked against them first.
