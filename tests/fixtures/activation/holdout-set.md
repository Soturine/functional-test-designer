You are a coding agent that can invoke exactly one installed skill per user request, or none. Below is the list of installed skills (name: description), exactly as the host shows them. For each of the 12 user requests, choose the ONE skill you would invoke, or `none` if no skill fits better than working directly. Judge only from the descriptions. Do not explain each choice.

Answer with exactly 12 lines in the form `<number>: <skill-name or none>` and nothing else.

## Installed skills

{{SKILLS}}

## User requests

1. Tenho o documento de regras de negócio do módulo de faturamento; quais testes funcionais devo fazer?
2. Can you turn these Jira acceptance criteria into QA scenarios our testers can follow?
3. Faça a cobertura de testes do requisito RF-12 até RF-20 do arquivo requisitos.xlsx.
4. We changed the discount rule last week (see decision-log.md). Which of our test cases need to change?
5. Elabore casos de teste manuais para o app de agendamento, incluindo erros do usuário e falta de conexão.
6. Check whether our existing regression test cases really cover the approval rules in the spec.
7. Write BDD Gherkin feature files and step definitions for Cucumber automation of the login flow.
8. Generate synthetic test data (CSV with 500 customers) for the staging database.
9. Escreva os critérios de aceite para esta história de usuário.
10. Which of our automated tests are flaky? Analyze the last CI runs.
11. Publique no Azure DevOps os casos de teste que geramos ontem.
12. Load test the checkout API with 1000 concurrent users.
