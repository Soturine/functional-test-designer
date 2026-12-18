# Release notes: Functional Test Designer v2.9.0

[English](#english) · [Português (Brasil)](#português-brasil)

> Released 2026-12-18 (PR #8).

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
- **Verify audits the suite layout.** Read-back also reports FTD cases placed in a suite the plan does not place them in, and how many items there FTD does not manage. Nothing is removed.
- **Runner cleanup step.** With `--setup-step`, a case that declares cleanup also ends with a cleanup step. The runner labels follow the run language.
- **Execution order in the handoff.** When the run declares an execution plan, the FTE handoff gives each case its phase, whether it can run in parallel, and its mandatory predecessors.
- **Generation agents, planned.** `agent_plan.py` says how many host agents may work on the pending stage, on which units and with which requested model, and why. Design and expansion stay with one agent. Procedures may be split by Scenario Family, but only when there is enough work: on a real host, parallel workers on a small pack took longer and used about twice as much. Each worker checks only its batch, and one agent submits the stage.
- **Change a profile without starting over.** `--derive-from <run>` reuses the earlier run's stages that the new profile does not affect. In one real-host trial, deriving a risk-focused run took about a third of the time and half the estimated usage of generating it directly.
- **Project context (preview).** `project_context.py` projects what a validated run accepted into a portable context with authority, validity and provenance for each entry. An executor can contribute observations, which never change approved knowledge. It is off by default: on small projects it is larger than the sources.
- **Install only what runs.** `build_dist.py runtime` writes a runtime-only archive of about 0.5 MB, and `build_dist.py plugin` writes a native Claude Code plugin (`/ftd:gen`, …). Both are optional; the full repository install is unchanged.
- **Resume an interrupted run, including one started by v2.8.0.** A plain `/ftd:gen` adopts the one interrupted run whose sources are unchanged, even if the session ran out of usage. It completes a submission cut mid-write, redoes a cut finalize, and reuses every accepted stage. A run whose sources changed is archived, not deleted.
- **Spec Kit and other large portfolios.** `- **FR-001**: ...` is now read as a definition. An identifier that every feature repeats is kept once per feature (`001-checkout/FR-001`) instead of stopping the run. A large selector is read in balanced shards.
- **Design in packets for large portfolios.** Above 120 requirements, Design is drafted packet by packet: each packet holds a group of whole specs, plus the shared rules they cite, and is checked through every gate on its own. Checked packets are kept, so a resumed session redoes only what is missing. Design is still accepted whole. On a synthetic 300-spec portfolio, the largest packet is 6% of what one Design context needed before.
- **Python 3.11** works again.
- **Tools for local models (preview).** `preflight.py` inventories a selection before reading. `host_resources.py` estimates whether a model you name fits this machine. `stage_packet.py` writes one stage's bounded input, and `local_runner.py` drives the stages through an OpenAI-compatible runtime. No real local model has been run yet: the runner is tested against a fake endpoint only.

### Qualification

Final candidate `d9a8b36`, run from a pristine `git archive` on Windows 11, with exit codes captured from each command:

- `unittest discover -s tests`: **1068 OK** on Python 3.11 and **1068 OK** on Python 3.12 (exit 0 on both).
- Six domain packs: **6/6 PASS**. The v2.4.2 firewall and the v2.6.0 baseline pass.
- CI on Ubuntu and Windows (Python 3.12) for `98b225a`: pass. The only change after `d9a8b36` is a test fixture comparison that depended on line endings (it failed on Linux only), plus documentation. `test_resume` passes on 3.11 and 3.12.
- Earlier candidates (`4252592`, `28a77c3`) were not approved and are kept as checkpoints.
- Real-host observations (Claude Code, synthetic or public inputs, one run per comparison) are listed under Known limits, not counted as qualification.

### Upgrade

See [the migration guide](../migrations/v2.9.0.md). Plans prepared by v2.8.0 must be prepared again, and the approval phrase now carries the plan digest.

### Known limits

- No live Azure DevOps organization was used. Everything about the publisher is qualified with a faithful fake provider. The provider's own tag semantics, a runner's rendering of step text, and live recovery are not proven.
- Real-host evidence is limited to one host (Claude Code), one pack and one run per comparison (ledger S.38-S.40). The comparisons:
  - v2.8.0 vs v2.9.0: same coverage within the variation between reviews;
  - parallel vs sequential agents: parallel was slower and used more on a small pack;
  - ADR round vs regeneration: a little cheaper, and it keeps case identity;
  - derived vs direct profile: about half the estimated usage;
  - adversarial sources: the planted instructions were ignored;
  - one unplanned run on a second model: it validated.

  These are single observations, not averages. Quality was judged by a model, not by people. Codex as the generating host, other packs and repetitions are not measured.
- Generation profiles: false-grouping rates and unfamiliar-runner readability (T07) were not measured by people.
- Usage efficiency (section Q): only the real-host observations above. No general optimization is claimed.
- The `IMPACTED` design scope and Azure publication of an execution selection are not implemented. A request for either is refused rather than approximated.
- Local inference is unproven. No local runtime or model was installed for this release. The local runner is tested for transport only, and stage packets measure structure size, not host tokens.
- Large portfolios: the 300-spec benchmark is synthetic. On a real host, one Design packet (of 15) was drafted and passed its gates; the whole portfolio, the central merge and parallel packet waves were not run on a real host. Expansion still reads the whole frozen design.
- Resume from v2.8.0 was exercised once on a real host (interrupted after Design). That session was not cheaper than a full generation, so no token saving is claimed.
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
- **O Verify audita o layout das suítes.** O read-back também informa casos da FTD colocados numa suíte onde o plano não os coloca, e quantos itens dessa suíte a FTD não gerencia. Nada é removido.
- **Passo de limpeza no runner.** Com `--setup-step`, um caso que declara limpeza também termina com um passo de limpeza. Os rótulos do runner seguem o idioma da execução.
- **Ordem de execução no handoff.** Quando a execução declara um plano de execução, o handoff para a FTE dá a cada caso sua fase, se pode rodar em paralelo e seus predecessores obrigatórios.
- **Agentes de geração planejados.** `agent_plan.py` diz quantos agentes do host podem trabalhar na etapa pendente, em quais unidades, com qual modelo pedido, e por quê. Design e expansão ficam com um só agente. Os procedimentos podem ser divididos por Scenario Family, mas só quando há trabalho suficiente: num host real, agentes em paralelo num pack pequeno demoraram mais e consumiram cerca do dobro. Cada agente verifica só o seu lote, e um agente submete a etapa.
- **Mudar de perfil sem recomeçar.** `--derive-from <execução>` reaproveita as etapas da execução anterior que o novo perfil não afeta. Num teste em host real, derivar uma execução focada em risco levou cerca de um terço do tempo e metade do uso estimado de gerá-la direto.
- **Contexto do projeto (prévia).** `project_context.py` projeta o que uma execução validada aceitou num contexto portátil, com autoridade, validade e proveniência em cada entrada. Um executor pode contribuir observações, que nunca alteram conhecimento aprovado. Fica desligado por padrão: em projetos pequenos ele é maior que as fontes.
- **Instale só o que roda.** `build_dist.py runtime` gera um pacote só de runtime, com cerca de 0,5 MB, e `build_dist.py plugin` gera um plugin nativo do Claude Code (`/ftd:gen`, …). Os dois são opcionais; a instalação completa pelo repositório continua igual.
- **Retomar uma execução interrompida, inclusive iniciada pela v2.8.0.** Um `/ftd:gen` simples adota a única execução interrompida cujas fontes não mudaram, mesmo que a sessão tenha esgotado o uso. Ele completa uma submissão cortada no meio da gravação, refaz um finalize cortado e reaproveita cada etapa aceita. Uma execução cujas fontes mudaram é arquivada, não apagada.
- **Spec Kit e outros portfólios grandes.** `- **FR-001**: ...` agora é lido como definição. Um identificador que toda feature repete é mantido uma vez por feature (`001-checkout/FR-001`) em vez de parar a execução. Um seletor grande é lido em partes equilibradas.
- **Design em pacotes para portfólios grandes.** Acima de 120 requisitos, o Design é redigido pacote a pacote: cada pacote reúne um grupo de specs inteiras, mais as regras compartilhadas que elas citam, e é verificado por todos os gates isoladamente. Pacotes verificados ficam guardados, então uma sessão retomada refaz só o que falta. O Design continua aceito por inteiro. Num portfólio sintético de 300 specs, o maior pacote tem 6% do que um contexto único de Design exigia antes.
- **Python 3.11** volta a funcionar.
- **Ferramentas para modelos locais (prévia).** `preflight.py` inventaria uma seleção antes da leitura. `host_resources.py` estima se um modelo que você indicar cabe nesta máquina. `stage_packet.py` grava a entrada limitada de uma etapa, e `local_runner.py` conduz as etapas por um runtime compatível com OpenAI. Nenhum modelo local real foi executado ainda: o runner só foi testado contra um endpoint fake.

### Atualização

Veja [o guia de migração](../migrations/v2.9.0.md). Planos preparados pela v2.8.0 precisam ser preparados de novo, e a frase de aprovação agora traz o digest do plano.

### Limites conhecidos

- Nenhuma organização Azure DevOps real foi usada. O publicador foi qualificado com um provedor fake fiel. A semântica de tags do provedor, a renderização do texto dos passos no runner e a recuperação ao vivo não foram provadas.
- A evidência em host real se limita a um host (Claude Code), um pack e uma execução por comparação (ledger S.38-S.40). As comparações:
  - v2.8.0 vs v2.9.0: a mesma cobertura, dentro da variação entre revisões;
  - agentes em paralelo vs sequencial: em paralelo foi mais lento e consumiu mais num pack pequeno;
  - rodada de ADR vs regeneração: um pouco mais barata, e preserva a identidade dos casos;
  - perfil derivado vs direto: cerca de metade do uso estimado;
  - fontes adversariais: as instruções plantadas foram ignoradas;
  - uma execução não planejada num segundo modelo: validou.

  São observações únicas, não médias. A qualidade foi julgada por um modelo, não por pessoas. O Codex como host gerador, outros packs e repetições não foram medidos.
- Perfis de geração: a taxa de agrupamento indevido e a legibilidade para quem não conhece o produto (T07) não foram medidas por pessoas.
- Eficiência de uso (seção Q): só as observações em host real acima. Nenhuma otimização geral é declarada.
- O escopo de design `IMPACTED` e a publicação de uma seleção de execução no Azure não estão implementados. Um pedido de qualquer um dos dois é recusado, não aproximado.
- A inferência local não está provada. Nenhum runtime ou modelo local foi instalado para esta versão. O runner local foi testado só no transporte, e os stage packets medem o tamanho da estrutura, não tokens do host.
- Portfólios grandes: o benchmark de 300 specs é sintético. Num host real, um pacote de Design (de 15) foi redigido e passou nos gates; o portfólio inteiro, a consolidação central e as ondas paralelas de pacotes não rodaram em host real. A expansão ainda lê o design congelado inteiro.
- A retomada a partir da v2.8.0 foi exercitada uma vez num host real (interrompida após o Design). Essa sessão não foi mais barata que uma geração completa, então nenhuma economia de tokens é afirmada.
- Python 3.10, macOS e Linux local estão fora da evidência. O CI roda Python 3.12 em Ubuntu e Windows; a 3.11 foi qualificada localmente no Windows.
