# Scoring

Versions: `suitability-1.2` and `hybrid-1.2`. Both are stored with each result, so an old score stays traceable.
The code is in `backend/datafindr/intelligence/`.

## Relevance

Relevance = 0.5 × concept coverage + 0.5 × (lexical match) ^ 0.6. The exponent lifts partial matches, because no
document repeats every word of a title.

**Concept coverage** is the weighted share of the project's concepts found in the documentation. Where a concept
appears matters: title 1.0, tags 0.85, columns 0.75, start of the description 0.7, further down 0.49. A synonym counts
0.92 of an exact term and a related term 0.5. If the main subject is missing, coverage is halved.

**Lexical match** is a BM25F-style score of the project's words, scaled to 0..1. Rare words count more; word
frequencies come from the bundled catalogue.

With the `semantic` extra and `DATAFINDR_EMBEDDING_MODEL` set, the result becomes 0.7 × the above + 0.3 × the
embedding similarity. This is off by default and is not part of the published benchmark numbers.

## Suitability

| Part | Weight | Based on |
| --- | --- | --- |
| Project relevance | 25% | The score above |
| Task compatibility | 20% | Declared tasks, target column and its type |
| Schema and data type | 15% | Data type, and typical inputs recognised by column name |
| Data quality | 15% | **Only** an inspected file |
| Size and sufficiency | 10% | Records against what you asked for or a stated assumption, and geography |
| Documentation | 5% | Description, columns, licence, citation, publisher, tags |
| Freshness | 5% | Half-life of 3 years for time-critical projects, otherwise 10 years with a floor of 0.4 |
| Access and licence | 5% | Direct download, sign-in or metadata only, and licence category |

**Missing evidence.** A part without evidence gets no score, and the remaining weights are rescaled to 100%. The
evidence percentage shows how much of the total weight is backed by facts.

**Relevance gate.** Below a relevance of 0.6 the total is scaled down in proportion. A tidy dataset about
something else is still about something else.

**Wrong type of data.** A table cannot replace recordings or pictures. If the data type does not fit, the total is
multiplied by 0.6 when you named the type and by 0.8 when it was assumed. Neighbouring types, such as a table and a
time series, are not affected.

**Your own priorities.** The weights above are the standard. Under **Priorities** on the results page they can be
changed for one search. Only the weighting changes: each part keeps its score and evidence, relevance stays the same, and
no source is asked again. Exports then use the chosen order.

**Order of results.** Sorting uses `rank_score`, which pulls a thinly documented dataset towards 0.5:

```
rank_score = (mean × evidence + 0.5 × (1 − evidence)) × gate × type factor
```

This is why a dataset with a slightly higher suitability can be listed below one with more evidence.

## Data quality

For an inspected file:

```
0.45 × share of filled cells + 0.25 × share of unique rows
+ 0.15 × share of columns with one consistent type + 0.15 × share of columns that carry information
```

Missing values reported by a source are shown but do not count as an inspection. If only part of a file was read,
the page says so and the evidence level is lower.

Marks such as "?" or "-" in place of a value count as missing. A number that may stand for "unknown", such as -999, is
pointed out but not counted, because only the publisher can confirm it.

## Relationships between columns

One scale from 0 to 1: Spearman's rank correlation for two numbers, Cramér's V with a correction for small samples for
two categories, and the correlation ratio on ranks for a mix. Whole numbers with few different values are compared both as
numbers and as categories, and the stronger result counts. Above 0.97 a column is reported as repeating another. These
values do not change any score.

## Size assumptions

Without a stated minimum, these record counts are treated as comfortable, on a logarithmic scale: tabular 10,000,
time series 2,000, text 20,000, image 10,000, audio 5,000, video 2,000, graph 5,000, geospatial 5,000, multimodal
10,000. They are working assumptions, not statistical guarantees, and the interface shows them as such.

## What the scores do not mean

- Suitability is not a prediction of model accuracy.
- The weights are design choices. They were not learned from user behaviour.
- A high quality score says the file is complete and consistent, not that its values are true or free of bias.

## Places

A place counts as covered only when it is named as a whole word, or through a listed alternative such as "Indian" for
India or "U.S." for the United States. Similar names do not match: Indiana is not India.

## Version history

| Version | Change |
| --- | --- |
| `suitability-1.2` | Relevance gate at 0.6; datasets with the wrong type of data are lowered; hidden gaps count as missing |
| `hybrid-1.2` | Words of the title count for half; more subjects, places and method names are recognised |
| `suitability-1.1` | Places match whole names only. Optional priorities |
| `hybrid-1.1` | Accents, Indic and other scripts are kept whole; "news" counts as a subject |
| `suitability-1.0`, `hybrid-1.0` | First version |
