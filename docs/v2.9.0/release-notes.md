# Release notes: Functional Test Designer v2.9.0

[English](#english) · [Português (Brasil)](#português-brasil)

> Release candidate. Not tagged or released until the owner approves (PR #8).

## English

**Publication you can approve, verify and recover, and a suite shaped for how it will be executed, with every claim still checked on its own.**

These are unchanged: the eight gates, the 17 expansion dimensions, the public schema (`2.2`, with optional additions) and the frozen v2.4.2 regression baseline. With no new option, a run produces the same suite, reports and exports as v2.8.0, apart from the generator version stamp.

### Highlights

- **Approval names the exact plan.** Prepare seals the plan with the digest of everything it would do, and the typed approval quotes that digest: `PUBLISH <project> / <plan> #<digest>`. Apply, verify and recover refuse a plan edited after prepare. The preview lists the fields and steps each UPDATE rewrites.
- **Read-back by structure, not by text.** A provider re-serialization verifies as representation-only. A changed link target, a hidden element, a reordered step or a swapped action and expected result does not. Something FTD cannot parse is reported as such, and a person decides; it is never rewritten.
- **Step text shows as written.** Text that looks like markup (`<b>`, `&amp;`) no longer renders as markup in the runner. Cases published by v2.8.0 get one explained update.
- **Interruptions are recoverable.** The local state is written atomically and durably, under a lock that admits one publisher at a time. `--recover` proves from the journal and the remote revision which interrupted writes completed, and records only those. Apply keeps a snapshot of what it rewrites before its first write.
- **Adoption compares first.** A Work Item found by its `ftd-key` is adopted only when it holds what FTD would write.
- **Generation profiles.** `--profile balanced` or `manual-compact` lets the design agent write a consolidated Test Case directly when one action shows several results, or when several checks share one setup. Each claim keeps its own oracle, failure domain and step, and is judged separately in the reports, the handoff and Azure. Publishing such cases is opt-in (`--publish-consolidated`).
- **Execution selection.** `handoff.py --execution-selection critical|smoke|impacted|full` writes the cases to run now, and lists every case left out with the reason it was left out. The full handoff and the suite stay as they are.
- **Model per stage, and what actually ran.** `--stage-model design=<model>` requests a model for a stage. `submit --executed-by` records the model that ran, with the token counts the host reports.
- **Python 3.11** works again.

### Qualification

Release candidate `4252592`, an isolated worktree, Windows 10, exit codes captured from each command:

- `unittest discover -s tests`: **875 OK** on Python 3.11.18 and **875 OK** on Python 3.12.6.
- Six domain packs: **6/6 PASS** on both. The v2.4.2 firewall and the v2.6.0 baseline pass.
- CI on Ubuntu and Windows (Python 3.12): pass for `4252592` and for every commit since `2623820`.

### Upgrade

See [the migration guide](../migrations/v2.9.0.md). Plans prepared by v2.8.0 must be prepared again, and the approval phrase now carries the plan digest.

### Known limits

- No live Azure DevOps organization was used. Everything about the publisher is qualified with a faithful fake provider. The provider's own tag semantics, a runner's rendering of step text, and live recovery are not proven.
- Generation profiles are qualified on synthetic packs only. False-grouping rates, real-host quality and cost (front T, T10), variant matrices (T04) and unfamiliar-runner readability (T07) were not measured.
- Usage efficiency (section Q) is instrumented but not measured. No optimization is claimed.
- `risk-focused` and `hybrid` profiles, design scopes other than full, Azure publication of an execution selection, and per-area model routing are not implemented. They are refused rather than approximated.
- Python 3.10, macOS and Linux locally are outside the evidence. CI runs Python 3.12 on Ubuntu and Windows, and 3.11 is qualified locally on Windows.

## Português (Brasil)

**Publicação que você pode aprovar, verificar e recuperar, e uma suíte no formato em que será executada, com cada claim ainda verificado separadamente.**

Sem mudança: os oito gates, as 17 dimensões de expansão, o schema público (`2.2`, com adições opcionais) e a baseline v2.4.2 congelada. Sem opção nova, uma execução produz a mesma suíte, os mesmos relatórios e exports da v2.8.0, exceto pela versão do gerador.

### Destaques

- **A aprovação nomeia o plano exato.** O prepare sela o plano com o digest de tudo o que ele faria, e a aprovação digitada cita esse digest: `PUBLISH <projeto> / <plano> #<digest>`. Apply, verify e recover recusam um plano editado depois do prepare. O preview lista os campos e passos que cada UPDATE reescreve.
- **Read-back por estrutura, não por texto.** Uma re-serialização do provedor verifica como apenas representação. Um alvo de link alterado, um elemento oculto, um passo reordenado ou ação e resultado esperado trocados, não. O que a FTD não consegue ler é reportado assim, e uma pessoa decide; nunca é reescrito.
- **O texto dos passos aparece como foi escrito.** Texto que parece markup (`<b>`, `&amp;`) não vira mais markup no runner. Casos publicados pela v2.8.0 recebem uma atualização explicada.
- **Interrupções são recuperáveis.** O estado local é gravado de forma atômica e durável, sob um lock que admite um publicador por vez. `--recover` prova, pelo journal e pela revisão remota, quais escritas interrompidas se completaram, e registra só essas. O apply guarda um snapshot do que vai reescrever antes da primeira escrita.
- **A adoção compara antes.** Um Work Item achado pela `ftd-key` só é adotado quando contém o que a FTD escreveria.
- **Perfis de geração.** `--profile balanced` ou `manual-compact` permite que o agente de design escreva diretamente um Test Case consolidado quando uma ação mostra vários resultados, ou quando várias verificações compartilham um setup. Cada claim mantém seu oráculo, domínio de falha e passo, e é julgado separadamente nos relatórios, no handoff e no Azure. Publicar esses casos é opt-in (`--publish-consolidated`).
- **Seleção de execução.** `handoff.py --execution-selection critical|smoke|impacted|full` grava os casos a executar agora e lista cada caso deixado de fora, com o motivo. O handoff completo e a suíte ficam como estão.
- **Modelo por etapa, e o que de fato rodou.** `--stage-model design=<modelo>` pede um modelo para uma etapa. `submit --executed-by` registra o modelo que rodou, com as contagens de tokens que o host informa.
- **Python 3.11** volta a funcionar.

### Atualização

Veja [o guia de migração](../migrations/v2.9.0.md). Planos preparados pela v2.8.0 precisam ser preparados de novo, e a frase de aprovação agora traz o digest do plano.

### Limites conhecidos

- Nenhuma organização Azure DevOps real foi usada. O publicador foi qualificado com um provedor fake fiel. A semântica de tags do provedor, a renderização do texto dos passos no runner e a recuperação ao vivo não foram provadas.
- Os perfis de geração foram qualificados só em packs sintéticos. Não foram medidos: taxa de agrupamento indevido, qualidade e custo num host real (frente T, T10), matrizes de variantes (T04) e legibilidade para um executor que não conhece a suíte (T07).
- A eficiência de uso (seção Q) está instrumentada, mas não medida. Nenhuma otimização é declarada.
- Os perfis `risk-focused` e `hybrid`, escopos de design além do completo, publicação de uma seleção de execução no Azure e roteamento de modelo por área não estão implementados. São recusados em vez de aproximados.
- Python 3.10, macOS e Linux local estão fora da evidência. O CI roda Python 3.12 em Ubuntu e Windows; a 3.11 foi qualificada localmente no Windows.
