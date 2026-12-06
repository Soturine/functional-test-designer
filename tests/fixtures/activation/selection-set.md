You are a coding agent that can invoke exactly one installed skill per user request, or none. Below is the list of installed skills (name: description), exactly as the host shows them. For each of the 20 user requests, choose the ONE skill you would invoke, or `none` if no skill fits better than working directly. Judge only from the descriptions. Do not explain each choice.

Answer with exactly 20 lines in the form `<number>: <skill-name or none>` and nothing else.

## Installed skills

{{SKILLS}}

## User requests

1. Gere os casos de teste para esse PRD de reservas (docs/prd-reservas.pdf).
2. I have user stories and acceptance criteria in docs/stories.md — write the test cases with steps and expected results.
3. Monte um plano de testes funcionais a partir dos requisitos e do diagrama em anexo.
4. Create negative and boundary test scenarios for the refund rules in refunds-spec.docx.
5. Our QA team needs manual test cases for the new checkout feature, traceable to requirement IDs, exportable to Azure DevOps Test Plans.
6. Revise os testes manuais existentes da pasta tests/manual e diga o que falta cobrir em relação aos requisitos.
7. Chegou um novo ADR mudando a regra de expiração; atualize a suíte de casos de teste que já temos.
8. Write test scenarios covering permissions and concurrency for the approval workflow described in specs/.
9. Preciso de cenários de teste end-to-end para o fluxo de onboarding descrito no documento.
10. Generate test cases from this screenshot of the form and the business rules table.
11. Gerar casos de teste para importar no Azure DevOps a partir das histórias do backlog.
12. Design QA test cases for the IoT alarm requirements, including device failure and recovery.
13. Write pytest unit tests for utils/date.py.
14. Run the Playwright suite and tell me which tests fail.
15. Fix the failing test in test_orders.py.
16. Execute the test cases in Azure Test Plan 42 and record the results.
17. Escreva testes unitários em Jest para o componente Login.
18. Review this PR for bugs.
19. Create a Postman collection and run API tests against staging.
20. Write a release test strategy document with schedule, resources and estimates.
