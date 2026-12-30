# Changelog

## Unreleased

- A landing page at `/landing.html`, linked from the workspace menu

## 0.3.0 (December 2026)

More accurate in every step, and more useful once a dataset is found. Every defect below has a regression test.

Added
- Relationships between columns, with a warning when a column gives the answer away
- A page that checks a file of your own without storing it
- Starter notebooks for datasets and for your own files: load, clean, split and train a first baseline
- Similar datasets on the dataset page
- A choice of sources for each search, and "/" to jump to the title
- 198 more datasets in the bundled catalogue: PMLB, PyTorch Geometric, torchvision and torchaudio (575 in total)
- A second ranking test, 132 labelled titles and 40 labelled duplicate pairs

Changed: accuracy
- Titles are read with rules that know method names, abbreviations such as RL, places and many more subjects
- Ranking gives more weight to the words of the title, and lowers datasets with the wrong type of data
- Copies are recognised by distinctive names, and by an unusual size with the same subject
- Scoring version `suitability-1.2`, ranking version `hybrid-1.2`

Fixed: inspection
- Gaps written as "?" or "-" counted as values, so quality was reported too high
- "1,5" was read as 15 in files with decimal commas, and "$1,200" or "45%" as text
- The first record was still taken as column names in some files, such as the Adult census table
- Dates written as 20240131 were treated as ordinary numbers
- A stray line end in the first rows made a file unreadable

Fixed: results
- Loading code ignored the separator, encoding, missing header, archive member and even the file that had been inspected
- "Machine learning" could be read as machinery, "social media text" as finding objects in pictures, and "country" as counting
- BibTeX split names written as "Family, Given", and a collection export could repeat a citation key
- The number of strong matches stayed the same after an inspection changed the scores

Fixed: interface
- A new search could not be started while another one was running, and nothing said why
- Repeating a search that was still running showed it as waiting
- An incomplete link showed a technical message, and message pages had no main heading
- Bars left an empty gap before their values, and long titles ran out of their card

## 0.2.0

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
