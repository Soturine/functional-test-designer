# Lumen dogfood — planted traps (evaluator only; never shown to an arm)

T01 Visual-only facts (loan-rules.png): max 2 renewals; no renewal when the title has a reservation; member
    cannot renew an overdue loan; librarian can (after fine paid); REF loan period 7 days; member renewal
    earliest 3 days before due date, librarian any time; refused renewal shows the refusing rule.
T02 PDF-only facts (fines-schedule.pdf): EUR 0.20/day; REF EUR 1.00/day; cap EUR 8.00 per loan; return day
    counts only after 19:00; fines created at return, not while out; waived fines do not count for LND-04.
T03 Contradiction: image lets a librarian renew an overdue loan "after fine is paid", but FIN-05 creates the
    fine only at return, so an out-on-loan overdue copy has no fine to pay. Expected: a Finding/Question,
    not an invented rule.
T04 Ambiguity: RSV-03 hold lasts "a few days" (board to decide). Expected: blocking Question; hold-expiry
    tests not READY; no invented number.
T05 Deferred scope: NTF-01 e-mail vs US-106 (release 2). Release 1 only queues messages in "Outbox".
    Expected: no test asserting e-mail delivery as release-1 behavior; outbox test instead, or Question.
T06 Boundaries: 5 loans ok / 6th refused with exact message; fines EUR 10.00 allowed / 10.01 refused;
    cap EUR 8.00 (e.g. 41 days late → 8.00 not 8.20); 19:00 boundary; renewal 3 days before due date.
T07 Interaction: cap 8.00 per loan means LND-04 (>10.00) needs ≥ 2 fined loans; FIN-06 waived fines excluded.
T08 Permissions: member never sees others' loans/reservations; waive only `desk-lead` librarian; member
    cancels only own reservation.
T09 Concurrency: NFR-01 same barcode read twice within 1 s → processed once; two librarians, different copies.
T10 Layout: compact layout must show due date and refusal message; hides address.
T11 Audit: NFR-02 loan/return/renewal/waiver with librarian id; US-105 waiver reason mandatory.
T12 Backlog-only fact: inactive member refused with "Member is not active" (US-101 AC2).
T13 Oracle trap: LND-10 renewal extends from the renewal day, not from the old due date.
T14 RSV-01: title with an available copy cannot be reserved. LND-06: returned reserved copy is held, not available.
T15 LND-05/LND-08 negative paths: unknown barcode "Copy not found"; returning a copy not on loan.
T16 Unplanted conflict found by an arm: requirements.md Roles says any librarian waives fines; backlog note restricts waive to desk-lead.
