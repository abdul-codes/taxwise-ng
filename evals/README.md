# Evals

`questions.yaml` (30 questions) is the tuning set. `holdout.yaml` (12) was written after
tuning began and is never used to tune: it shows whether a change generalises. Expected
sections come from reading the Act text, never from model answers.

```bash
uv run --env-file .env python -m evals.run_evals            # hit@8 only, no model calls
uv run --env-file .env python -m evals.run_evals --answers  # also citation validity
uv run --env-file .env python -m evals.run_evals --questions evals/holdout.yaml --out evals/holdout-results.md
```

## Search tuning, 2026-11-12

Corpus: Nigeria Tax Act 2025 (Gazette copy) and a local test copy of the Nigeria Tax
Administration Act 2025.

| | hit@8, tuning set | hit@8, held-out set | citation validity |
| --- | --- | --- | --- |
| Before: equal-weight RRF, every query term ORed | 67% (20/30) | 58% (7/12) | not measured |
| After | 93% (28/30) | 83% (10/12) | 97% |

What changed, in `core/retrieval/`:

1. **Common terms dropped from full-text search.** Postgres `ts_rank_cd` has no inverse
   document frequency, so "tax" and "pay", found in most chunks, ranked long generic sections
   first. Terms in more than 5% of chunks (and more than 10) are now left out of the query.
2. **Full text weighted 0.5 in RRF.** Vector search found the expected section in its top
   10 for nearly every question; full text mostly added noise.
3. **A small glossary** (`glossary.py`) for everyday words the Acts never use: crypto
   (digital or virtual assets), seize (distrain), medicines (pharmaceutical products).

Also fixed during this work: wrapped Part headings leaking into section titles, the First
Schedule's missing title, and kerned capitals in the Gazette text ("V AT", "TAXA TION").
Citations with a figure now need 3 words instead of 5, so band lines such as
"Next N2,200,000 at 15%" count.

Known misses: "How much income tax will I pay if I earn 5 million naira?" does not retrieve
the Fourth Schedule, "Do pharmacies charge VAT on medicines?" misses section 187, and the
held-out car-sale and furniture-sale questions miss sections 53 and 52.

## Sources update, 2026-11-30

Loaded the Nigeria Tax Administration Act (final copy dated 25 June 2025, not the Gazette
print) in place of the test copy, and the Nigeria Revenue Service (Establishment) Act
(Gazette). Added two revenue-body questions to the held-out set, giving 14. Results:
tuning set hit@8 93% (28/30), citation validity 95%; held-out hit@8 86% (12/14), citation
validity 97%. The Joint Revenue Board Act is not loaded: the only copy found is a scan whose
OCR text is too error-prone to quote.
