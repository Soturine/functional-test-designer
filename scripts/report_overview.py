"""The first screen of the HTML report, in words a person outside the QA team understands.

What was designed, what can be run now and what waits for a decision. It only rephrases what the
suite already records: every count comes from the published cases, questions and findings, and the
exact code stays in each badge's title and in the glossary.
"""
from __future__ import annotations

import hashlib
import base64
from collections import Counter
from html import escape
from pathlib import Path
from typing import Any

ASSETS = Path(__file__).resolve().parent / "assets"

TEXT: dict[str, dict[str, str]] = {
    "en": {
        "designed_one": "1 test was designed", "designed": "{n} tests were designed",
        "from_one": "from 1 rule of the product.", "from": "from {n} rules of the product.",
        "ready_all": "All of them can be run now.", "ready_none": "None of them can be run yet.",
        "ready_one": "1 can be run now.", "ready": "{n} can be run now.",
        "lead": "Each test says what to do, step by step, and what should happen. They come only from the documents "
                "that were selected. Nothing here has been run yet: this is the plan, not the result.",
        "map": "Each square is one test. Select it to read the steps.",
        "next": "What needs you", "nothing": "Nothing is waiting for a decision.",
        "blocking": "Questions that stop some tests",
        "blocking_help": "The documents do not say what should happen. Someone who knows the product has to answer.",
        "open": "Questions that can wait",
        "open_help": "The tests can be run, but the answer would make them more precise.",
        "review": "Tests to read before running", "review_help": "The idea is right, but a detail is uncertain or missing.",
        "blocked": "Tests that cannot be run yet",
        "blocked_help": "They depend on data, access, equipment or a decision that is not available.",
        "finding": "Points where the sources disagree",
        "finding_help": "For example, the product does one thing and the rule says another. Decide which one is right.",
        "see": "See", "numbers": "All the numbers", "deep": "For the QA team",
        "theme": "Theme", "auto": "Same as device", "light": "Light", "dark": "Dark", "skip": "Skip to the tests",
        "filter": "Filter", "shown": "tests",
    },
    "pt": {
        "designed_one": "1 teste foi criado", "designed": "{n} testes foram criados",
        "from_one": "a partir de 1 regra do produto.", "from": "a partir de {n} regras do produto.",
        "ready_all": "Todos já podem ser executados.", "ready_none": "Nenhum pode ser executado ainda.",
        "ready_one": "1 já pode ser executado.", "ready": "{n} já podem ser executados.",
        "lead": "Cada teste diz o que fazer, passo a passo, e o que deve acontecer. Eles vêm somente dos documentos "
                "selecionados. Nada aqui foi executado ainda: este é o plano, não o resultado.",
        "map": "Cada quadrado é um teste. Selecione para ler os passos.",
        "next": "O que precisa de você", "nothing": "Nada está esperando uma decisão.",
        "blocking": "Perguntas que travam alguns testes",
        "blocking_help": "Os documentos não dizem o que deve acontecer. Alguém que conhece o produto precisa responder.",
        "open": "Perguntas que podem esperar",
        "open_help": "Os testes podem ser executados, mas a resposta os deixaria mais precisos.",
        "review": "Testes para ler antes de executar", "review_help": "A ideia está certa, mas um detalhe é incerto ou está faltando.",
        "blocked": "Testes que ainda não podem ser executados",
        "blocked_help": "Dependem de dados, acesso, equipamento ou de uma decisão que não está disponível.",
        "finding": "Pontos em que as fontes discordam",
        "finding_help": "Por exemplo, o produto faz uma coisa e a regra diz outra. Decida qual está certa.",
        "see": "Ver", "numbers": "Todos os números", "deep": "Para a equipe de QA",
        "theme": "Tema", "auto": "Igual ao aparelho", "light": "Claro", "dark": "Escuro", "skip": "Ir para os testes",
        "filter": "Filtrar", "shown": "testes",
    },
}
PLAIN: dict[str, dict[str, str]] = {
    "en": {"READY": "Can be run", "NEEDS_REVIEW": "Read first", "EXPLORATORY": "Exploration", "BLOCKED": "Cannot run yet",
           "BLOCKED_REQUIREMENT": "Waits for a rule", "BLOCKED_IMPLEMENTATION_GAP": "Not built yet",
           "BLOCKED_ENVIRONMENT": "Waits for an environment", "BLOCKED_TEST_DATA": "Waits for data",
           "BLOCKED_EXTERNAL_DEPENDENCY": "Waits for another system",
           "CRITICAL": "Critical", "HIGH": "High priority", "MEDIUM": "Medium priority", "LOW": "Low priority",
           "ACCEPTANCE": "Product rule", "REGRESSION": "Regression", "DERIVED": "Derived from a rule",
           "CHARACTERIZATION": "How it works today", "E2E": "Whole journey"},
    "pt": {"READY": "Pode executar", "NEEDS_REVIEW": "Ler antes", "EXPLORATORY": "Exploração", "BLOCKED": "Ainda não executa",
           "BLOCKED_REQUIREMENT": "Espera uma regra", "BLOCKED_IMPLEMENTATION_GAP": "Ainda não construído",
           "BLOCKED_ENVIRONMENT": "Espera um ambiente", "BLOCKED_TEST_DATA": "Espera dados",
           "BLOCKED_EXTERNAL_DEPENDENCY": "Espera outro sistema",
           "CRITICAL": "Crítica", "HIGH": "Prioridade alta", "MEDIUM": "Prioridade média", "LOW": "Prioridade baixa",
           "ACCEPTANCE": "Regra do produto", "REGRESSION": "Regressão", "DERIVED": "Derivado de uma regra",
           "CHARACTERIZATION": "Como funciona hoje", "E2E": "Jornada completa"},
}


def _language(language: str) -> str:
    return language if language in TEXT else "en"


def plain(code: str, language: str) -> str:
    """The everyday name of a status, priority or basis; an unknown code is shown as it is."""
    return PLAIN[_language(language)].get(code, code)


def asset(name: str) -> str:
    return (ASSETS / name).read_text(encoding="utf-8").replace("\r\n", "\n")


def pin(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii") + "'"


def tone(status: str) -> str:
    return "blocked" if status.startswith("BLOCKED") else {
        "READY": "ready", "NEEDS_REVIEW": "review"}.get(status, "explore")


def dots(cases: list[dict[str, Any]], css: str) -> str:
    """One mark per test. A pointer shortcut only: the same tests are in the list, with names."""
    return f'<div class="{css}" aria-hidden="true">' + "".join(
        f'<i class="{tone(case["status"])}" data-case="{escape(case["id"], quote=True)}" '
        f'title="{escape(case["id"] + ": " + case["title"], quote=True)}"></i>' for case in cases) + "</div>"


def hero(cases: list[dict[str, Any]], rules: int, questions: list[dict[str, Any]], findings: list[dict[str, Any]],
         language: str) -> str:
    t = TEXT[_language(language)]
    count = Counter(tone(case["status"]) for case in cases)

    def say(key: str, number: int) -> str:
        return escape((t[key + "_one"] if number == 1 else t[key]).format(n=number))
    ready = (escape(t["ready_all"]) if cases and count["ready"] == len(cases) else
             escape(t["ready_none"]) if not count["ready"] else say("ready", count["ready"]))
    blocking = sum(bool(q.get("blocking")) for q in questions)
    rows = [("blocking", blocking, 'href="#questions"'), ("finding", len(findings), 'href="#findings"'),
            ("blocked", count["blocked"], 'href="#test-cases" data-status="BLOCKED"'),
            ("review", count["review"], 'href="#test-cases" data-status="NEEDS_REVIEW"'),
            ("open", len(questions) - blocking, 'href="#questions"')]
    todo = "".join(
        f'<li><a {target}><b>{number}</b><span><strong>{escape(t[key])}</strong>'
        f'<span>{escape(t[key + "_help"])}</span></span></a></li>'
        for key, number, target in rows if number) or f'<li class="calm">{escape(t["nothing"])}</li>'
    return (f'<div class="hero"><div class="say"><h1><span>{say("designed", len(cases))} {say("from", rules)}</span> '
            f'<span>{ready}</span></h1><p class="lead">{escape(t["lead"])}</p></div>'
            f'<div class="need"><h2>{escape(t["next"])}</h2><ul>{todo}</ul></div>'
            f'<div class="wall">{dots(cases, "map few" if len(cases) <= 40 else "map")}<p class="hint">{escape(t["map"])}</p></div></div>')


def text(key: str, language: str) -> str:
    return escape(TEXT[_language(language)][key])
