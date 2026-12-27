# Functional Test Designer (FTD)

**Os testes ficam onde a regra pode quebrar.** Selecione seus documentos e receba casos de teste com passos, dados e resultados esperados, cada um ligado à regra que comprova. O que o documento não diz vira pergunta.

### [Visite o site](https://soturine.github.io/functional-test-designer/pt/) · [Abra um relatório real](https://soturine.github.io/functional-test-designer/example/report.html) · [English](README.md)

[![Uma regra diz quantos livros o sócio pode pegar; o limite muda e os testes mudam junto; depois o relatório real abre em um teste](docs/screenshots/demo.pt.gif)](https://soturine.github.io/functional-test-designer/pt/)

![versão 2.10.0](https://img.shields.io/badge/versão-2.10.0-0b6e5a) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-0b6e5a) ![licença MIT](https://img.shields.io/badge/licença-MIT-0b6e5a) [![testes](https://github.com/Soturine/functional-test-designer/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Soturine/functional-test-designer/actions/workflows/tests.yml)

## Em palavras simples

Um teste funcional diz: faça isto, e aquilo deve acontecer. Escrever bons testes exige ler cada regra e procurar o lugar onde ela pode falhar. A FTD entrega esse trabalho ao agente de IA que você já usa, e um programa que não usa IA recusa trabalho incompleto.

- **Todo teste tem fonte.** Ele cita a regra e o trecho por trás dela.
- **Procura problema de propósito.** Um além do limite, a pessoa errada, a conexão que cai no meio.
- **Não supõe.** Se o documento não diz, o teste espera uma resposta e informa qual.
- **O resultado é um plano, não um veredito.** A FTD desenha; o [Functional Test Executor](https://github.com/Soturine/functional-test-executor) executa.

| O relatório, primeira tela | O site, no tema escuro |
|---|---|
| ![Relatório: 11 testes desenhados a partir de 8 regras, 10 podem ser executados agora, e o que depende de uma pessoa](docs/screenshots/report-summary.png) | ![Site no tema escuro e em português](docs/screenshots/site-dark.png) |

## Em detalhe

Agent Skill que projeta **Test Cases funcionais rastreáveis e executáveis** a partir somente das fontes que você seleciona — requisitos, documentação, código e testes existentes —, em qualquer domínio.

- **Entra:** um arquivo `instructions.md` dizendo o que ler e onde focar.
- **Sai:** uma suíte de Test Cases em JSON (fonte de verdade), Markdown e um relatório HTML offline, com Questions, Findings, cobertura e rastreabilidade.
- **Opcional:** uma passada pós-suíte de cenários reais e adversos (`/ftd-chaos`), um pacote local para Azure DevOps (`/ftd-azure`) e, só se você pedir explicitamente, a publicação no Azure DevOps (`/ftd-azure-publish`).

O modelo faz o raciocínio de QA; o runtime protege escopo, rastreabilidade, validação e publicação. Nada é inventado: o que as fontes não dizem vira Question ou pendência.

## Instalação

A FTD é uma Agent Skill com oito comandos `/ftd-*`. No Claude Code:

~~~bash
# para um projeto (na raiz do projeto); use ~/.claude/ no lugar de .claude/ para instalar em todos os projetos
git clone --depth 1 --branch v2.10.0 https://github.com/Soturine/functional-test-designer.git .claude/skills/functional-test-designer
mkdir -p .claude/commands && cp .claude/skills/functional-test-designer/.claude/commands/ftd-*.md .claude/commands/
python -m pip install -r .claude/skills/functional-test-designer/requirements.txt   # Python 3.11+ (testado 3.11 e 3.12; 3.10 não qualificado); pypdf é opcional
~~~

Abra uma nova sessão: a skill aparece como `functional-test-designer`, e `/ftd-gen`, `/ftd-check` e os demais comandos aparecem na lista de comandos. Pedidos comuns como “gere os casos de teste deste PRD” também a selecionam. Para atualizar, rode `git -C .claude/skills/functional-test-designer pull` (ou clone a nova tag) e copie de novo os arquivos de comando.

No Windows PowerShell, mantenha os pacotes da FTD fora do interpretador global. Use o launcher `py`, não o alias da Microsoft Store:

~~~powershell
py -3.11 -m venv .venv-ftd
.\.venv-ftd\Scripts\python -m pip install -r .claude\skills\functional-test-designer\requirements.txt
.\.venv-ftd\Scripts\python .claude\skills\functional-test-designer\scripts\doctor.py --project .
~~~

O `scripts/doctor.py` é somente leitura. Ele mostra o interpretador que realmente roda, a versão, se os pacotes estão isolados, um alias da Store, pacotes ausentes, particularidades do caminho e se os wrappers `/ftd-*` do projeto estão ausentes ou desatualizados. Ele nunca instala nem copia nada.

Duas formas opcionais e menores de instalar a mesma skill (o repositório completo acima continua suportado):

- **Arquivo só com o runtime:** a skill, os scripts, os contratos, os wrappers e os seis pacotes de domínio de exemplo, sem screenshots, histórico, exemplos ou testes unitários (cerca de 0,5 MB compactado, em vez de cerca de 3 MB). Descompacte onde você clonaria o repositório; os passos acima são os mesmos.
- **Plugin `ftd` do Claude Code:** a mesma skill, byte a byte, empacotada como plugin. Os comandos ganham namespace: `/ftd:gen`, `/ftd:check`, `/ftd:adr` e assim por diante, em vez de `/ftd-gen`. Instale a partir da pasta do marketplace local gerado:

~~~bash
claude plugin marketplace add ./ftd-local
claude plugin install ftd@ftd-local
~~~

Como gerar os dois está em Avançado.

## Início rápido

1. Copie [`docs/instructions.md`](docs/instructions.md) para o seu projeto e edite as fontes.
2. Rode:

```text
/ftd-gen --input-file ./docs/instructions.md --output json,md,html --diagnostics --output-dir ./ftd-output
```

3. Abra `./ftd-output/output/report.html`.

`--output-dir ./ftd-output` significa "salve todos os artefatos da FTD em `./ftd-output`" (o padrão é `<workspace>/ftd-output`). Sem `--run-id`, a FTD cria um id como `ftd-20260925-143000`; o estado da execução fica em `./ftd-output/.ftd/runs/<run-id>/`.

Você normalmente não precisa copiar esse id: depois de uma geração bem-sucedida, a FTD lembra a **execução validada atual** (`./ftd-output/.ftd/current-run.json`), e os comandos seguintes a usam quando `--run` é omitido. Só uma execução canônica VALIDATED vira a atual — nunca uma execução que falhou, ficou incompleta ou um chaos —, e ela é conferida de novo a cada uso. Para uma execução mais antiga ou específica, passe `--run <run-id>`.

## O arquivo `instructions.md`

Um arquivo de configuração humano, não uma DSL. Os títulos são livres; o modelo interpreta o texto semanticamente.

```markdown
## Sources
1. `docs/requirements.pdf` — functional authority
2. `docs/user/` — product context
3. `src/` — implementation evidence
4. `tests/` — existing tests

Do not read anything else.

## Things I want you to explore
- wrong actor or resource
- interruption and recovery
```

- É orientação, nunca autoridade: uma ideia que as fontes não sustentam não vira Test Case normativo, e as ideias não limitam a análise.
- Cada ideia recebe uma resposta explícita (materializada, já coberta, usada para ordenar, Question ou não aplicável com motivo) — nunca some em silêncio.
- O que você diz na conversa ou passa na linha de comando vale mais que o arquivo.

Ações depois da run também podem ir no arquivo, com as palavras que você quiser:

```markdown
## Depois da run
- fazer chaos
- converter azure
```

A FTD entende o pedido pelo sentido (títulos e frases livres) e segue: suíte → chaos → relatório atualizado → pacote **local** do Azure → para. "Converter/gerar/preparar Azure" é sempre o pacote local; `/ftd-azure-publish` nunca roda sozinho. Na linha de comando, `--after chaos,azure` ou `--after none` substitui o arquivo.

Modelo completo e comentado: [`docs/instructions.md`](docs/instructions.md).

## Perfis de geração

Por padrão o FTD escreve a suíte atômica completa. Um perfil muda como o mesmo desenho é escrito, nunca o que ele precisa cobrir:

~~~text
/ftd-gen --input-file ./docs/instructions.md --profile hybrid
~~~

| Perfil | O que muda |
| --- | --- |
| `legacy` / `standard` (padrão) | O contrato atômico completo, como antes |
| `atomic` | Um resultado observável por Test Case |
| `balanced` | Verificações relacionadas de um mesmo fluxo podem dividir um Test Case |
| `manual-compact` | Menos casos, mais longos, para quem executa à mão: cada verificação mantém seu próprio passo e veredito |
| `hybrid` | Um desenho, duas visões: casos consolidados para pessoas, itens por verificação no handoff do executor |
| `risk-focused` | Toda obrigação das fontes de autoridade continua coberta; só candidatos de expansão podem ficar de fora, cada um com o motivo mostrado nos relatórios |

Também dá para ajustar um eixo só: `--granularity`, `--modality` (`MANUAL`, `ASSISTED`, `AUTOMATED`, `MIXED`) ou `--design-scope`. Quando pessoas executam a suíte, cada fixture nomeada (como `ADMIN_USER`) é explicada ao lado do passo que a usa.

Para testar outro perfil com as mesmas fontes, rode o `/ftd-gen` com um novo `--run-id`, o novo perfil e `--derive-from <run-id-anterior>`: as etapas da run anterior que a mudança não afeta são reaproveitadas (e validadas de novo), e só o resto é refeito. O arquivo `instructions.md` aceita as mesmas chaves; uma opção explícita prevalece.

## Execuções interrompidas e projetos grandes

**Se uma sessão parar** (acabou a janela de uso, o terminal fechou, a máquina reiniciou), rode o mesmo comando `/ftd-gen` de novo. A FTD adota a execução interrompida cujas fontes não mudaram e continua da primeira etapa não concluída. O que já foi aceito é reaproveitado, nunca refeito ou duplicado, e isso vale também para uma execução iniciada pela v2.8.0. Se as fontes mudaram, a execução antiga é arquivada em `.ftd/invalidated-runs/` e uma nova começa.

**Para conjuntos grandes de especificações** (por exemplo um projeto Spec Kit com centenas de pastas `specs/NNN-feature/`), selecione com padrões e dê a cada tipo de arquivo o seu papel:

~~~markdown
## Sources
1. `specs/*/spec.md` — functional authority
2. `specs/*/plan.md` — technical/product context
3. `specs/*/tasks.md` — technical/product context
4. `src/` — implementation evidence
~~~

Tasks e checklists são contexto, nunca requisitos, e uma caixa marcada não prova nada. Quando cada feature numera os próprios requisitos (`FR-001` em cada spec), cada um continua sendo um requisito próprio, exibido como `001-checkout/FR-001`. Seleções grandes são lidas em partes paralelas, e acima de cerca de 120 requisitos o Design é redigido em pacotes de specs inteiras, verificados um a um e depois aceitos juntos. A cobertura nunca é amostrada.

## Comandos

| Comando | O que faz | Escreve fora da máquina? |
| --- | --- | --- |
| `/ftd-gen` | Lê as fontes selecionadas e gera a suíte canônica | Não |
| `/ftd-chaos` | Opcional: casos pós-suíte reais, adversos, físicos e de campo (`CH-*`) sobre uma suíte finalizada | Não |
| `/ftd-render` | Re-renderiza a partir do estado salvo, sem reler fontes | Não |
| `/ftd-check` | Auditoria somente leitura da suíte | Não |
| `/ftd-clarify` | Lista as Questions mais importantes | Não |
| `/ftd-azure` | Gera o pacote **local** (JSON) para Azure DevOps | **Não — nunca se conecta** |
| `/ftd-azure-publish --prepare` | Lê o destino no Azure DevOps e gera um plano local | Não (só leitura remota) |
| `/ftd-azure-publish --apply` | Publica o plano revisado | **Sim — só após aprovação explícita** |
| `/ftd --adr <pasta>` (`/ftd-adr`) | Mantém a suíte validada a partir de novos ADRs e decisões | Não |

Pedidos em linguagem natural também funcionam ("rode o chaos", "gere o pacote do Azure"). "Gerar/converter/preparar Azure" significa sempre o pacote local; publicar exige pedido explícito.

## Fluxo completo

```text
/ftd-gen   --input-file ./docs/instructions.md --output json,md,html --output-dir ./ftd-output
/ftd-chaos --input-file ./docs/instructions.md --output json,md,html
/ftd-azure
```

Para uma execução específica: `/ftd-azure --run <run-id>` (vale para `/ftd-chaos`, `/ftd-check`, `/ftd-render` e `/ftd-azure-publish --prepare`). Se o artefato estiver em outra pasta, use `--output-dir`.

- `/ftd-chaos` nunca altera a suíte canônica; ao finalizar, o relatório, a organização e o plano de execução são atualizados para mostrar os casos `CH-*`.
- `/ftd-azure` escreve `output/azure/azure-export-package.json` e `azure-preview.json`: um work item por caso, várias Suites por caso quando preciso, nunca clones.

### Publicar no Azure DevOps (opcional, explícito)

```text
/ftd-azure-publish --prepare \
    --organization https://dev.azure.com/<sua-org> --project <projeto> --plan <test-plan> --auth azure-cli
```

Revise a prévia (organização, projeto, Test Plan, quantidades de CREATE/UPDATE/CONFLICT, `DELETE operations 0`). Só então:

```text
/ftd-azure-publish --apply ./ftd-output/output/azure/publication-plan.json --auth azure-cli
```

- `--prepare` mostra primeiro qual execução e qual digest canônico serão usados, depois só lê o destino e gera `publication-plan.json` preso a ele.
- `--apply` confere de novo o destino e as versões remotas e só escreve depois que você digita `PUBLISH <projeto> / <plano> #<digest>` (o digest do plano que você viu no preview) (ou passa `--approved` em modo não interativo).
- Cada Test Case publicado leva os metadados de execução da FTD para executores posteriores: status, readiness, suitability, camada/ferramenta de automação, bloqueios e ids das Questions — numa seção legível da descrição, em tags `FTD_STATUS:`/`FTD_READINESS:`/`FTD_SUITABILITY:`/`FTD_LAYER:`/`FTD_TOOL:` e num bloco JSON versionado `FTD_METADATA_V1` (com `request_contract` e casos relacionados preservados estruturalmente). As Questions continuam detalhadas só no relatório HTML; assim o Azure pode servir de fonte operacional de execução sem o corpus original.
- O destino nunca é adivinhado, nada é apagado, Test Cases que a FTD não gerencia não são sobrescritos e credenciais nunca são salvas. Detalhes: [`entrypoints/azure-publish.md`](entrypoints/azure-publish.md).
- Pode ser repetido com segurança: cada escrita fica num diário local de recibos, então um create cuja resposta se perdeu é reencontrado pela `ftd-key` em vez de ser duplicado, e `--recover` registra uma escrita que o estado local perdeu depois de comprovar sua revisão e seu conteúdo. Um Test Case editado por alguém no Azure é reportado como conflito, nunca sobrescrito. Depois do apply, `--verify <plano>` lê de volta cada campo gerenciado e a participação nas suítes e reporta VERIFIED, MISMATCH ou INCOMPLETE. Extras opcionais: `--create-plan` (cria o Test Plan), `--link-requirements` (links Tests/Tested By para os work items de requisito que você mapear), `--rename-suites`, e `--question-details` / `--case-context` no `/ftd-azure` (corpo das Questions; justificativa da prioridade, o que falta antes da execução, os Findings que dizem respeito ao caso e suas evidências de fonte, na Description). Opções de apresentação, todas desligadas por padrão: `--setup-step` (um primeiro passo no runner com as pré-condições e os dados de teste, já que o runner esconde a Description), `--title-reason` (um título REVIEW/BLOCKED/EXPLORATORY termina com o porquê), `--procedure-notes`, `--localized-context` (a Description no idioma da run), `--wrapped-metadata` (o JSON de metadados uma chave por linha), `--publish-consolidated` (casos consolidados da frente T) e `--strict` (código de saída diferente de zero para conflito, não aplicado, divergência na leitura de volta e incompleto).

### Importação manual no Azure DevOps

Prefere importar à mão no Azure Test Plans (Import test cases from CSV/XLSX)? O `/ftd-azure` também gera os arquivos de importação localmente — e continua sem se conectar ao Azure:

```text
/ftd-azure --manual-import --fresh-target --area-path "<projeto>\<area>"
/ftd-azure --manual-import --existing-azure-export ./azure-atual.csv --area-path "<projeto>\<area>"
```

**ID em branco = Test Case novo. ID existente = atualização desse Test Case.** Os arquivos são separados por intenção, para que uma atualização nunca crie duplicatas por engano.

- **Destino novo** (`--fresh-target`, só para um destino novo e vazio): CSVs com ID em branco em `output/azure/manual-import/manual-import-create/`, um por Suite principal. Cada Test Case é criado uma única vez.
- **Destino existente:** no Azure Test Plans, inclua **Tags** (e Description) em Column options, exporte os Test Cases atuais para CSV/XLSX e entregue esse arquivo com `--existing-azure-export`. A FTD casa cada caso pela tag `ftd-key:` (ou pelo bloco `FTD_METADATA_V1`), nunca pelo título, e gera `manual-import-update.csv` com os IDs existentes. Caso com mais de um par é CONFLICT; caso sem par estável é UNMATCHED e **não** vira linha com ID em branco, a menos que você passe `--allow-create`.
- `manual-import-plan.json` e `manual-import-summary.md` mostram CREATE / UPDATE / UNCHANGED / CONFLICT / UNMATCHED antes de qualquer importação. `--assigned-to` é opcional (nunca inventado); `--state` usa `Design` por padrão.
- **Revisão visível:** os títulos ficam `TC-014 — …`, `[REVIEW] TC-014 — …`, `[BLOCKED] …` ou `[EXPLORATORY] CH-003 — …`; o título canônico não muda. Ao abrir o caso aparece o status de execução da FTD (status, bloqueios, ids das Questions), e tags como `FTD_STATUS:NEEDS_REVIEW` permitem filtrar.
- **Ordem das Suites:** `suite-order.md` lista as Suites na ordem de exibição — requisitos em ordem natural (`REQ-2` antes de `REQ-10`), depois casos de uso, regras transversais e visões de execução — e a ordem inversa de criação para Test Plans que inserem Suites novas no topo. Os nomes das Suites ficam limpos.
- **Sem clones:** um caso que pertence a várias Suites é importado uma vez, na Suite principal; `secondary-suite-placements.csv` lista as outras Suites onde adicionar o mesmo Test Case com **Add existing test cases**.

O `/ftd-azure-publish` não muda; a importação manual é um fluxo adicional e seguro.

## Manutenção da suíte com ADRs

Gere a suíte uma vez; quando chegarem ADRs, decisões aprovadas, atas ou outros materiais de mudança, aponte a FTD para eles:

```text
/ftd-gen --input-file ./docs/instructions.md --output json,md,html     # uma vez, no início
/ftd --adr ./docs/adr/                                                 # sempre que chegarem novas decisões
```

A FTD usa a execução validada atual do projeto (e a última rodada de ADR finalizada), a menos que você passe `--run`. Ela:

- lê só os arquivos de ADR novos ou alterados e reaproveita o que já foi analisado — a suíte não é regenerada e as fontes originais não são relidas;
- trata a pasta como um corpus de mudanças: ADRs formais, atas, rascunhos e observações são entendidos pelo sentido, afirmação por afirmação, cada uma com a sua autoridade — só uma decisão aprovada muda o comportamento esperado; rascunhos e anotações viram Questions, Findings ou itens de revisão;
- mostra quais Test Cases são afetados (direta ou indiretamente), propõe atualizações dos existentes (mesmo id) e novos Test Cases onde o comportamento ainda não tem cobertura, sempre com procedimento executável completo;
- registra novas Questions e Findings e marca as Questions antigas que um ADR responde, sem apagar o histórico;
- gera um relatório offline (`output/adr/<adr-id>/adr-report.html`) com decisões, antes/depois e mudanças de procedimento, e um delta local do Azure só com os Test Cases alterados;
- nunca publica sozinha: `/ftd-azure-publish --prepare --adr <adr-id>` e um `--apply` aprovado atualizam os mesmos Test Cases no Azure, e um Test Case já executado cujo comportamento mudou exige a sua decisão explícita antes;
- também corrige a própria suíte quando uma revisão de QA aprovada pede, sem decisão de comportamento: **corrige** um Test Case com defeito (por exemplo, sem controle positivo) mantendo o id, **retraça** um vínculo de requisito errado com o motivo, ou **consolida** um duplicado num sobrevivente que mantém todas as referências. Nada é apagado, e o histórico mostra cada mudança.

Uma rodada que deu errado antes do finalize pode ser reaberta na análise ou nos procedimentos, ou abandonada, sempre com um motivo e sem perder os arquivos. Duas rodadas feitas em paralelo sobre a mesma base podem ser comparadas em modo só leitura antes de você escolher uma (veja Avançado).

Detalhes: [`entrypoints/adr.md`](entrypoints/adr.md).

## Como funciona

<p align="center">
  <img src="docs/hiw.png" alt="Functional Test Designer: fluxo conceitual" width="100%">
</p>

```text
start       (runtime)  escopo → fontes e papéis → identificadores oficiais → idioma → testes existentes
reading     (leitores) leitura nativa de cada original → catálogos factuais declarados (reaproveitados se não mudou)
design      (modelo)   requisitos → claims atômicos → TCs Acceptance → baseline normativo congelado
expansion   (modelo)   17 dimensões, erros de operador, falhas, testes existentes, jornadas E2E (só adiciona)
procedures  (modelo)   passos executáveis, fixtures semânticas, pendências, automação
finalize    (runtime)  8 gates → estado canônico → HTML / JSON / Markdown → prova de publicação
```

Cada estágio do modelo é validado pelo runtime; um estágio inválido é rejeitado com todos os problemas de uma vez. Design, Expansion e Procedures são raciocínio semântico — scripts que geram payloads por template são rejeitados.

- **Escopo:** só as fontes selecionadas; um diretório é recursivo apenas dentro dele.
- **Papéis:** `FUNCTIONAL_AUTHORITY` (o que deve acontecer), `TECHNICAL_CONTEXT` (como chegar lá), `IMPLEMENTATION_EVIDENCE` (o que existe), `TEST_ASSET` (testes existentes: desafiam a suíte, nunca são autoridade).
- **Idioma:** o da autoridade, salvo pedido explícito.

### Leitura das fontes: nativa primeiro, verificada pelo runtime

Ler e interpretar é papel do agente; verificar é papel do runtime. Os leitores (ou você, numa run sequencial) abrem cada **original** com as ferramentas do próprio host — leitores nativos de PDF/documento e visão inclusive — e declaram como leram: `method`, `COMPLETE`/`PARTIAL`, o que foi inspecionado e o que não foi visto. O runtime não enxerga a página; ele confere o que pode: escopo, digests, número de páginas, intervalos de linhas, que todo arquivo foi contabilizado e que a declaração nunca contradiz o arquivo (só a camada de texto de um PDF nunca é leitura completa).

- **Formatos:** texto e código são lidos como são. PDFs, imagens e documentos de escritório sempre vão para um leitor; ler nativamente depende do host, e um host que não consegue abrir o arquivo informa isso em vez de fingir. O FTD não tem OCR próprio.
- **pypdf é opcional:** instalado, extrai a camada de texto do PDF usada para verificar trechos e indexar identificadores cedo. Sem ele — ou num PDF escaneado sem texto — o leitor transcreve a autoridade, e os identificadores são indexados a partir dessa transcrição.
- **Figuras e tabelas:** o que só um diagrama, tabela ou digitalização mostra é registrado como `visual_fact` localizado; o Design precisa dar destino a cada um vindo da autoridade funcional. Uma autoridade lida parcialmente continua sendo uma lacuna visível.
- **Cache e runs antigas:** um catálogo reutilizado precisa bater com digest, papel e política de leitura do arquivo; um catálogo de PDF ou imagem anterior à v2.6.0 é lido de novo, um de texto é reutilizado como `LEGACY_UNASSESSED`. Runs e saídas de versões anteriores continuam verificando e renderizando sem mudança.

## Saídas

```text
./ftd-output/
|-- output/
|   |-- report.html            relatório offline: por requisito, famílias, E2E, carga, físicos, chaos, todos
|   |-- test-cases.json        índice: requisitos, cobertura, gaps, gates
|   |-- test-cases/TC-XXX.json fonte de verdade de cada Test Case
|   |-- test-cases-md/         versão Markdown de cada Test Case
|   |-- organization.json      grupos e ordem de execução (referências, sem cópias)
|   |-- execution-plan.md      cada grupo com seus casos em ordem de execução
|   |-- questions.json
|   |-- chaos/<id>/            com /ftd-chaos
|   `-- azure/                 com /ftd-azure (e o plano de /ftd-azure-publish)
|-- diagnostics/               com --diagnostics
`-- .ftd/runs/<run-id>/        estado privado da execução
```

## Segurança

- A FTD só lê as fontes que você seleciona e nunca executa o código delas.
- `/ftd-azure` nunca se conecta a nada. Só `/ftd-azure-publish --apply` escreve no Azure DevOps, depois de um destino explícito, um plano revisado e sua aprovação. Não existe operação de exclusão.
- Credenciais do Azure são usadas só em tempo de execução (sessão do Azure CLI, login interativo Microsoft Entra ou uma variável de ambiente que você nomeia) e nunca são gravadas.

## Avançado

- Contratos e referências: [`SKILL.md`](SKILL.md), [`references/workflow.md`](references/workflow.md), [`references/stage-contracts.md`](references/stage-contracts.md), [`references/output-contract.md`](references/output-contract.md), [`references/validation.md`](references/validation.md).
- Passos internos (o `/ftd-gen` já orquestra tudo; use só para depurar):

```bash
python scripts/pipeline.py start --workspace <raiz> --source "docs/requisitos.pdf=FUNCTIONAL_AUTHORITY" \
    --source "src=IMPLEMENTATION_EVIDENCE" --artifact-root <destino> --run-id <id>
python scripts/pipeline.py submit --run <run> --stage design --file design.json      # depois expansion, procedures
python scripts/pipeline.py submit --run <run> --stage procedures --file procedures.json --check  # --check valida um lote sem registrá-lo
python scripts/pipeline.py finalize --run <run>
python scripts/pipeline.py verify --run <run>
```

- Gerar as distribuições opcionais (só arquivos locais; reproduzíveis, com manifesto SHA-256): `python scripts/build_dist.py runtime --output <pasta>` gera `functional-test-designer-runtime-<versão>.zip`; `python scripts/build_dist.py plugin --output <pasta>` gera a pasta do marketplace `ftd-local` com o plugin `ftd` e a mesma árvore em zip.
- Painel de configuração offline opcional (um arquivo HTML, sem rede) para escolher um perfil e copiar o comando: `python scripts/panel.py --output ftd-output/ftd-panel.html`.
- Rodadas de ADR: `python scripts/adr.py reopen --adr-id <adr-id> --to <fase> --reason "<motivo>"`, `python scripts/adr.py abandon --adr-id <adr-id> --reason "<motivo>"` e `python scripts/adr_compare.py --local <adr-id> --remote <adr-id>` (comparação só leitura de duas rodadas paralelas).
- Handoff para o executor: além de identidade e linhagem, leva as linhas declaradas das matrizes de variantes e o plano de execução (fases recomendadas, predecessores obrigatórios), veja [`references/execution-handoff.md`](references/execution-handoff.md).
- Validar e testar:

```bash
python -m pip install -r requirements.txt
python scripts/validation.py <destino>/output --manifest <destino>/.ftd/runs/<run-id>/run-manifest.json
python scripts/benchmark.py packs           # seis packs sintéticos multi-domínio
python -m unittest discover -s tests
```

## Limites

Um executor pode receber um handoff local da suíte (identidade, digest da definição, elegibilidade, bloqueios e linhagem de manutenção): veja [`references/execution-handoff.md`](references/execution-handoff.md). Sob pedido, uma run pode guardar snapshots privados das fontes exatas que leu, para que os originais sejam verificados e recuperados depois que os arquivos mudarem ([contrato de saída](references/output-contract.md#source-snapshots-optional-private)).

A FTD não executa testes, não cria Shared Steps, não faz indexação global do repositório, não faz OCR e, na publicação, não apaga nem move nada no Azure DevOps. A leitura nativa de PDFs, imagens e documentos de escritório é tão boa quanto as ferramentas do próprio agente host; o runtime registra, mas não consegue verificar, o que um leitor viu numa imagem.

Veja também [`CHANGELOG.md`](CHANGELOG.md), os [guias de migração](docs/migrations/README.md) e o [histórico](docs/history/v2.3-simplification-report.md).

## License and Attribution

The MIT license and required copyright notice are preserved in `LICENSE`. Adaptation details remain in `ATTRIBUTION.md`.
