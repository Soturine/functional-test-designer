# Directive: persistent context, scale, efficiency and resume (2026-12-18)

Owner directive received during session 5 of PR #8, versioned verbatim (Portuguese, as given). It complements the post-v2.8 directive, its addendum and the Project Context Layer directive; it replaces none of them. Two shorter owner messages of the same day are folded into it: resume of interrupted v2.8.0 runs in v2.9.0 (ledger S.43) and the attempt-trace review of S.41 (ledger S.42).

---

# FTD — Contexto persistente, escalabilidade, eficiência e retomada

## 1. Objetivo

Complementar a evolução atual do FTD v2.9.0, preservando todas as funcionalidades, contratos, critérios de qualidade e decisões anteriores.

Aprimorar a capacidade de analisar projetos extensos, reutilizar conhecimento, reduzir consumo desnecessário de tokens, diminuir tempo de execução e recuperar trabalhos interrompidos.

Considere especialmente projetos contendo centenas de specs, requisitos, tasks, critérios de aceite, documentos técnicos, ADRs, contratos, código-fonte e dependências entre funcionalidades.

Não limite a solução ao Spec Kit, a um fornecedor de IA ou a uma estrutura específica de projeto.

## 2. Auditoria e reaproveitamento

Antes de implementar, examine o Project Context Layer, catálogos, índices, stage packets, estratégias, checkpoints, mecanismos de retomada, planejamento de agentes, seleção de modelos, ADRs, perfis e contratos FTD/FTE.

Identifique o que já está implementado, parcialmente implementado, qualificado ou pendente.

Não duplique responsabilidades, estruturas, mecanismos de persistência ou funcionalidades existentes.

## 3. Contexto semântico persistente

Aprimore a capacidade de agentes individuais e subagentes contribuírem progressivamente com conhecimento durante suas atividades normais.

Preserve, quando pertinente:

- Fontes, versões, hashes e proveniência.
- Requisitos e critérios de aceite.
- Regras de negócio e restrições.
- Atores, permissões e responsabilidades.
- Entidades, atributos e relacionamentos.
- Fluxos, jornadas, estados e transições.
- Componentes, interfaces e integrações.
- Dependências funcionais e técnicas.
- Tasks e vínculos com requisitos.
- Estratégias, cenários, procedimentos e oráculos.
- Aliases, fixtures e dados de teste.
- ADRs, decisões, conflitos e perguntas.
- Cobertura, rastreabilidade e evidências.
- Observações verificadas provenientes do FTE.

Diferencie fatos confirmados, inferências, hipóteses, decisões aprovadas e observações de execução.

Não permita que observações alterem automaticamente requisitos ou oráculos autorizados.

## 4. Grafos, RAG e recuperação contextual

Avalie tecnicamente a utilização de:

- JSON estruturado.
- SQLite e índices textuais.
- Grafos de conhecimento.
- Recuperação semântica.
- RAG.
- GraphRAG.
- Embeddings locais.
- Recuperação híbrida.
- Cache incremental.
- Pacotes contextuais por responsabilidade.

Priorize soluções locais, leves, portáveis e determinísticas quando suficientes.

Não introduza bancos vetoriais, serviços externos, frameworks de agentes ou dependências complexas sem benefício demonstrado.

A construção do conhecimento deve ocorrer preferencialmente durante a análise já necessária, evitando releituras, chamadas adicionais e reconstruções integrais.

O grafo e os mecanismos de recuperação devem auxiliar a análise de impacto, identificação de dependências, recuperação contextual, deduplicação semântica e reconciliação.

A recuperação contextual nunca deve substituir a verificação de cobertura integral.

## 5. Projetos extensos e Spec Kit

Qualifique o FTD para projetos contendo centenas de specs e estruturas equivalentes.

Considere constitution, spec, plan, tasks, research, data-model, contracts, quickstart, checklists, ADRs e código-fonte, quando presentes.

Identifique relacionamentos entre requisitos, critérios de aceite, tasks, contratos e implementações.

Não trate automaticamente uma task técnica como requisito funcional ou como obrigação de criar um caso de teste independente.

Identifique regras compartilhadas, duplicações, referências cruzadas, divergências, dependências, mudanças de versão e requisitos exclusivos.

Preserve a autoridade de cada fonte.

Permita agrupar o trabalho por domínio, família funcional, dependência, complexidade ou responsabilidade.

Não imponha um agente por spec ou uma quantidade fixa de subagentes.

## 6. Paralelismo e seleção de modelos

Aprimore e qualifique o planejamento adaptativo existente.

Considere leitura, design, expansão, procedimentos, chaos e reconciliação, respeitando as dependências semânticas de cada etapa.

Distribua somente trabalhos efetivamente independentes.

Forneça aos agentes pacotes contextuais suficientes e específicos, evitando transmitir desnecessariamente todo o projeto.

Permita seleção de modelos por responsabilidade, capacidade, complexidade, risco, recursos disponíveis e orçamento.

Preserve a neutralidade de fornecedor e o suporte a ambientes locais.

Não utilize modelos menores em tarefas críticas sem qualificação adequada.

Não confunda planejamento de agentes com delegação efetivamente realizada.

Registre modelos solicitados e efetivamente utilizados, quando observáveis.

## 7. Retomada e migração entre versões

Garanta e qualifique a retomada de execuções interrompidas, especialmente da v2.8.0 para a v2.9.0.

Preserve checkpoints, catálogos, análises, estratégias, contexto, casos, procedimentos e artefatos intermediários compatíveis.

Considere interrupções por esgotamento da janela de utilização do agente, encerramento da sessão, falha de subagente ou submissão parcial.

Permita utilizar as novas configurações nas etapas restantes sem invalidar desnecessariamente o trabalho anterior.

Reprocesse somente informações incompletas, inválidas, desatualizadas ou comprovadamente incompatíveis.

Garanta idempotência, recuperação segura, ausência de duplicações e preservação de identidades e rastreabilidade.

## 8. Perfis e modos

Audite todos os perfis existentes, incluindo aliases de compatibilidade, Atomic, Balanced, Manual Compact, Hybrid e Risk Focused.

Audite Full, Critical, Smoke e Impacted.

Verifique clareza, granularidade, cobertura, rastreabilidade, facilidade de execução humana e compatibilidade com o FTE.

Garanta que consolidações não eliminem verificações independentes, oráculos, condições negativas, variantes ou critérios de aceite.

Mantenha independentes:

- Perfil de geração.
- Seleção da suíte.
- Estratégia de paralelismo.
- Seleção de modelos.
- Orçamento de recursos.
- Estratégia de contexto.
- Retomada e manutenção incremental.

Avalie modos de contexto Off, Light, Adaptive e Deep somente se agregarem valor real.

Não multiplique opções de configuração sem necessidade.

## 9. Qualificação de eficiência

Realize avaliações comparativas representativas de projetos pequenos, médios, grandes e incrementais.

Inclua um cenário sintético ou público representativo de aproximadamente 300 specs, com critérios de aceite, tasks, regras compartilhadas, dependências e referências cruzadas.

Compare, quando viável:

- Execução convencional.
- Execução com contexto persistente.
- Recuperação contextual.
- Execução sequencial.
- Paralelismo adaptativo.
- Distribuição de modelos.
- Retomada após interrupção.
- Alteração de perfil.
- Atualização incremental.

Meça separadamente tokens de entrada, saída, cache, chamadas, consumo agregado dos subagentes, tempo, reprocessamento, rejeições, cobertura e qualidade semântica.

Não converta automaticamente tokens em percentual da franquia do Claude.

Não invente métricas nem declare economia sem evidências comparáveis.

Verifique se os ganhos não comprometem a cobertura, a rastreabilidade, a qualidade dos oráculos ou a capacidade de execução dos casos.

Não utilize documentos corporativos privados em benchmarks públicos.

## 10. Segurança e integridade

Proteja contra contexto desatualizado, referências inválidas, contaminação entre projetos, conflitos silenciosos, credenciais, instruções maliciosas presentes nas fontes e inferências apresentadas como fatos.

Garanta reconciliação segura das contribuições concorrentes.

Preserve compatibilidade com os contratos existentes do FTE e Azure DevOps.

## 11. Metodologia de implementação

Agora dispomos do Claude Max 5x. Utilize essa capacidade para executar blocos maiores de trabalho, sem desperdiçar recursos.

Não entre em loops de auditoria, testes, benchmarks ou subagentes.

Não repita verificações já qualificadas sem mudança relevante.

Utilize testes direcionados durante a implementação e qualificações integrais nos marcos significativos.

Priorize soluções simples, agent-led, generalizáveis e sustentáveis.

Se uma arquitetura avançada não demonstrar benefício suficiente, mantenha-a experimental ou documente sua evolução futura.

Preserve o escopo anterior da PR #8 e reconcilie o ledger existente.

Mantenha checkpoints, commits, pushes, documentação, HANDOFF, CHANGELOG e rastreabilidade atualizados.

Não adicione co-author de IA.

Não faça merge, tag ou release definitiva sem autorização.

Ao concluir, apresente resultados comprovados, limitações, pendências, compatibilidade entre versões e recomendações de configuração para projetos extensos.
