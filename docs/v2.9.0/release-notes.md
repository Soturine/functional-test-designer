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
- **Hybrid and risk-focused profiles.** `--profile hybrid` keeps one design with two views: a person runs each consolidated case once, and an automated executor runs each check on its own. `--profile risk-focused` may leave a lower-risk expansion candidate out, with a reason. Every exclusion is listed in the index and in a banner in the catalog and the HTML report. An authority obligation can never be left out.
- **An optional panel.** `panel.py` writes one offline page to pick a profile and an execution selection. It shows what each choice means and gives a command to copy. It runs nothing and needs nothing installed.
- **A runner setup step.** `--prepare --setup-step` adds a first step with the preconditions and the fixtures the steps name, because the Test Runner does not show the description.
- **Identical content is read once.** A file selected under two paths, or copied or moved since an earlier run, is not read again. Each path keeps its own provenance.
- **Execution selection.** `handoff.py --execution-selection critical|smoke|impacted|full` writes the cases to run now, and lists every case left out with the reason it was left out. The full handoff and the suite stay as they are.
- **Model per stage, and what actually ran.** `--stage-model design=<model>` requests a model for a stage. `submit --executed-by` records the model that ran, with the token counts the host reports.
- **Python 3.11** works again.
- **Tools for local models (preview).** `preflight.py` inventories a selection before reading. `host_resources.py` estimates whether a model you name fits this machine. `stage_packet.py` writes one stage's bounded input, and `local_runner.py` drives the stages through an OpenAI-compatible runtime. No real local model has been run yet: the runner is tested against a fake endpoint only.

### Qualification

Refreshed release candidate `28a77c3`, run from a pristine `git archive` on Windows 11, with exit codes captured from each command:

- `unittest discover -s tests`: **915 OK** on Python 3.11.18 (726 s) and **915 OK** on Python 3.12.10 (684 s).
- Six domain packs: **6/6 PASS** on both. The v2.4.2 firewall and the v2.6.0 baseline pass.
- CI on Ubuntu and Windows (Python 3.12): pass for every commit since `2623820` (see the PR checks).
- The first candidate, `4252592` (875 OK on 3.11.18 and on 3.12.6), was not approved. It is kept as a checkpoint.

### Upgrade

See [the migration guide](../migrations/v2.9.0.md). Plans prepared by v2.8.0 must be prepared again, and the approval phrase now carries the plan digest.

### Known limits

- No live Azure DevOps organization was used. Everything about the publisher is qualified with a faithful fake provider. The provider's own tag semantics, a runner's rendering of step text, and live recovery are not proven.
- Generation profiles are qualified on synthetic packs only. False-grouping rates, real-host quality and cost (front T, T10), variant matrices (T04) and unfamiliar-runner readability (T07) were not measured.
- Usage efficiency (section Q) is instrumented but not measured. No optimization is claimed.
- The `IMPACTED` design scope, Azure publication of an execution selection, per-area model routing and a reusable strategy export are not implemented. A request for the scope or for that publication is refused rather than approximated.
- Local inference is unproven. No local runtime or model was installed for this release. The local runner is tested for transport only, and stage packets measure structure size, not host tokens.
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
- **Perfis híbrido e focado em risco.** `--profile hybrid` mantém um design com duas visões: uma pessoa executa cada caso consolidado uma vez, e um executor automatizado executa cada verificação separadamente. `--profile risk-focused` pode deixar de fora um candidato de expansão de menor risco, com um motivo. Cada exclusão é listada no índice e num aviso no catálogo e no relatório HTML. Uma obrigação da autoridade nunca fica de fora.
- **Um painel opcional.** `panel.py` gera uma página offline para escolher o perfil e a seleção de execução. Ela mostra o que cada escolha significa e dá um comando para copiar. Não executa nada e não exige instalação.
- **Um passo de preparação no runner.** `--prepare --setup-step` adiciona um primeiro passo com as pré-condições e as fixtures citadas nos passos, porque o Test Runner não mostra a descrição.
- **Conteúdo idêntico é lido uma vez.** Um arquivo selecionado em dois caminhos, ou copiado ou movido desde uma execução anterior, não é lido de novo. Cada caminho mantém sua proveniência.
- **Seleção de execução.** `handoff.py --execution-selection critical|smoke|impacted|full` grava os casos a executar agora e lista cada caso deixado de fora, com o motivo. O handoff completo e a suíte ficam como estão.
- **Modelo por etapa, e o que de fato rodou.** `--stage-model design=<modelo>` pede um modelo para uma etapa. `submit --executed-by` registra o modelo que rodou, com as contagens de tokens que o host informa.
- **Python 3.11** volta a funcionar.
- **Ferramentas para modelos locais (prévia).** `preflight.py` inventaria uma seleção antes da leitura. `host_resources.py` estima se um modelo que você indicar cabe nesta máquina. `stage_packet.py` grava a entrada limitada de uma etapa, e `local_runner.py` conduz as etapas por um runtime compatível com OpenAI. Nenhum modelo local real foi executado ainda: o runner só foi testado contra um endpoint fake.

### Atualização

Veja [o guia de migração](../migrations/v2.9.0.md). Planos preparados pela v2.8.0 precisam ser preparados de novo, e a frase de aprovação agora traz o digest do plano.

### Limites conhecidos

- Nenhuma organização Azure DevOps real foi usada. O publicador foi qualificado com um provedor fake fiel. A semântica de tags do provedor, a renderização do texto dos passos no runner e a recuperação ao vivo não foram provadas.
- Os perfis de geração foram qualificados só em packs sintéticos. Não foram medidos: taxa de agrupamento indevido, qualidade e custo num host real (frente T, T10), matrizes de variantes (T04) e legibilidade para um executor que não conhece a suíte (T07).
- A eficiência de uso (seção Q) está instrumentada, mas não medida. Nenhuma otimização é declarada.
- O escopo de design `IMPACTED`, a publicação de uma seleção de execução no Azure, o roteamento de modelo por área e um export reutilizável de estratégia não estão implementados. Um pedido desse escopo ou dessa publicação é recusado em vez de aproximado.
- A inferência local não está provada. Nenhum runtime ou modelo local foi instalado para esta versão. O runner local foi testado só no transporte, e os stage packets medem o tamanho da estrutura, não tokens do host.
- Python 3.10, macOS e Linux local estão fora da evidência. O CI roda Python 3.12 em Ubuntu e Windows; a 3.11 foi qualificada localmente no Windows.
