# Release notes: Functional Test Designer v2.7.0

[English](#english) · [Português (Brasil)](#português-brasil)

## English

**Maintenance integrity, real activation, protected Azure reconciliation and an execution handoff.**

These are unchanged: the eight gates, the 17 expansion dimensions, every command, the public schema (`2.2`) and the frozen v2.4.2 regression baseline. Work written by v2.6.0 verifies, renders and exports unchanged. Every new Azure behavior is opt-in or additive.

### Highlights

- **Fix the suite, not just follow the product.** `/ftd-adr` now accepts three maintenance intents. Each needs an approved QA decision and keeps the history:
  - **CORRECT** fixes a defective Test Case, for example a negative test with no positive control, under the same id;
  - **RETRACE** removes a wrong requirement link, with its reason;
  - **CONSOLIDATE** retires a duplicate into a survivor that keeps every reference.

  Seven traceability defects of ADR rounds (A–G) are fixed. One example: a related requirement no longer counts as coverage.
- **FTD gets picked when it should.** The skill and command descriptions now say when to use them, in users' words. We measured this in Claude Code's own router, with FTD installed beside six competing skills:

  | Model | Requests that fit FTD and reached it, v2.6.0 | v2.7.0 | Unrelated requests that reached FTD |
  |---|---|---|---|
  | Sonnet | 21/38 | 32/38 | 0 |
  | Opus | 14/19 | 17/19 | 0 |

  The same run found a YAML defect that hid the skill. It is fixed and covered by a test. The README now has install instructions.
- **Azure publication you can safely repeat:**
  - a local receipt journal; a create whose response was lost is adopted by its `ftd-key` instead of being duplicated;
  - a remote edit is never overwritten, and its three-way diagnosis says what changed; manual tags survive an update;
  - suites keep their identity when a group is renamed;
  - opt-in extras: `--create-plan`, `--link-requirements` (Tests/Tested By), `--rename-suites`, and `--question-details` (Question bodies, plus machine-readable `blocking_question_refs`).
- **Ready for an executor:**
  - an optional local `ftd-execution-handoff/1` package carries each case's identity, definition digest, eligibility, blockers and maintenance lineage;
  - in Azure, `FTD_METADATA_V1` gains an optional `maintenance` block (`change_kind`, `supersedes`, `retired_aliases`), so an executor knows what to re-run and what is retired. Older blocks are byte-identical.
- **Recover a run's original sources.** On request, a run keeps private snapshots of the exact files it read: verify, restore to a new file, and prune by retention. Secret-like files are never copied, and nothing is uploaded.
- **Provenance.** `run.json` records the release, the schema versions and the skill commit.

### Qualification

- Full suite on Windows, with and without pypdf, and CI on Linux and Windows.
- The frozen v2.4.2 firewall and a new v2.6.0 baseline (ADR rounds and reading records over six synthetic domains), where every difference must match a named intended change.
- Multi-round maintenance qualification.
- A partial synthetic generation dogfood (a bare agent, v2.6.0 and v2.7.0, compared through Design and Expansion only). It is directional evidence, not a complete semantic qualification.
- A fresh-install check of the skill and its commands.

Details: [evidence](../evidence/v2.7.0.md).

### Upgrade

Reinstall the skill and copy the `/ftd-*` command files again. See the [migration notes](../migrations/v2.7.0.md).

### Known limits

- Azure was exercised only against a mocked REST API.
- Activation was measured only in Claude Code.
- The generation dogfood compared Design and Expansion only.
- Executors must accept `adr:` export keys for retired cases and for cases created by an ADR round. In the FTE v0.2.0 candidate, the handoff reader does, but the Azure `ftd-key:` tag reader does not yet.

## Português (Brasil)

**Integridade de manutenção, ativação real, reconciliação protegida com o Azure e handoff para execução.**

Continuam iguais: os oito gates, as 17 dimensões de expansão, todos os comandos, o schema público (`2.2`) e a baseline de regressão congelada da v2.4.2. O que foi gerado pela v2.6.0 continua verificando, renderizando e exportando igual. Todo comportamento novo no Azure é opcional ou aditivo.

### Destaques

- **Corrigir a suíte, não só acompanhar o produto.** O `/ftd-adr` agora aceita três intenções de manutenção. Cada uma exige uma decisão de QA aprovada e preserva o histórico:
  - **CORRECT** corrige um Test Case com defeito, por exemplo um teste negativo sem controle positivo, mantendo o id;
  - **RETRACE** remove um vínculo de requisito errado, com o motivo;
  - **CONSOLIDATE** aposenta um duplicado num sobrevivente que mantém todas as referências.

  Sete defeitos de rastreabilidade das rodadas de ADR (A–G) foram corrigidos. Um exemplo: um requisito relacionado não conta mais como cobertura.
- **A FTD é escolhida quando deve.** As descrições da skill e dos comandos agora dizem quando usá-los, com as palavras dos usuários. Medimos isso no próprio roteador do Claude Code, com a FTD instalada ao lado de seis skills concorrentes:

  | Modelo | Pedidos adequados à FTD que chegaram a ela, v2.6.0 | v2.7.0 | Pedidos alheios que chegaram à FTD |
  |---|---|---|---|
  | Sonnet | 21/38 | 32/38 | 0 |
  | Opus | 14/19 | 17/19 | 0 |

  A mesma rodada achou um defeito de YAML que escondia a skill. Ele foi corrigido e está coberto por teste. O README agora traz instruções de instalação.
- **Publicação no Azure que pode ser repetida com segurança:**
  - um diário local de recibos; um create cuja resposta se perdeu é adotado pela `ftd-key` em vez de ser duplicado;
  - uma edição remota nunca é sobrescrita, e o diagnóstico de três vias diz o que mudou; tags manuais sobrevivem a uma atualização;
  - as suítes mantêm a identidade quando um grupo é renomeado;
  - extras opcionais: `--create-plan`, `--link-requirements` (Tests/Tested By), `--rename-suites` e `--question-details` (corpo das Questions e `blocking_question_refs` legível por máquina).
- **Pronta para um executor:**
  - um pacote local opcional `ftd-execution-handoff/1` leva a identidade, o digest da definição, a elegibilidade, os bloqueios e a linhagem de manutenção de cada caso;
  - no Azure, o `FTD_METADATA_V1` ganha um bloco opcional `maintenance` (`change_kind`, `supersedes`, `retired_aliases`), para o executor saber o que reexecutar e o que foi aposentado. Blocos antigos ficam idênticos byte a byte.
- **Recuperar as fontes originais de uma run.** Sob pedido, a run guarda snapshots privados dos arquivos exatos que leu: verificar, restaurar num arquivo novo e expurgar por retenção. Arquivos com cara de segredo nunca são copiados, e nada é enviado para fora.
- **Proveniência.** O `run.json` registra a release, as versões de schema e o commit da skill.

### Qualificação

- Suíte completa no Windows, com e sem pypdf, e CI em Linux e Windows.
- O firewall congelado da v2.4.2 e uma nova baseline da v2.6.0 (rodadas de ADR e registros de leitura em seis domínios sintéticos), em que toda diferença precisa corresponder a uma mudança intencional nomeada.
- Qualificação de manutenção em várias rodadas.
- Um dogfood sintético e parcial de geração (agente sem skill, v2.6.0 e v2.7.0, comparados só em Design e Expansion). É evidência indicativa, não uma qualificação semântica completa.
- Uma verificação de instalação limpa da skill e dos comandos.

Detalhes: [evidências](../evidence/v2.7.0.md).

### Atualização

Reinstale a skill e copie de novo os arquivos de comando `/ftd-*`. Veja as [notas de migração](../migrations/v2.7.0.md).

### Limites conhecidos

- O Azure foi exercitado só contra uma API REST simulada.
- A ativação foi medida só no Claude Code.
- O dogfood de geração comparou só Design e Expansion.
- Executores precisam aceitar chaves de exportação `adr:`, tanto em casos aposentados quanto em casos criados por uma rodada de ADR. Na candidata FTE v0.2.0, o leitor do handoff já aceita; o leitor da tag `ftd-key:` do Azure ainda não.
