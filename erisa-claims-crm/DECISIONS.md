# Decisions, assumptions, and what the data actually looked like

## What I found in the sample data

The four files in `data/` are fictional, but they are dirty in realistic ways.
Every problem below is handled in code (`backend/app/normalize.py` and
`backend/app/services.py`) and surfaced in the import report — nothing is
silently dropped. Importing the sample produces: **63 claims** from 65 rows,
**13 payments** from 16 rows, **135 activities** from 135 rows, 8 accounts.

### 1. The same claim arrives more than once (the "latest version wins" rule)

- `437517A` and `437517a` (H07) are the same claim — same patient, same
  amounts — differing only in the case of the claim number. The older version
  (created 2026-09-24, status *In Review*) and the newer one (created
  2026-09-28, status *Denied - Final*) disagree on status. The newer version
  wins, so the claim lands as **Denied - Final**.
- `  001895285` and `1895285` (H02) are the same claim with leading
  whitespace and leading zeros. The newer version (created 2026-07-14) wins:
  expected amount **$6,588.13** (not the older $5,338.13), status **Appealed**
  (not *New*). Its $900 payment (filed under `0001895285`) attaches to it.
- **Decision:** a claim is identified by **(hospital, normalised claim
  number)**. Normalisation strips whitespace, upper-cases letters, and drops
  leading zeros from purely numeric numbers. Within one file and against the
  database, the row with the latest hospital `created_at` wins; on a tie the
  later row in the file wins. Superseded versions are listed in the import
  report.

### 2. The same claim number at different hospitals is not the same claim

`7837256` appears at H01 and H04 — different patients, different payers,
different amounts. **Decision:** claim numbers are only unique per hospital,
so the key is always (account, claim number). The payment filed under
H02/`7837256` matches no claim at H02 (see #5).

### 3. Duplicate payments

`PMT-243161` ($2,780.55, H04/`7837256`) appears **three times**, byte-identical.
**Decision:** a payment is identified by **(claim, normalised reference)** —
references are upper-cased and stripped (`" pmt-243161"` is `PMT-243161`) — so
it is recorded once and the other two rows are reported as duplicates. A
payment is never counted twice in the dashboard.

### 4. Money and dates come in several formats

- Amounts appear as `11409.01`, `$27,118.42` and `$3,200.00` (5 claims, 1
  payment). **Decision:** strip `$` and `,`, parse as decimal.
- Dates appear as `2026-08-24` and `07/21/2026` across `date_of_service`,
  `denial_date`, `denial_received_date`, `next_follow_up`, and payment /
  activity dates. **Decision:** accept both ISO and MM/DD/YYYY (plus ISO
  datetimes for `created_at`).

### 5. A payment with no claim

`PMT-243142`, $1,500.00, for H02/`7837256` — there is no such claim (the
`7837256` claims live at H01 and H04). **Decision:** the payment is **not**
attached to anything and not counted in the dashboard. It is listed in the
import report so an analyst can fix the claim number or import the claim.
Attaching it to the wrong hospital's claim would be worse than losing it.

### 6. Payer names are inconsistent, sometimes blank

`Pioneer Mutual Health  ` (trailing spaces), `BLUEBONNET EMPLOYEE HEALTH`,
`SUMMIT BENEFITS GROUP`, and two claims with a blank payer. **Decision:**
collapse whitespace and title-case, so all variants group together in the
dashboard; a blank payer becomes **"Unknown payer"** rather than disappearing
from the by-payer breakdown. Note the by-payer total for "Unknown payer"
($11,925.41 in the sample) is a data-quality signal, not a real payer.

### 7. Placeholder dates that would invent deadlines

- `8074056`: `denial_received_date` is `01/01/1900`.
- `4582760`: `denial_received_date` is `1999-01-01`.
- `9526367`: `denial_received_date` is blank.

Treating 1900-01-01 as real would compute an appeal deadline of 1900-06-30.
**Decision:** any date before the year 2000 is treated as a missing date.
These claims have **no computable appeal deadline** and sort after all
deadline-bearing claims in the queue, flagged "No deadline on file". The
import report calls them out.

### 8. The file's status disagrees with the money

- `3550469` says **Paid** but has **no payments at all**.
- `7657979` says **Appealed** but has been paid in full ($45,194.37 received
  against $45,194.37 expected).
- `4275786` says **Denied - Final** but received a $2,150 payment.

**Decision:** never auto-change a claim's status from payments. The status
is the hospital's word; the money is the payments table. The dashboard counts
only money that arrived, so the "Paid"-with-$0 claim contributes $0 and the
fully-paid "Appealed" claim contributes its $45,194.37. An analyst can fix
the statuses in the app; the mismatch is worth a conversation with the
hospital, not a silent rewrite.

### 9. Call notes that are not calls

16 rows typed `Call` have notes starting "Emailed hospital billing office…".
**Decision:** import them exactly as filed. The note text is the record of
what happened; reclassifying rows would rewrite history. (If this pattern
keeps appearing, the fix belongs in the hospital's export, not in the import.)

### 10. Dates that do not make sense

- `date_of_service` is *after* `denial_date` on 3 claims (5918666, 4192503,
  3292609). Imported as-is and noted here; the app does not invent a
  correction.
- 8 claims have no `next_follow_up`; most follow-up dates in the file are
  already past as of 2026-12-20 — the sample is a snapshot, not a live feed.

### 11. Duplicate patient references

`PT-20261` and `PT-40098` each appear twice — both times on the resend pairs
in #1, so they are consistent with re-sent claims, not with two patients
sharing a reference. No action taken.

## Assumptions

- **Appeal deadline** = `denial_received_date` + 180 days. The 180 days run
  from when the denial letter *arrived*, per the challenge brief — not from
  the denial date.
- **Work queue order:** appeal deadline soonest first (already-passed
  deadlines at the very top), then money still owed, largest first. Claims
  with no computable deadline sort after all deadline-bearing claims.
- **Money still owed** = expected amount − payments received, floored at $0.
  An overpayment is not a negative debt.
- **Closed statuses** are `Paid` and `Denied - Final`. Reopening either one
  requires a reason, recorded in the status history. Moving between open
  statuses needs no reason.
- **Import vs. analyst status:** a hospital resend updates a claim's
  descriptive fields, but it does **not** overwrite a status an analyst
  changed *after* that hospital version was created — the analyst's change
  stands and the import report says so. (If the hospital version is newer
  than the analyst's change, the hospital's status wins.)
- **Activities:** imported rows keep the author name printed in the file
  ("K. Nguyen"); rows logged in the app are attributed to the signed-in
  analyst. Imported activities dedupe on the full row, so re-importing a
  file never double-logs work.
- **AI:** the summary and narrative prompts are built only from data already
  on the page, and the model is told to use only the facts given. If no
  model server is configured or reachable, the endpoints answer 503 with a
  plain-language explanation and the UI shows it — nothing is fabricated.
- **Auth:** demo accounts exist so the app runs with no setup. Passwords are
  hashed (PBKDF2-HMAC-SHA256, per-user salt); sessions are JWTs (8 hours).
  This is a take-home project, not production auth — see "with more time".

## What I would do with more time

- **Per-analyst queues and assignment** — right now the queue is shared; a
  real team would assign claims and filter "my queue".
- **Pagination and server-side search** on the claim list (fine at 63 claims,
  not at 60,000).
- **Deadline alerts** — a daily digest of deadlines inside 7 days, and an
  explicit "deadline passed, appeal still possible?" state, since a passed
  deadline currently just sits at the top of the queue.
- **Appeal letters** — generate the appeal letter from the claim + denial
  reason as a draft for the analyst to review.
- **Status/payment reconciliation report** — surface the #8 mismatches
  (Paid-with-no-payments, fully-paid-but-Appealed) as a standing report
  instead of a note in this file.
- **Production auth** — real accounts, password reset, per-user roles, and
  an audit log export. Rotate `SECRET_KEY` out of any committed config.
- **Postgres option** — the SQLAlchemy layer already supports it via
  `DATABASE_URL`; add migrations (Alembic) before any schema change.
- **E2E browser tests** — the backend has 29 pytest tests; the React app is
  currently verified by build + API-level tests only.
- **Observability** — structured request logging and an import-history page
  (who imported what, when), so a bad file can be traced and rolled back.
