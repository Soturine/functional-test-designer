<!-- Versioned copy of the owner's complementary directive for PR #8, "Project Context Layer" (2026-12-18). Body unchanged. Sanitization check: no credentials, personal data, local paths, e-mails, private project names or private files were found, so nothing was removed. It complements directive-post-v2.8-evolution.md and directive-post-v2.8-addendum-profiles.md and does not replace their scope; the ledger post-v2.8-maintenance-publication-hardening.md (S.35 onward) remains the canonical source of status. Everything it proposes is NOT_RUN until qualified. -->

# Evolução complementar — Project Context Layer

Continue todo o escopo anteriormente acordado da PR #8.

Investigue adicionalmente uma camada de contexto semântico
persistente, reutilizável e compartilhável entre FTD e FTE,
com possibilidade de integração futura com outras skills.

## 1. Objetivo

Permitir que agentes e subagentes preservem e reutilizem
o conhecimento adquirido durante a análise de um projeto,
evitando reaprender o mesmo domínio em cada execução.

A solução deve melhorar qualidade, consistência, cobertura,
rastreabilidade e eficiência de utilização.

## 2. Auditoria e reaproveitamento

Antes de implementar, analise os mecanismos existentes:

- strategy.py;
- stage_packet.py;
- catálogo e cache de fontes;
- reconciliação de leitura;
- índices de requisitos e referências;
- artefatos canônicos;
- checkpoints e retomada;
- ADR e análise de impacto;
- contrato de handoff para FTE.

Não crie mecanismos paralelos que dupliquem responsabilidades
já atendidas pela arquitetura existente.

## 3. Conhecimento persistente

Investigue como preservar, quando pertinente:

- requisitos e critérios de aceite;
- regras de negócio;
- atores, responsabilidades e permissões;
- entidades, atributos e relacionamentos;
- fluxos, estados e transições;
- restrições e comportamentos proibidos;
- componentes, interfaces e integrações;
- fixtures, aliases e dados de teste;
- dependências entre funcionalidades;
- decisões e ADRs;
- conflitos, dúvidas e lacunas;
- cobertura, oráculos e casos de teste;
- evidências e observações de execução.

O conhecimento deve possuir proveniência, versão,
identidade, escopo, validade e autoridade.

Diferencie fatos confirmados, inferências, hipóteses,
decisões aprovadas e observações produzidas pelo FTE.

## 4. Arquitetura e alternativas

Avalie comparativamente:

- memória estruturada em JSON;
- SQLite e índices textuais;
- recuperação híbrida;
- RAG semântico;
- grafos de conhecimento;
- GraphRAG;
- embeddings locais;
- cache incremental;
- pacotes de contexto por responsabilidade.

Não assuma que RAG, embeddings ou um banco de grafos
sejam obrigatórios.

Prefira a alternativa mínima que demonstre benefício.

Não introduza serviços externos, dependências pesadas,
APIs pagas ou infraestrutura obrigatória sem justificativa.

Preserve o funcionamento offline, agent-led e provider-neutral.

## 5. Agentes e paralelização

Permita que agentes individuais ou subagentes especializados
contribuam para o contexto compartilhado.

Considere:

- contribuição incremental;
- isolamento de responsabilidades;
- reconciliação centralizada;
- conflitos entre contribuições;
- controle de concorrência;
- prevenção de sobrescrita;
- prevenção de trabalho duplicado;
- retomada segura;
- invalidação seletiva.

Não force múltiplos agentes para projetos pequenos.

Não envie todo o conhecimento do projeto para todos os agentes.

## 6. Eficiência obrigatória

A produção de conhecimento contextual deve ocorrer, sempre
que possível, durante as análises que já seriam realizadas.

Evite criar etapas adicionais que:

- releiam integralmente as mesmas fontes;
- repitam interpretações semânticas;
- reconstruam grafos desnecessariamente;
- reenviem contextos completos;
- aumentem chamadas ao modelo sem benefício demonstrado.

Diferencie operações determinísticas locais de operações
que exigem raciocínio semântico do agente.

Avalie a possibilidade de modos desativado, leve, adaptativo
e aprofundado, sem introduzir configurações desnecessárias.

Esses modos devem ser independentes dos perfis de geração
e execução de Test Cases.

## 7. Integração FTD e FTE

Investigue um contrato versionado de contexto compartilhável.

O FTD deve poder fornecer conhecimento autorizado ao FTE
sem obrigá-lo a reinterpretar integralmente o projeto.

O FTE poderá contribuir com observações verificadas,
resultados, evidências e impedimentos de execução.

Entretanto, observações de execução não podem alterar
automaticamente requisitos, regras ou oráculos aprovados.

Preserve a independência das duas skills e a retrocompatibilidade
do contrato ftd-execution-handoff/1.

Não torne uma skill dependente da instalação da outra.

## 8. Segurança e integridade contextual

Proteja contra:

- conhecimento desatualizado;
- contaminação entre projetos;
- mistura de versões incompatíveis;
- referências sem evidências;
- conflitos silenciosamente descartados;
- fatos inventados;
- instruções maliciosas presentes nas fontes;
- exposição de credenciais e informações privadas;
- persistência de conteúdo sensível desnecessário.

Resultados de recuperação não substituem a verificação
da cobertura integral das obrigações aplicáveis.

## 9. Qualificação comparativa

Compare a abordagem atual com as alternativas propostas
em cenários pequenos, médios, grandes e incrementais.

Meça, quando possível:

- tokens de entrada e saída;
- número de chamadas ao modelo;
- tempo de execução;
- consumo agregado dos subagentes;
- custo de construção inicial do contexto;
- custo de manutenção;
- reaproveitamento entre execuções;
- cobertura funcional;
- qualidade semântica;
- precisão da recuperação;
- conflitos e conhecimento desatualizado;
- interoperabilidade com FTE.

Inclua controles positivos, negativos, adversariais
e fontes parcialmente modificadas.

Não declare economia sem dados comparáveis.

Uma alternativa que aumente substancialmente o custo
sem melhorar a qualidade ou o reaproveitamento deve
ser rejeitada ou mantida como experimental.

## 10. Continuidade e governança

Registre esta proposta no ledger e reconcilie-a com
as seções O, P, Q, R e T.

Não abandone nem substitua o escopo anterior da PR #8.

Implemente melhorias incrementais comprovadamente úteis.
Caso a arquitetura mais ampla exija uma evolução posterior,
documente os contratos, evidências e roadmap correspondente.

Mantenha checkpoints, commits, pushes e HANDOFF.md atualizado,
sem co-author de IA.

Não faça merge, tag ou release definitiva sem aprovação final.
