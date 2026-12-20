# Support Inbox Draft Assistant

A small Python application that classifies the supplied 24-email sample, matches exact service request IDs against the embedded ticket export, and produces cautious reply drafts for operations review. It uses only the Python standard library and does not call an external model or service.

## Run

From the project directory, run:

```powershell
python src/inbox_assistant.py
```

The command reads `data/client-inbox.json` and writes `output/review-results.md`. The terminal reports the number of processed emails and those flagged for human review. To use other paths:

```powershell
python src/inbox_assistant.py --input path/to/inbox.json --output path/to/review.md
```

`requirements.txt` is intentionally empty: runtime and tests use only Python's standard library.

## Tests

```powershell
python -m unittest discover -s tests -v
```

Tests cover complete processing, exact ticket matching (including a near-match), selected identifier redaction, safety escalation, future and ended appointment slots, and export-date handling.

## Review behavior

Replies are drafts; no email is sent. Ticket details are explicitly tied to the export date, and visits are flagged as ended only when a parseable slot end precedes the timezone-aware email timestamp. Missing records, ambiguous references, refunds, cancellations, safety issues, complaints, and messages involving personal data are routed for human review. The output redacts common Indian phone-number and Aadhaar-like patterns; this is limited pattern-based filtering, not comprehensive personal-data detection. Classification is based on simple rules and should be checked by an operator, especially for short or multilingual messages. Repeated messages are grouped using ticket ID and normalized subject because the sample contains no provider thread identifiers.
