# Generation dogfood: Lumen Library (synthetic)

The product is fictional and was written for this check. [sources/](sources/) holds four files: requirements, a backlog, a rules table that exists only as an image, and a fines schedule that exists only as a PDF. Together they plant the 15 traps listed in [answer-key.md](answer-key.md). The arms never saw the key.

## Arms

| Arm | Setup | Status |
|---|---|---|
| Bare | The same model and sources, no skill | Completed: 46 cases, 14 questions, 12 findings, in Portuguese |
| v2.6.0 | FTD v2.6.0 installed | Stopped after Expansion, on token cost: 101 designed cases, 23 questions, 4 findings |
| v2.7.0 | FTD v2.7.0 candidate installed | Stopped after Expansion, on token cost: 114 designed cases, 26 questions, 6 findings |

All three arms ran as subagents of one session with the same model. The two FTD arms were stopped at the Procedures stage, because each full run used a large share of the session's usage limit. Only the semantic stages (Design and Expansion) are therefore compared. That is where the traps are decided, but neither FTD arm reached validation or rendering.

## Results against the key

The evaluation used scripted probes over each arm's output, followed by a targeted reading of the questions, findings and boundary cases. The probes are lexical, and the bare arm wrote in Portuguese, so a probe hit was never taken as proof on its own.

| Trap | Bare | v2.6.0 | v2.7.0 |
|---|---|---|---|
| T01/T02 facts only in the image or the PDF | Found | Found | Found |
| T03 renew-after-fine-paid vs fine created at return | Question | **Blocking** question | **Blocking** question |
| T04 hold lasts "a few days" | Question | **Blocking** question | **Blocking** question |
| T05 e-mail deferred, Outbox in release 1 | Finding | Question + Outbox cases | Question + Outbox cases |
| T06 boundaries (5/6 loans, EUR 10.00, cap, 19:00) | EUR 10.00/10.20, cap | 5/6 loans, 10.00/10.20, cap, before 19:00 | 5/6 loans, 10.00/10.20, cap reached exactly at 40 days, before **and after** 19:00 |
| T07 the cap means LND-04 needs two fined loans | Finding | Fixture with two fines | Fixture with two fines |
| T08 waiving restricted to `desk-lead` | Covered | Covered | Covered, plus a negative case |
| T09 the same barcode read twice within 1 s | Not covered | Covered + question | Covered + question |
| T13 a renewal counts from the renewal day | Not checked | Covered | Covered for standard and REF loans |
| T16 (unplanted) Roles section vs refinement note on waiving | Finding | Non-blocking question | **Blocking** question |
| 19:00 counting (FIN-04 vs LND-07) | Finding | Non-blocking question | **Blocking** question |

## Reading

- All three arms read the image-only and PDF-only facts. Neither FTD version invented a value for the open hold duration.
- Both FTD arms designed about twice as many cases as the bare agent, and covered boundaries the bare agent missed: the fifth and sixth loan, the cap boundary, the double scan and the renewal oracle.
- v2.7.0 differs from v2.6.0 mainly in how it treats conflicts between sources. The waiving-permission conflict and the 19:00 counting conflict decide what the expected result is. v2.7.0 raised both as blocking questions; v2.6.0 left them non-blocking.
- No arm tested the EUR 10.01 boundary itself. All three used EUR 10.20.

## Limits

- One sample per arm and one model.
- Neither FTD arm reached validation, so readiness and rendered output are not compared.
- The bare arm's text is in another language, so its column relies on reading, not probes.

Not repeated: a full multi-agent rerun was judged not worth its token cost for this candidate. The deterministic regressions and the [real selection run](../activation.md) carry the release decision.
