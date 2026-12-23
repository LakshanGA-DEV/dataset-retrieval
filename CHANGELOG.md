# Changelog

## 0.2.0 (unreleased)

A full audit of the project. Every defect below has a regression test.

Added
- Priorities that reorder results, and keywords that can be corrected
- Loading code for each source, BibTeX citations and collection exports
- A choice of which file to inspect, and inspection of picture archives
- Join suggestions for tables that share a place

Fixed: results
- A place was reported as covered when only a similar name appeared, such as Indiana for India
- Different datasets were merged when they cited the same paper or source page
- "News" was ignored as a subject, and words in Tamil, Hindi and accented scripts were cut into pieces
- Text such as "p < 0.05 and q > 3" was damaged; several licences, dates and DOIs were not understood
- Text-to-speech datasets were listed as speech recognition, and time-series classification as forecasting
- World Bank returned nothing when its search listed one series that the details request refused

Fixed: inspection
- The first row was lost in files without column names, and the first column in files with row names
- Dates and decimals in Parquet files, UTF-16 files and unnamed workbooks were not read properly
- A damaged compressed file was reported as a memory problem

Fixed: reliability
- Missing extra detail could pause Hugging Face or discard all its results; one slow query discarded the others
- Known row counts and files were lost when a dataset was found again
- Two searches storing the same dataset at once could fail and start over
- Damaged Word files and very large page numbers caused server errors
- Requests for unknown items created empty workspaces, and job titles outlived the retention period
- A sample search reused the description of the previous search

Changed
- Uploaded documents are read in a separate, limited process
- Scoring version `suitability-1.1`, ranking version `hybrid-1.1`

## 0.1.0

First working version.

- Project interpretation from a title, description or document, with corrections
- Adapters for Kaggle, UCI, World Bank, Data.gov, Hugging Face, OpenML and Zenodo, and a bundled catalogue
- Duplicate detection, explained suitability scores, research gaps, comparison and combination checks
- File inspection in an isolated process
- History, collections, notifications and report exports
- Benchmark with baselines, browser tests, container image and CI

Not yet confirmed against the live dataset services; see `docs/PROVIDERS.md`.
