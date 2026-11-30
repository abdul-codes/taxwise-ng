# API contract

All routes are under `/api`. Money and rates are JSON strings, so no precision is lost.
Errors use FastAPI's shape: `{"detail": "..."}`, or a list of field errors on 422.

## POST /api/ask

Request:

```json
{ "question": "I rent my flat in Lagos. Can I deduct my rent?" }
```

`question` is 3–500 characters after trimming.

### Streaming (default)

Response is `text/event-stream`. Events, in order:

| Event | Data | When |
|---|---|---|
| `token` | `{"text": "..."}` | Repeated. Answer text in order. The last tokens are the disclaimer. |
| `citations` | `{"citations": [Citation], "confidence": "high" \| "medium" \| "low"}` | Once, after the answer text |
| `done` | `{"query_id": 123}` | Once, last |
| `error` | `{"message": "..."}` | Instead of the remaining events, if something fails after streaming starts |

```text
Citation = {
  "act": "Nigeria Tax Act 2025",
  "section": "30",
  "quote": "exact text from the section",
  "section_key": "nta-2025-s30"
}
```

### Non-streaming: `POST /api/ask?stream=false`

```json
{
  "answer": "... General information, not professional tax advice.",
  "citations": [Citation],
  "confidence": "high",
  "query_id": 123
}
```

### Errors before streaming starts

| Status | Meaning |
|---|---|
| 422 | Invalid question |
| 429 | Over 20 questions this hour. Body `{"detail": "friendly message"}` and a `Retry-After` header in seconds. |
| 503 | The answer service is unavailable |

## GET /api/sources

```json
{
  "documents": [
    {
      "short_name": "nta-2025",
      "act_name": "Nigeria Tax Act 2025",
      "year": 2025,
      "effective_date": "2026-01-01",
      "source_version": "Gazette No. 117, 2025",
      "sections": [
        {
          "section_key": "nta-2025-s30",
          "section_number": "30",
          "section_title": "Eligible deductions",
          "part": "PART II",
          "chapter": "CHAPTER TWO"
        }
      ]
    }
  ]
}
```

`effective_date`, `section_title`, `part` and `chapter` may be `null`. Sections are in
document order.

## GET /api/sections/{section_key}

```json
{
  "section_key": "nta-2025-s30",
  "short_name": "nta-2025",
  "act_name": "Nigeria Tax Act 2025",
  "source_version": "Gazette No. 117, 2025",
  "section_number": "30",
  "section_title": "Eligible deductions",
  "part": "PART II",
  "chapter": "CHAPTER TWO",
  "page_start": 41,
  "page_end": 42,
  "content": "Full section text, pieces joined in order"
}
```

404 with `{"detail": "Section not found"}` for an unknown key.

## POST /api/calculate

Request (all money non-negative, as strings or numbers):

```json
{
  "annual_income": "6000000",
  "currency": "NGN",
  "usd_rate": null,
  "pension": "480000",
  "nhf": "0",
  "nhis": "0",
  "annual_rent": "1200000",
  "other_deductions": "0"
}
```

`usd_rate` is required when `currency` is `USD`, and must be absent or null for `NGN`. With
USD, every money field is in USD.

Response:

```json
{
  "gross_income_ngn": "6000000.00",
  "rent_relief": "240000.00",
  "total_deductions": "720000.00",
  "taxable_income": "5280000.00",
  "bands": [
    { "lower": "0.00", "upper": "800000.00", "rate": "0.00",
      "taxable_amount": "800000.00", "tax": "0.00" }
  ],
  "total_tax": "740400.00",
  "effective_rate": "0.123400",
  "monthly_tax": "61700.00",
  "rules_verified": false,
  "tax_year": 2026
}
```

`bands` always lists all six bands. The last has `upper: null`. `effective_rate` is a
fraction, not a percentage.

## GET /api/health

`{"status": "ok"}`
