# Release notes: Functional Test Designer v2.8.0

[English](#english) · [Português (Brasil)](#português-brasil)

## English

**Adaptive design and maintenance: ADR rounds that cannot silently lose coverage, complete effective-suite publication with read-back, and procedure checks that catch contradictions as well as missing words.**

These are unchanged: the eight gates, the 17 expansion dimensions, every command, the public schema (`2.2`) and the frozen v2.4.2 regression baseline. Work written by v2.7.0 verifies, renders and exports unchanged. Every new field is optional, and default publications are byte-identical. The one intended rendering change is the pt-BR "Pontos de cobertura" label, under a named firewall allowance.

### Highlights

- **Coverage cannot disappear quietly.** An ADR round that leaves a coverage point without an active witness is refused, unless an approved decision removes the rule or a Question names it. A case that only traces a requirement is not its witness. A withdrawn claim can be restored. A kept case that still states a value the decision changed is refused, unless `keeps_literals` says why the value still holds.
- **E2E journeys are reviewed, not just listed.** A changed component forces its journeys into the round, and keeping one unchanged needs `stage_reviews` for each changed stage.
- **Publish the whole effective suite and read it back.** `--adr <id> --selection effective` publishes every active case at its current definition. `--layout root-only` creates no suites. `--verify` reads back every managed field and the expected membership. It reports `MISMATCH` or `INCOMPLETE` where it used to be silent, and it flags stale FTD tags and duplicate keys. Writes go through the write journal, so a lost response is adopted, not repeated.
- **Writes stay inside the run's root.** Every command derives the root from where the run is. A link that leads out is refused before any write, and outputs are written atomically.
- **Procedures.** Optional `restoration`, `claim_steps` and `oracle_alignment`. A step that states its oracle negated is refused. Differently worded coverage can be credited with `coverage_alignment`, surfaced for the reviewer. Negation is read in the run's language. `submit --check` validates a batch and records nothing.
- **Understandable in Azure.** Opt-in `--case-context` and `--question-details` add the priority rationale, what is missing before execution, the Findings, the source evidence and the open Questions to the description.

### Qualification

Release candidate `f7474ea`, Windows 10, Python 3.12.6, exit codes captured from each command:

- `unittest discover -s tests`: **787 OK** with pypdf, and **787 OK** with pypdf absent (4 skipped).
- Six domain packs: **6/6 PASS**. The v2.4.2 firewall (with its one named allowance) and the v2.6.0 baseline pass.
- CI on Ubuntu and Windows (Python 3.12): pass.
- Independent final review of PR #7 (reviewed head `aed2c6c`): **approved with limitations**, recorded in the ledger.

### Upgrade

Nothing has to be migrated. See [the migration guide](../migrations/v2.8.0.md). New ADR rounds are stricter, and finalized rounds are not re-validated. A tool that parsed the English "Coverage points" label in pt-BR Markdown must accept "Pontos de cobertura".

### Known limits

- The semantic heuristics are signals, not proofs. They can miss contradictions involving scope, reordered clauses, paraphrases or changed literals, and shared words alone can support an incorrect alignment. The agent's review stays the semantic authority.
- Structural coverage controls still need source-based review of the actual action and assertion. An ADR decision-level coverage group can hold several claims.
- Direct Python callers must pass a run path already resolved by `pipeline.resolve_run`. Root isolation is a local artifact-layout contract, not containment against arbitrary linked descendants or concurrent untrusted writers.
- Read-back permits additional unrelated memberships, by the non-destructive contract.
- Real Azure, macOS and Python versions other than 3.12 are outside the evidence.
- Deferred: fixture availability (DF-07, needs a decision with FTE), localized Azure headings, a published suite-level Question/Finding register and published Question history (DF-24), resumable review (DF-12/20), and the API sidecar and tool exports (FTD-API-04/06).

Details, the audit, the dogfood with a holdout and the independent final review (approved with limitations): [docs/v2.8.0/ledger.md](ledger.md).

## Português (Brasil)

**Design e manutenção adaptativos: rodadas de ADR que não perdem cobertura em silêncio, publicação completa da suíte efetiva com leitura de volta e verificações de procedimento que pegam contradições, e não só palavras ausentes.**

Continuam iguais: os oito gates, as 17 dimensões de expansão, todos os comandos, o schema público (`2.2`) e a baseline de regressão congelada da v2.4.2. O que foi gerado pela v2.7.0 continua verificando, renderizando e exportando sem mudança. Todo campo novo é opcional, e as publicações padrão são idênticas byte a byte. A única mudança de renderização intencional é o rótulo "Pontos de cobertura" em pt-BR, sob uma exceção nomeada do firewall.

### Destaques

- **A cobertura não some em silêncio.** Uma rodada de ADR que deixa um ponto de cobertura sem testemunha ativa é recusada, a menos que uma decisão aprovada remova a regra ou uma Question a nomeie. Um caso que só rastreia um requisito não é testemunha dele. Uma afirmação retirada pode ser restaurada. Um caso mantido que ainda afirma um valor que a decisão mudou é recusado, a menos que `keeps_literals` diga por que o valor continua valendo.
- **Jornadas E2E são revisadas, não só listadas.** Um componente alterado obriga a jornada a entrar na rodada, e mantê-la sem mudança exige `stage_reviews` para cada etapa alterada.
- **Publique a suíte efetiva inteira e leia de volta.** `--adr <id> --selection effective` publica todos os casos ativos na definição atual. `--layout root-only` não cria suítes. `--verify` lê de volta cada campo gerenciado e a participação esperada, e reporta `MISMATCH` ou `INCOMPLETE` onde antes ficava em silêncio; também aponta tags FTD obsoletas e chaves duplicadas. As escritas passam pelo diário de escrita, então uma resposta perdida é adotada, não repetida.
- **As escritas ficam dentro da raiz da execução.** Todo comando deriva a raiz de onde a execução está. Um link que leva para fora é recusado antes de qualquer escrita, e as saídas são gravadas de forma atômica.
- **Procedimentos.** `restoration`, `claim_steps` e `oracle_alignment` opcionais. Um passo que afirma o oráculo negado é recusado. Cobertura com outras palavras pode ser creditada com `coverage_alignment`, apontada para o revisor. A negação é lida no idioma da execução. `submit --check` valida um lote sem registrar nada.
- **Compreensível no Azure.** `--case-context` e `--question-details`, opcionais, acrescentam à descrição a justificativa da prioridade, o que falta antes da execução, os Findings, a evidência de fonte e as Questions abertas.

### Qualificação

Candidata `f7474ea`, Windows 10, Python 3.12.6, códigos de saída capturados de cada comando:

- `unittest discover -s tests`: **787 OK** com pypdf, e **787 OK** sem pypdf (4 ignorados).
- Seis packs de domínio: **6/6 PASS**. O firewall v2.4.2 (com sua única exceção nomeada) e a baseline v2.6.0 passam.
- CI no Ubuntu e no Windows (Python 3.12): passou.
- Revisão final independente da PR #7 (cabeça revisada `aed2c6c`): **aprovada com limitações**, registrada no ledger.

### Atualização

Nada precisa ser migrado. Veja [o guia de migração](../migrations/v2.8.0.md). As novas rodadas de ADR são mais rígidas, e as rodadas já finalizadas não são revalidadas. Uma ferramenta que lia o rótulo em inglês "Coverage points" no Markdown pt-BR deve aceitar "Pontos de cobertura".

### Limites conhecidos

- As heurísticas semânticas são sinais, não provas. Podem deixar passar contradições de escopo, de cláusulas reordenadas, de paráfrases ou de literais alterados, e palavras em comum sozinhas podem sustentar um alinhamento incorreto. A revisão do agente continua sendo a autoridade semântica.
- Os controles estruturais de cobertura ainda precisam de revisão, a partir da fonte, da ação e da asserção reais. Um grupo de cobertura no nível da decisão de ADR pode conter várias afirmações.
- Quem chama o Python diretamente deve passar um caminho de execução já resolvido por `pipeline.resolve_run`. O isolamento de raiz é um contrato de layout local de artefatos, não contenção contra descendentes ligados arbitrários nem contra escritores concorrentes não confiáveis.
- A leitura de volta permite associações adicionais não relacionadas, pelo contrato não destrutivo.
- Azure real, macOS e versões de Python diferentes da 3.12 estão fora da evidência.
- Adiados: disponibilidade de fixtures (DF-07, precisa de decisão com a FTE), cabeçalhos do Azure localizados, registro de Questions/Findings da suíte e histórico de Questions publicado (DF-24), revisão retomável (DF-12/20), e o sidecar de API e as exportações para ferramentas (FTD-API-04/06).

Detalhes, a auditoria, o dogfood com holdout e a revisão final independente (aprovada com limitações): [docs/v2.8.0/ledger.md](ledger.md).
