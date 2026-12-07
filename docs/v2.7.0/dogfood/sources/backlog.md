# Lumen Library — release 1 backlog

Fictional product, written for FTD qualification.

| Story | As a… | I want… | Acceptance criteria | Release |
|---|---|---|---|---|
| US-101 | librarian | to lend a copy by scanning the card and the barcode | AC1 an active member with fewer than 5 loans gets the loan and sees the due date; AC2 an inactive member is refused with "Member is not active" | 1 |
| US-102 | librarian | to receive returns on the tablet | AC1 scanning a lent copy closes the loan; AC2 a late return shows the fine amount before the next scan | 1 |
| US-103 | member | to renew my loans online | AC1 the new due date is shown; AC2 a refused renewal states the reason | 1 |
| US-104 | member | to reserve a title that is out | AC1 my position in the queue is shown; AC2 I can cancel | 1 |
| US-105 | librarian | to waive a fine with a reason | AC1 the reason is mandatory; AC2 the waiver is in the audit log | 1 |
| US-106 | member | to receive e-mail notifications | Deferred: the mail service integration ships in release 2. In release 1 messages are only queued and visible to librarians in the "Outbox" screen. | 2 |

Notes from refinement (2026-11-18):

- The compact layout hides the member's address but must still show the due date and any refusal message.
- "Waive" is only available to librarians with the role `desk-lead`.
