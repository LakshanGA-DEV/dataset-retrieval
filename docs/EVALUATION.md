# Evaluation

```bash
cd backend
uv run python ../benchmark/run.py            # print the report
uv run python ../benchmark/run.py --check    # fail if results.json is out of date
uv run python ../benchmark/performance.py    # timings on your machine
```

The benchmark uses no network, and its only randomness is a seeded bootstrap.

## Setup

- **Corpus:** the 575 real datasets in the bundled catalogue. The first set of projects uses the 377 datasets that were
  there when it was labelled, so its figures stay comparable with earlier versions.
- **Projects:** two sets of titles, each split into development and test before tuning. First set: 12 and 32. Second set:
  12 and 24, on subjects the first one lacks. Only development titles were used to choose rules and weights.
- **Labels:** 2 = covers the subject and can be used for the goal as published; 1 = same subject with another task,
  data type, population or scope; 0 = everything else.

## Ranking

First set, test split, 32 projects:

| Method | P@5 | Recall@10 | MRR | nDCG@10 | 95% interval |
| --- | --- | --- | --- | --- | --- |
| Keyword overlap | 0.287 | 0.609 | 0.786 | 0.612 | 0.508 to 0.718 |
| BM25 | 0.394 | 0.720 | 0.964 | 0.759 | 0.684 to 0.826 |
| Relevance without the lexicon | 0.425 | 0.792 | 0.927 | 0.791 | 0.720 to 0.855 |
| Relevance | 0.469 | 0.780 | 0.932 | 0.812 | 0.735 to 0.886 |
| Suitability | 0.463 | 0.797 | 0.979 | 0.847 | 0.783 to 0.907 |

Second set, test split, 24 projects:

| Method | P@5 | Recall@10 | MRR | nDCG@10 | 95% interval |
| --- | --- | --- | --- | --- | --- |
| Keyword overlap | 0.275 | 0.710 | 0.704 | 0.632 | 0.493 to 0.754 |
| BM25 | 0.408 | 0.875 | 0.856 | 0.796 | 0.692 to 0.890 |
| Relevance without the lexicon | 0.458 | 0.886 | 0.931 | 0.859 | 0.766 to 0.935 |
| Relevance | 0.467 | 0.923 | 0.979 | 0.864 | 0.781 to 0.930 |
| Suitability | 0.458 | 0.931 | 0.927 | 0.860 | 0.776 to 0.932 |

Most projects have fewer than five relevant datasets, so the highest possible P@5 is 0.606 and 0.558. On the development
splits suitability reaches an nDCG@10 of 0.915 and 0.945.

The second set was added because the first one had become too familiar. Before the changes in version 0.3 suitability scored
0.706 on it, below BM25.

## Retrieval

Ranking is measured over the whole catalogue. Separately, 83.9% (first set) and 95.1% (second set) of the relevant datasets
in the test splits are brought back by the generated queries. What a query misses, ranking cannot repair.

## Understanding a title

A field counts as correct when it matches one of the labelled answers. If a title does not settle a field, it is not scored.

**In the repository** (`benchmark/interpretation.toml`), test split, 80 titles: field 95.0%, task 94.7%, data type 94.9%,
place 100%. These titles were made in the same effort as the rules, so the figures are generous.

**Outside titles.** Lists that other people published, labelled before the program read them. After each round the gaps it
showed were corrected, so every row is a first contact:

| Round | Titles | Field | Task | Data type |
| --- | --- | --- | --- | --- |
| [Project topics](https://www.dataklabs.com/final-year-projects-data-science-ai.html), first part | 60 | 83% | 80% | 75% |
| The same list, second part | 59 | 83% | 80% | 88% |
| [Nigerian project topics](https://peaciva.com/blog/machine-learning-project-topics/) | 38 | 100% | 95% | 94% |
| [Bay Path University capstones](https://www.baypath.edu/academics/graduate-programs/applied-data-science-ms/student-capstone-projects/) | 48 | 60% | 68% | 67% |
| [Duke University capstones](https://datascience.duke.edu/capstones/), final version | 38 | 84% | 83% | 78% |

Ordinary titles are read well. Playful ones such as "Who Comes Back?" are not, because they do not name their subject. The titles
belong to their authors, so only the figures are given here. With 38 titles one title is worth almost three points.

## Duplicates and metadata

- Duplicates: precision 1.0 and recall 0.94 on 40 labelled pairs. The known miss is the GTZAN music collection, which two
  libraries describe in completely different words.
- Share of catalogue records with: description 100%, data type 96%, citation 67%, task 33%, number of records 18%,
  columns 16%, licence 4%. The low figures belong to the source documentation. They are why evidence is shown
  separately from the score.

## Limits

1. **The labels are provisional.** They come from a single pass, made alongside the rules they test, and no independent person
   has checked them yet. Results may therefore favour subjects the lexicon knows. The row "without the lexicon" shows how
   much depends on it.
2. The intervals of BM25 and suitability overlap. 32 and 24 projects are too few to call the difference certain.
3. The corpus is one catalogue of well-known datasets. Ranking quality on live results from Kaggle or Data.gov is unknown.
4. Nothing here measures whether models trained on the recommended data perform well.

The most useful next step is an independent second labelling pass over `benchmark/judgments.toml`.

## Speed

Measured on a two-core Linux machine with Python 3.13. Network time is excluded.

| Step | Median |
| --- | --- |
| Interpret a title | 0.8 ms |
| Score 575 datasets | 195 ms |
| Merge duplicates in 150 results | 160 ms |
| Inspect 1,000 rows × 20 columns | 1.0 s |
| Inspect 100,000 rows × 20 columns (14 MB) | 2.7 s |
| Inspect 400,000 rows × 20 columns (56 MB) | 5.7 s |

The largest inspection used 755 MB of memory at its peak, against a limit of 2 GB. Inspections take longer than in version 0.2 because they now compare all columns.
