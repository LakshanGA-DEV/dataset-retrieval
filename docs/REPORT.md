# Project report

State of version 0.3.0, December 2026. "Verified" means the command was run and the result was read.

## Summary

The complete path works: title or document, interpretation, search, merging, scoring, explanation, gaps, comparison, file
inspection, history, collections and export. It has been exercised in a browser with demonstration data, and without
demonstration data against the bundled catalogue and real public files on GitHub.

**It is not declared production-ready.** One source has not been confirmed live after its last correction, the benchmark labels need a
second reviewer, and no external security review has been done.

## Status by feature

| Feature | Status | Evidence or gap |
| --- | --- | --- |
| Interpretation with rules and lexicon | Verified | Benchmark and unit tests |
| Interpretation with a language model | Built, not verified with a real model | Tested against a simulated endpoint only |
| Reading PDF, DOCX, TXT, Markdown, CSV | Verified | Unit and browser tests. Scanned PDFs are not read, because there is no text recognition |
| Bundled catalogue | Verified | Works without a network |
| Kaggle, UCI, Hugging Face, OpenML, Zenodo, Data.gov | Verified live by hand, December 2026 | `uv run pytest -m live -rA` |
| World Bank | Corrected after a live failure, **not run live again yet** | Offline tests of the refused indicator |
| Data.gov.in | Not implemented | Its API has no catalogue search. A curated list of resource ids or an official search API is needed |
| Duplicate detection | Verified | Precision 1.0, recall 0.94 on 40 pairs |
| Scoring and explanations | Verified | Unit tests and benchmark |
| Embedding similarity | Built, not verified with a real model | Optional and off by default. The model could not be downloaded on the development machine |
| File inspection | Verified on real files | Five public CSV files of 69 to 6,366 rows, and a recorded OpenML file whose missing-value count matches the recorded one |
| Picture archives | Verified with generated archives | One row per picture from its header. Pictures are not decoded, and no real archive has been tried yet |
| Audio and video | Metadata only | Inspection covers tables and pictures |
| Priorities, keywords, file choice | Verified | Unit and browser tests |
| Loading code | Verified for the bundled catalogue | 52 of 61 scikit-learn, statsmodels and Vega examples ran; the other 9 need a download that was blocked. TensorFlow Datasets and remote sources: calls checked against the published packages, not run |
| Starter notebooks | Verified by running them | 18 files with different separators, encodings, archives and headers, as published datasets and as own files with four project titles each: 90 notebooks without an error. Notebooks for picture, sound and text collections only load the data and were not run |
| Relationships between columns | Verified | Unit tests and 18 public files. They find known traps, such as `alive` repeating `survived` in the Titanic table |
| Checking your own file | Verified | Unit and browser tests, including that nothing is stored |
| Similar datasets | Verified | Unit and browser tests. Their usefulness has not been measured |
| Citations | Verified | Unit and browser tests. BibTeX holds only facts the source states |
| Comparison and combination checks | Verified | Unit and browser tests |
| History, collections, exports, data deletion | Verified | Browser tests |
| Restart recovery, cancellation, retries | Verified | Tests |
| Download progress | Not implemented | Files go directly from the publisher to the browser |
| Accounts and shared collections | Not implemented | A decision to avoid personal data |
| Several server processes | Not supported | See [Architecture](ARCHITECTURE.md#limits-of-the-design) |
| PostgreSQL | Verified | The full server suite passes on versions 16 and 17 |
| Container image | Verified in CI | The `container` job builds it, starts it and completes a search |
| Public deployment | Demonstration only | The public demo shows sample data in temporary storage. It is uploaded by hand and may be older than this repository |

## Interface

The Discover page was compared with the approved design at 1672 × 941. Layout positions agree within a few pixels, and the
colour distribution of the artwork correlates at 0.93 to 0.96. These differences are intentional:

- The ring says "Suitability" instead of "Quality Score", because quality is a separate measurement.
- The verification badge appears only after a file has been inspected.
- Search Insights shows real counts instead of sample figures such as "3,420+ datasets searched".
- The default order is "Best match", which matches how results are sorted.
- Each source shows whether it answered.

The remaining pages use the same colours, type, artwork and components. They were also checked at phone and tablet widths.

## Test results

| Check | Result |
| --- | --- |
| Server tests on SQLite and PostgreSQL | 354 passed, 89% of the code covered |
| Random damage: 2,400 dataset files (this version) and 250 documents (version 0.2) | No crash left |
| Interface unit tests | 14 passed |
| Browser tests, desktop and phone, with WCAG A and AA scans | 18 passed |
| Lint and types, server and interface | No findings |
| Known vulnerabilities in dependencies | None reported by pip-audit and npm audit |
| Backup and restore | A live copy passed SQLite's integrity check and was restored with its searches |

The accessibility scan cannot measure contrast on top of the artwork. Those places were only checked by eye.

Ranking results and their limits are in [Evaluation](EVALUATION.md), security in [SECURITY.md](../SECURITY.md), scoring in
[Scoring](SCORING.md) and the repository layout in [CONTRIBUTING.md](../CONTRIBUTING.md).

## Next steps, in order

1. Run the live World Bank test again and confirm the correction.
2. Have a second person label `benchmark/judgments.toml` independently and report the agreement.
3. Add labelled projects drawn from live results, since the bundled catalogue is not typical of Kaggle or Data.gov.
4. Compare the ranking with and without embeddings, and enable them only if they help on the test split.
5. Try picture inspection on real archives, and let a person choose a table inside an archive.
6. Move rate limits and provider health to shared storage before running more than one process.
