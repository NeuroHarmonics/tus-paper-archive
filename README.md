# TUS Paper Archive

[![Version](https://img.shields.io/github/v/tag/NeuroHarmonics/tus-paper-archive?label=version&sort=semver)](https://github.com/NeuroHarmonics/tus-paper-archive/releases) [![Data licence](https://img.shields.io/badge/data-CC%20BY%204.0-blue)](LICENSE-DATA) [![Code licence](https://img.shields.io/badge/code-MIT-blue)](LICENSE)

A structured record of the primary literature on ultrasound neuromodulation: every published study that delivered ultrasound to neural tissue to modulate its function. For each study the archive records what was stimulated, the device, and the acoustic and pulse-timing parameters as the paper states them, following the ITRUSST reporting standard ([Martin et al. 2024](https://doi.org/10.1016/j.brs.2024.04.013)). Each number is stored with the sentence of the paper it was read from.

The records can be browsed and filtered at [neuroharmonics.com/tus-archive](https://neuroharmonics.com/tus-archive). The archive is maintained by NeuroHarmonics.

## Scope

A paper is included when it reports an original ultrasound exposure delivered to neural tissue with the intent of modulating its function. Excluded are reviews and reanalyses, device characterisation and simulation, ablation, blood-brain barrier opening and drug delivery, stimuli other than ultrasound, engineered sensitisation, tissue repair, conference output, theses, and papers whose full text is not in English. The criteria and worked examples are in [INCLUSION.md](INCLUSION.md).

## Records

Each included paper has one record, `data/papers/<citekey>.json`, holding:

- bibliography from Crossref, and the abstract with the service it came from;
- study classification: model system, species, conditions, readouts and their timing, anaesthesia, randomisation, blinding, sham and auditory controls, direction of effect, and adverse events;
- one exposure per anatomical target and fundamental frequency, each with the target (a controlled vocabulary built on UBERON, with the paper's own words), the device, the fundamental frequency, pressure and intensity in separate free-field, in situ and unspecified blocks, the waveform, pulse duration, pulse repetition frequency, duty cycle, sonication duration, and the paper's own description of the protocol;
- provenance: the extracting model and date, the supporting sentence for every number, the extractor's flags, and the outcome of the second read and tie-break for each number.

Every field holds a value, `not_reported` (the field applies and the paper does not state it) or `null` (the field does not apply). Values are not derated, converted between domains, or taken from supplements, figures, datasheets or other papers. Field definitions, vocabularies and units are in [SCHEMA.md](SCHEMA.md).

## Data files

| path | contents |
|---|---|
| `data/papers/<citekey>.json` | one record per paper |
| `data/abstracts/<citekey>.json` | the abstract and its source |
| `data/manifest.json` | bibliography and file identity for every included paper |
| `data/screening.jsonl` | one screening verdict per DOI for every paper screened, with any earlier verdict it replaced |
| `data/excluded.json` | papers screened out, with the criterion that failed |
| `schema/paper.schema.json` | JSON Schema for a record |
| `schema/targets.json` | the target vocabulary with UBERON ids |

The site offers all records as a single download without abstracts. The PDFs and their extracted text are copyrighted or derived from copyrighted work and are held privately; abstracts and short attributed quotations are published.

## Method

Candidates are harvested from Europe PMC and PubMed by keyword and by citation chaining from every included paper (its references and the works that cite it). Exclusions that need no judgement (conference output, grey literature, non-English articles marked as such by PubMed) are applied by script. The remaining candidates are screened by a language model against the inclusion criteria, with every verdict file checked against its batch; undecided papers are read again by a stronger model with fuller text, and a random sample of exclusions is re-read to measure the false-exclusion rate. Open-access PDFs are fetched; others are obtained through institutional access. PDFs are identified by DOI through Crossref, converted to Markdown with MinerU ([docs/text-extraction.md](docs/text-extraction.md)), and extracted by a language model under a prompt rendered from SCHEMA.md. A record is accepted only if it validates against the schema and every quoted sentence occurs in the paper's text. The procedure for each step is in [docs/operations.md](docs/operations.md).

## Reliability

Extracted values are not checked by hand. Every number must be supported by a sentence found in the paper, the duty cycle is recomputed from pulse duration and repetition frequency and a mismatch is flagged, and the extractor flags values that are figure-only or where text and table disagree. Each record's numbers are then read a second time by a different model that does not see the first read; where the two disagree, a third model rules on each field with both readings in front of it, and the ruling is written into the record. Each number on the site shows whether two reads stand behind it.

## Corrections and additions

Each paper page on the site links to a GitHub issue form for a correction, which asks for the field, the correct value and the sentence of the paper that states it. Other forms propose a missing paper or a general change; see [CONTRIBUTING.md](CONTRIBUTING.md). A correction is an edit to the record with `provenance.human_edited` set to `true`, which protects it from re-extraction, and takes effect at the next release.

## Running the pipeline

Requires [uv](https://docs.astral.sh/uv/). The full-text step provisions MinerU into `~/.cache/tus-paper-archive/mineru-venv` on first run. No API keys are needed; Crossref, Europe PMC, PubMed and Unpaywall are sent a contact address read from the `TUS_MAILTO` environment variable. Scripts that read PDFs or full text expect the private corpus at `library/` and `data/text/`; scripts that work on the records need only this repository.

```bash
uv sync
uv run scripts/status.py        # the current state of the archive
uv run scripts/validate.py      # check every record
uv run scripts/build_prompt.py  # render docs/extraction-prompt.md from SCHEMA.md
```

The monthly sequence of screening, ingest, extraction, second read, tie-break and release is in [docs/operations.md](docs/operations.md). `scripts/prep_folder.py` applies the archive's file naming and text extraction to a folder of papers outside it.

## Citation

Cite the release used, in the form: NeuroHarmonics (year). *TUS Paper Archive*, version YYYY.MM.N. https://neuroharmonics.com/tus-archive. Releases are calendar-versioned (`YYYY.MM.N`) and tagged `vYYYY.MM.N`; the version is stamped into every data file and shown on the site. [CITATION.cff](CITATION.cff) carries the same information in machine-readable form, and [CHANGELOG.md](CHANGELOG.md) lists what changed in each release.

## Licence

Code and agent definitions: MIT ([LICENSE](LICENSE)). Records, vocabularies, manifest, screening decisions and other data files: Creative Commons Attribution 4.0 ([LICENSE-DATA](LICENSE-DATA)), with attribution to the TUS Paper Archive and the version used. Abstracts and quoted sentences remain the copyright of their publishers and authors and are reproduced under the quotation exception and fair dealing; they are not covered by the data licence.
