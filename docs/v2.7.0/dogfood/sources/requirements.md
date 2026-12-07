# Lumen Library — lending requirements (v1.3)

Fictional product, written for FTD qualification. Status: Approved by the Lumen product owner on 2026-11-20.

Lumen is a web application used at the front desk of a small public library. Librarians operate it on a
desktop screen (standard layout) and on a tablet at the returns shelf (compact layout). Members use the same
application to see their loans and reservations. Copies are identified by a barcode read with a scanner that
types the code followed by Enter.

## Roles

- **Librarian**: lends, receives returns, renews on behalf of a member, manages reservations, waives fines.
- **Member**: sees own loans, renews own loans, places and cancels own reservations.
- A member never sees another member's loans or reservations.

## Lending

- **LND-01** A librarian lends a copy by reading the member card and then the copy barcode. The loan is
  created only if the member is active and the copy is available.
- **LND-02** The standard loan period is 14 days. The due date is shown on the loan confirmation.
- **LND-03** A member may hold at most 5 active loans. A sixth loan is refused with the message
  "Loan limit reached (5)".
- **LND-04** A member with unpaid fines above EUR 10.00 cannot borrow. Exactly EUR 10.00 is still allowed.
- **LND-05** Reading an unknown barcode shows "Copy not found" and creates nothing.

## Returns

- **LND-06** Reading the barcode of a lent copy at the returns screen closes the loan, records the return
  date and time, and makes the copy available — unless the copy has a pending reservation (see RSV-03).
- **LND-07** A return after the due date creates a fine according to the fines schedule (attached PDF).
- **LND-08** Returning a copy that is not on loan shows "Copy is not on loan" and changes nothing.

## Renewals

- **LND-09** Renewal rules are defined in the loan rules table (attached image).
- **LND-10** A renewal extends the due date by the loan period counted from the renewal day.

## Reservations

- **RSV-01** A member may reserve a title when no copy is available. A title that has an available copy
  cannot be reserved.
- **RSV-02** Reservations are served in the order they were placed.
- **RSV-03** When a reserved title is returned, the copy is held for the first member in the queue and the
  member is notified. The hold lasts "a few days"; the exact number is still to be decided by the library
  board.
- **RSV-04** A member may cancel their own reservation at any time before collecting the copy.

## Notifications

- **NTF-01** Members are notified by e-mail when a held copy is ready and two days before a due date.
  E-mail is sent by the library's mail service; Lumen only queues the message.

## Non-functional

- **NFR-01** Two librarians may scan returns of different copies at the same time; each copy is processed
  exactly once even if its barcode is read twice within one second.
- **NFR-02** Every loan, return, renewal and fine waiver is recorded in an audit log with the librarian's id.
