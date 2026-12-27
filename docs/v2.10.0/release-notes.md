# Release notes: Functional Test Designer v2.10.0

[English](#english) · [Português (Brasil)](#português-brasil)

> Released 2026-12-27 (PRs #9 to #17).

## English

**Large portfolios no longer need one context to hold everything, rules stop slipping out of the count, and the report can be read by anyone.**

These are unchanged: the eight gates, the 17 expansion dimensions, the commands and the public schema (`2.2`). For the frozen v2.4.2 baseline, only the six `report.html` digests changed, because the page was redesigned.

### Highlights

- **A report anyone can read.** It opens with how many tests were designed, how many can run now and what waits for a person. Each test is one mark that opens its steps. Everyday words come first; codes and numbers for the QA team are folded at the end. Light and dark, one offline file.
- **Related features are designed together.** In portfolios above 120 requirements, a packet now groups sources that depend on each other or apply the same rule, and says why.
- **The second pass is split too.** Expansion and Procedures also work packet by packet, with no dimension skipped. One agent merges the parts with `pipeline.py expansion-merge` and submits them through every gate.
- **Rules that used to slip out of the count are found:**
  - identifiers in Markdown tables (`| BR-01 | Rule |`) and followed by a full stop (`RF-01. Title`);
  - a second source that reuses an identifier: its rule is kept under a qualified name.
- **What the index cannot settle is said aloud.** The design work order lists sources with no identifier, requirements that have a name and no code (OpenSpec), codes such as `R1` with the pattern to use, identifiers cited and never defined, and gaps the author marked (`[NEEDS CLARIFICATION]`, Spec Kit).
- **A site:** <https://soturine.github.io/functional-test-designer/>, in English and Portuguese, with a live example report.

### Qualification

- The complete suite passes in CI on Ubuntu and Windows (Python 3.12), and locally on Windows with Python 3.11: 1,107 tests.
- Six domain packs: 6/6 PASS.
- Synthetic portfolio of 300 specs (1,710 Test Cases), through every gate: the central expansion order goes from 1.12 MB to 31 KB, and dependencies cut between packets from 513 to 315 of 594. The payloads were written by a script. **No model took part**, so this measures size and correctness of the split, not the quality of the tests.
- The handoff read by Functional Test Executor is the same as in v2.9.0, apart from the version and the digests.

### Upgrade

See [the migration guide](../migrations/v2.10.0.md). More rules may be counted on the next run, so coverage can go down before it goes up.

### Known limits

- No large portfolio has been designed from start to end by a model. Only one packet ever was.
- A requirement without a code is listed for the reader. No gate refuses a suite that leaves it out.
- Parallel and sequential agents were not compared on packets.
- No live Azure DevOps organization, no local model and no second generating host was used.
- Readability was not measured with people.

## Português (Brasil)

**Portfólios grandes não precisam mais caber em um único contexto, regras param de escapar da contagem, e qualquer pessoa consegue ler o relatório.**

Sem mudança: os oito gates, as 17 dimensões de expansão, os comandos e o schema público (`2.2`). Na baseline congelada da v2.4.2, só mudaram os seis digests do `report.html`, porque a página foi redesenhada.

### Destaques

- **Um relatório que qualquer pessoa lê.** Ele abre com quantos testes foram projetados, quantos podem ser executados agora e o que espera por alguém. Cada teste é uma marca que abre seus passos. Primeiro vêm palavras comuns; códigos e números para a equipe de QA ficam recolhidos no fim. Claro e escuro, um único arquivo offline.
- **Funcionalidades relacionadas são projetadas juntas.** Em portfólios com mais de 120 requisitos, um pacote agora agrupa fontes que dependem umas das outras ou aplicam a mesma regra, e diz o motivo.
- **A segunda passada também é dividida.** Expansion e Procedures trabalham pacote por pacote, sem pular nenhuma dimensão. Um agente junta as partes com `pipeline.py expansion-merge` e as submete por todos os gates.
- **Regras que escapavam da contagem são encontradas:**
  - identificadores em tabelas Markdown (`| BR-01 | Regra |`) e seguidos de ponto (`RF-01. Título`);
  - uma segunda fonte que reutiliza um identificador: a regra dela é mantida com um nome qualificado.
- **O que o índice não consegue resolver é dito.** A ordem de trabalho do design lista fontes sem identificador, requisitos que têm nome e não têm código (OpenSpec), códigos como `R1` com o padrão a usar, identificadores citados e nunca definidos, e lacunas marcadas pelo autor (`[NEEDS CLARIFICATION]`, Spec Kit).
- **Um site:** <https://soturine.github.io/functional-test-designer/pt/>, em português e inglês, com um relatório de exemplo.

### Qualificação

- A suíte completa passa no CI em Ubuntu e Windows (Python 3.12) e, localmente, no Windows com Python 3.11: 1.107 testes.
- Seis pacotes de domínio: 6/6 PASS.
- Portfólio sintético de 300 specs (1.710 Test Cases), por todos os gates: a ordem central de expansão cai de 1,12 MB para 31 KB, e as dependências cortadas entre pacotes, de 513 para 315 em 594. O conteúdo foi escrito por um script. **Nenhum modelo participou**: isso mede o tamanho e a correção da divisão, não a qualidade dos testes.
- O handoff lido pela Functional Test Executor é o mesmo da v2.9.0, exceto pela versão e pelos digests.

### Atualização

Veja [o guia de migração](../migrations/v2.10.0.md). Mais regras podem ser contadas na próxima execução, então a cobertura pode cair antes de subir.

### Limites conhecidos

- Nenhum portfólio grande foi projetado do início ao fim por um modelo. Só um pacote foi.
- Um requisito sem código é listado para quem lê. Nenhum gate recusa uma suíte que o deixa de fora.
- Agentes em paralelo e em sequência não foram comparados em pacotes.
- Nenhuma organização real do Azure DevOps, nenhum modelo local e nenhum segundo host gerador foi usado.
- A legibilidade não foi medida com pessoas.
