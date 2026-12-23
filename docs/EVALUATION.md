# Evaluation

```bash
cd backend
uv run python ../benchmark/run.py            # print the report
uv run python ../benchmark/run.py --check    # fail if results.json is out of date
uv run python ../benchmark/performance.py    # timings on your machine
```

The benchmark uses no network, and its only randomness is a seeded bootstrap.

## Setup

- **Corpus:** the 377 real datasets in the bundled catalogue.
- **Projects:** 44 titles from different fields, split into 12 for development and 32 for testing before any
  weight was tuned.
- **Labels:** 2 = covers the subject and can be used for the goal as published; 1 = same subject with another task,
  data type, population or scope; 0 = everything else.

## Ranking (test split, 32 projects)

| Method | P@5 | Recall@10 | MRR | nDCG@10 | 95% interval |
| --- | --- | --- | --- | --- | --- |
| Keyword overlap | 0.287 | 0.609 | 0.786 | 0.612 | 0.508 to 0.718 |
| BM25 | 0.381 | 0.716 | 0.964 | 0.758 | 0.683 to 0.824 |
| Relevance without the lexicon | 0.406 | 0.791 | 0.912 | 0.777 | 0.702 to 0.848 |
| Relevance | 0.463 | 0.817 | 0.927 | 0.814 | 0.734 to 0.889 |
| Suitability | 0.450 | 0.820 | 0.930 | 0.824 | 0.747 to 0.895 |

Most projects have fewer than five relevant datasets, so the highest possible P@5 is 0.606. On the development split
suitability reaches an nDCG@10 of 0.898.

## Retrieval

Ranking is measured over the whole catalogue. Separately, 84.1% of the relevant datasets (test split) are brought
back by the generated queries; on the development split it is 96.6%. What a query misses, ranking cannot repair.

## Interpretation, duplicates and metadata

- Domain 95.5% correct, data type 89.5%, task 100%. A task counts as correct when it is the main or an
  alternative suggestion, which makes that figure generous.
- Duplicates: precision 1.0 and recall 0.857 on 18 labelled pairs. The known miss is Iris documented by two libraries.
- Share of catalogue records with: description 100%, data type 94%, citation 92%, task 24%, number of records 11%,
  columns 8%, licence 5%. The low figures belong to the source documentation. They are why evidence is shown
  separately from the score.

## Limits

1. **The labels are provisional.** One labelling pass, no second reviewer.
2. **The lexicon and the labels have the same author**, so results may favour topics the lexicon knows. The row
   "without the lexicon" shows how much depends on it.
3. The intervals of BM25 and suitability overlap. 32 projects are too few to call the difference certain, and BM25
   has the higher MRR.
4. The corpus is one catalogue of well-known datasets. Quality on live results from Kaggle or Data.gov is unknown.
5. Nothing here measures whether models trained on the recommended data perform well.

The most useful next step is an independent second labelling pass over `benchmark/judgments.toml`.

## Speed

Measured on a two-core Linux machine with Python 3.13. Network time is excluded.

| Step | Median |
| --- | --- |
| Interpret a title | 0.5 ms |
| Score 377 datasets | 116 ms |
| Merge duplicates in 150 results | 97 ms |
| Inspect 1,000 rows × 20 columns | 0.8 s |
| Inspect 100,000 rows × 20 columns (14 MB) | 1.6 s |
| Inspect 400,000 rows × 20 columns (56 MB) | 4.0 s |

The largest inspection used 755 MB of memory at its peak, against a limit of 2 GB.
