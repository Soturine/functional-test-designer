#!/usr/bin/env python3
"""Stage B: expand each frozen test intent into an executable procedure, then classify
human readiness and automation separately.

READY never requires fabricated literal data: deterministic semantic fixtures
(`USER_ROLE_A`, `ENTITY_ACTIVE_A`, `ACCOUNT_B`) are executable when their properties are
clear. A Test Case needs review only when a material unknown remains.
"""

from __future__ import annotations

import re
from typing import Any

from common import text, StageError, grounded_alignment, locale_language, normalize, opposite_wording, similarity
from design import check_locale, unknown_keys


SUITABILITY = ("HIGH", "MEDIUM", "LOW", "MANUAL_ONLY")
LAYERS = ("UI", "API", "SERVICE", "INTEGRATION", "HARDWARE", "MIXED")
TOOL_HINTS = ("PLAYWRIGHT", "API_TEST", "TESTSPRITE", "PYTEST", "OTHER", "NONE")
# Unknowns that stop a human from executing or judging the test.
MATERIAL_UNKNOWNS = {
    "MISSING_ORACLE": ("NEEDS_REVIEW", "NEEDS_POLICY"),
    "AMBIGUOUS_POLICY": ("NEEDS_REVIEW", "NEEDS_POLICY"),
    "UNRESOLVED_PERMISSION": ("NEEDS_REVIEW", "NEEDS_POLICY"),
    "MISSING_EXECUTION_SURFACE": ("NEEDS_REVIEW", "NEEDS_ENVIRONMENT"),
    "UNKNOWN_SETUP_PATH": ("NEEDS_REVIEW", "NEEDS_FIXTURE"),
    "EXTERNAL_DEPENDENCY_UNAVAILABLE": ("BLOCKED_EXTERNAL_DEPENDENCY", "BLOCKED_EXTERNAL_DEPENDENCY"),
}
# Unknowns that only affect automation; a human tester can still run the case.
AUTOMATION_UNKNOWNS = {
    "MISSING_FIXTURE": "NEEDS_FIXTURE",
    "MISSING_SELECTOR": "NEEDS_SELECTOR",
    "MISSING_ENVIRONMENT": "NEEDS_ENVIRONMENT",
}
READINESS_ORDER = (
    "BLOCKED_EXTERNAL_DEPENDENCY", "NEEDS_POLICY", "NEEDS_ENVIRONMENT", "NEEDS_FIXTURE",
    "NEEDS_SELECTOR",
)
PROCEDURE_KEYS = {"procedures", "execution_plan", "variant_matrices"}
PROCEDURE_FIELDS = {
    "test", "preconditions", "test_data", "steps", "postconditions", "cleanup", "oracle_step",
    "single_step_reason", "unknowns", "automation", "notes", "evidence_refs", "execution_variants",
    "request_contract", "restoration", "claim_steps", "oracle_alignment",
}
# How a case can be executed beyond its default surface (e.g. the same flow through a real
# device); used to place the one Test Case in more execution views, never to clone it.
EXECUTION_VARIANT_KINDS = ("PHYSICAL_DEVICE", "SIMULATED_DEVICE", "MANUAL_FIELD")
# The request a load/concurrency experiment repeats, described without tool syntax.
REQUEST_CONTRACT_FIELDS = ("method", "endpoint", "parameters", "body", "fixture_pool", "varies", "measurements")
REQUEST_CONTRACT_REQUIRED = ("method", "endpoint", "measurements")
TOOL_SYNTAX = re.compile(
    r"\b(?:curl\s+-|http\.(?:get|post|put|patch|delete)\s*\(|k6\s+run|jmeter\s+-|locust\s+-|"
    r"artillery\s+run|ab\s+-[nc]|wrk\s+-[tcd])", re.IGNORECASE)
STATE_CONTRACTS = ("SELF_CLEANING", "REQUIRES_FIXTURE_RESET")
# v2.8.0 (DF-06): who restores what, typed. A filled `cleanup` is not proof that the case owns its
# restoration: "reset the shared seed database" is a harness reset. Optional and additive: the
# legacy two-value state_contract is still emitted, derived from it.
RESTORATIONS = {
    "READ_ONLY": "SELF_CLEANING",                  # changes nothing; nothing to restore
    "SELF_CLEANING": "SELF_CLEANING",              # the case's own cleanup undoes its own changes
    "REQUIRES_FIXTURE_RESET": "REQUIRES_FIXTURE_RESET",  # a shared harness reset before the next case
    "ISOLATED_DATABASE": "REQUIRES_FIXTURE_RESET",   # runs against a disposable database
    "EXTERNAL_STATE": "REQUIRES_FIXTURE_RESET",      # state outside the system under test (device, partner)
}
# Words that talk about an outcome without saying what it is. An expected result made only of
# these (plus function words) carries no oracle: "an observable result on the affected resource".
_META_OUTCOME = {
    "result", "resul", "outco", "resou", "recur", "syste", "siste", "behav", "behavi", "comport", "data", "dado",
    "dato", "recor", "regis", "item", "iten", "state", "estad", "respo", "opera", "affec", "afeta", "afect",
    "obser", "visib", "visív", "expec", "esper", "corre", "valid", "válid", "appro", "adequ", "value", "valor",
    "relev", "prope", "entit", "entid", "objec", "objet", "eleme", "actio", "ação", "acció", "chang", "mudan",
    "cambi", "effec", "efeit", "efect", "outpu", "saída", "salid", "targe", "alvo", "objetiv", "shown", "displ",
    "prese", "retur", "happe", "occur", "appli", "updat", "refle", "exibi", "mostr", "apres", "retor", "atual",
    "alter", "aplic", "ocorr", "the", "and", "with", "for", "its", "are", "was", "were", "has", "have", "been",
    "into", "from", "that", "this", "não", "uma", "com", "são", "fica", "ficam", "como", "pelo", "pela", "para",
    "sobre", "esta", "está", "every", "each", "all", "todo", "toda", "after", "após", "then", "some", "any",
    "algum", "qualq", "del", "los", "las", "una", "est",
}
# Literals a designed oracle may state: a quoted message, a number, a code. Fixture-shaped
# names (USER_A, ORDER_1) are excluded: stages may legitimately rename semantic fixtures.
ORACLE_NUMBER = re.compile(r"(?<![\w+-])[+-]?\d+(?:[.,]\d+)?(?!\w)")
ORACLE_LITERAL = re.compile(r'"[^"]+"|“[^”]+”|' + ORACLE_NUMBER.pattern + r'|\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b')
TRUNCATED = re.compile(
    r"(?:\b(?:and|or|the|of|to|with|e|ou|de|do|da|com|para|que|y|o|del|con)|[,:;(\-])\s*$|\.\.\.\s*$|…\s*$",
    re.IGNORECASE)
BOILERPLATE_ORACLE_LIMIT = 3


def _outcome_stems(text: str) -> set[str]:
    stems = set()
    for word in re.findall(r"[a-zà-ÿ]+", str(text).lower()):
        if len(word) < 3:
            continue
        if len(word) > 4 and word.endswith("s"):
            word = word[:-1]
        stems.add(word[:5])
    return stems


def semantically_empty(expected: str, fixtures: set[str]) -> bool:
    """True when an expected result names no specific thing: no content word beyond talk about
    'a result', no literal, no fixture."""
    if ORACLE_LITERAL.search(expected) or any(name in expected for name in fixtures):
        return False
    return not (_outcome_stems(expected) - _META_OUTCOME)


def malformed_prose(text: str) -> bool:
    """Cut-off or unbalanced prose: a trailing connector or ellipsis, or unmatched brackets/quotes."""
    if not text:
        return False
    if TRUNCATED.search(text):
        return True
    text = _INTERVAL.sub(" ", _INCH.sub(" ", text))  # [1, 10) and 5" are notation, not unbalanced prose
    return any(text.count(a) != text.count(b) for a, b in ("()", "[]", "{}")) or text.count('"') % 2 == 1


_INTERVAL = re.compile(r"[\[(]\s*-?\d+(?:[.,]\d+)?\s*[,;]\s*-?\d+(?:[.,]\d+)?\s*[\])]")
_INCH = re.compile(r"(?<=\d)\"(?=\s|$|[.,;])")


# A step performed on behalf of a fixture actor ("As USER_A, ...", "Como USER_A, ...").
ACTING_FIXTURE = re.compile(
    r"^\s*(?:As|Como)\s+(?:(?:the|o|a|os|as|el|la)\s+)?([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b")
# Load experiments against a request surface must say which request they repeat.
LOAD_TYPES = {"PERFORMANCE", "CONCURRENCY", "RACE_CONDITION"}
REQUEST_LAYERS = {"API", "INTEGRATION"}
# A request the procedure already names (an HTTP method or a resource path): evidence exists,
# so its contract must travel with the case.
NAMED_REQUEST = re.compile(r"\b(?:GET|POST|PUT|PATCH|DELETE)\b|(?<![\w/])/[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-{}.]*)*")


def state_contract(cleanup: list[str], restoration: str | None = None) -> str:
    """Who restores state after the case: its own cleanup steps, or a harness that resets
    the fixtures its test_data declares before the next case. A declared `restoration` decides;
    without one (pre-2.8 procedures) the presence of cleanup steps does, as before."""
    if restoration in RESTORATIONS:
        return RESTORATIONS[restoration]
    return STATE_CONTRACTS[0] if cleanup else STATE_CONTRACTS[1]


def check_restoration(raw: Any, cleanup: list[str], label: str, errors: list[str]) -> str | None:
    restoration = _text(raw) or None
    if restoration is None:
        return None
    if restoration not in RESTORATIONS:
        errors.append(f"{label} restoration must be one of {sorted(RESTORATIONS)}")
    elif restoration == "SELF_CLEANING" and not cleanup:
        errors.append(f"{label} restoration SELF_CLEANING needs the cleanup steps that undo the case's own changes")
    elif restoration == "READ_ONLY" and cleanup:
        errors.append(f"{label} restoration READ_ONLY changes nothing, yet lists cleanup; say what the case changes "
                      "and choose SELF_CLEANING, REQUIRES_FIXTURE_RESET, ISOLATED_DATABASE or EXTERNAL_STATE")
    return restoration


def check_claim_steps(raw: Any, test: dict[str, Any], steps: list[dict[str, Any]],
                      label: str, errors: list[str]) -> dict[str, int]:
    """Optional `{claim: step}`: the step that actually observes each claim of a multi-claim case
    (by default every claim is credited to the oracle step). The agent decides which step observes
    what; the runtime checks the claim is the case's and the step exists."""
    if raw in (None, {}):
        if test.get("consolidation"):
            errors.append(f"{label} is consolidated: claim_steps must map every claim to its own step")
        return {}
    if not isinstance(raw, dict):
        errors.append(f"{label} claim_steps maps each claim id to the step that observes it")
        return {}
    result = {}
    ids = dict(zip(test.get("claim_keys") or [], test.get("claims", [])))  # the agent writes its own keys
    for claim, step in raw.items():
        claim = ids.get(claim, claim)
        if claim not in test.get("claims", []):
            errors.append(f"{label} claim_steps names {claim!r}, which is not a claim of the case {test.get('claims', [])}")
        elif not (type(step) is int and 1 <= step <= len(steps)):
            errors.append(f"{label} claim_steps {claim} names step {step!r}, outside the procedure (1-{len(steps)})")
        elif not steps[step - 1].get("expected_result"):
            errors.append(f"{label} claim_steps {claim} names step {step}, which has no expected result")
        else:
            result[claim] = step
    if test.get("consolidation"):  # front T: every check of a consolidated case keeps its own verdict
        missing = [claim for claim in test.get("claims", []) if claim not in result]
        steps_used = list(result.values())
        if missing:
            errors.append(f"{label} is consolidated: claim_steps must map every claim to its own step (missing {missing})")
        elif len(set(steps_used)) != len(steps_used):
            errors.append(f"{label} is consolidated: two claims share one step, so their verdicts cannot be told apart; "
                          "give each claim its own observing step")
    return result


# Unknowns that honestly explain why a procedure cannot cite its execution path yet.
PATH_UNKNOWNS = {"MISSING_EXECUTION_SURFACE", "UNKNOWN_SETUP_PATH"}

GENERIC_PRECONDITION = re.compile(
    r"^\s*(?:preconditions? for|pr[eé]-?condi[cç][oõ]es? para|precondiciones? para)\b|"
    r"\b(?:as applicable|conforme aplic[aá]vel|se aplic[aá]vel)\b",
    re.IGNORECASE,
)
PLACEHOLDER = re.compile(r"<[^>]+>|\bTBD\b|\bXXX\b|\?\?\?|\ba definir\b", re.IGNORECASE)
_VAGUE_CLAUSE = (
    r"(?:access|open|enter|log into) the (?:system|application|app|platform)|"
    r"(?:perform|execute|do|complete) the (?:operation|action|process|procedure|task)|"
    r"(?:validate|verify|check|confirm) (?:it|this|that|everything|the result)|"
    r"(?:check|verify|see) (?:if|whether) it (?:worked|works|succeeded)|"
    r"(?:continue|proceed with|follow) the (?:flow|process)|"
    r"do (?:everything|all) (?:required|necessary|needed)|"
    r"acess(?:ar|e) o (?:sistema|aplicativo)|"
    r"(?:realiz|execut|efetu|faz|fa[cç])(?:ar|e|er|a) a (?:opera[cç][aã]o|a[cç][aã]o|tarefa)|"
    r"(?:valid|verific|confirm)(?:ar|e|ue) (?:isso|tudo|o resultado)|"
    r"verifi(?:car|que) se (?:funcionou|deu certo)|"
    r"(?:continu|sig)(?:ar|e|a) o fluxo|"
    r"fa(?:zer|[cç]a) tudo (?:o )?que (?:for )?(?:necess[aá]rio|preciso)"
)
ABSTRACT_ACTION = re.compile(
    r"\b(?:execute|perform|carry out|complete) (?:the )?(?:action|operation|process|flow|scenario) "
    r"(?:described|indicated|applicable|appropriate|under test|in the objective)\b|"
    r"\b(?:proceed|continue) (?:as|when) applicable\b|\buse the (?:appropriate|correct) (?:item|record|option)\b|"
    r"\b(?:executar|realizar|acionar|efetuar) (?:a|o) (?:a[cç][aã]o|opera[cç][aã]o|processo|fluxo|cen[aá]rio) "
    r"(?:descrit[oa]|indicad[oa]|aplic[aá]vel|adequad[oa]|em teste|do objetivo)\b|"
    r"\b(?:prosseguir|continuar) conforme (?:necess[aá]rio|aplic[aá]vel)\b|"
    r"\bvalidar que funcionou\b|\bvalidate that it worked\b|"
    # A whole step made only of clauses that name no actor, target or observable:
    # "access the system", "perform the operation", "validate it", "check if it worked",
    # "continue the flow", "do everything required" — alone or chained ("access the
    # system and perform the operation"). Anchored to the full step, so concrete steps
    # that merely start with the same verb are untouched.
    r"^\s*(?:" + _VAGUE_CLAUSE + r")(?:(?:\s*(?:,|;|\band\b|\bthen\b|\bdepois\b|\bent[aã]o\b|\be\b|\by\b|\bluego\b)\s*)+(?:"
    + _VAGUE_CLAUSE + r"))*\s*[.!]?\s*$",
    re.IGNORECASE,
)
ABSTRACT_OBSERVATION = re.compile(
    r"\bthe (?:step|flow|next step) (?:becomes|remains|is) available\b|\bworks as expected\b|"
    r"\bfunciona (?:conforme|como) (?:esperado|o esperado)\b|\b(?:a etapa|o fluxo) (?:fica dispon[ií]vel|segue normalmente)\b|"
    r"\bcomportamento esperado\b|\bexpected behaviou?r\b|"
    r"^\s*(?:it works|it worked|success(?:ful)?|ok|done|funciona|funcionou|deu certo|sucesso)\s*[.!]?\s*$",
    re.IGNORECASE,
)
# An expected result that only restates that the action happened observes nothing:
# "the request is sent", "a resposta é recebida", "o envio é processado".
ACTION_ECHO = re.compile(
    r"^\s*(?:(?:the|a|o|os|as|la|el|las|los|both|all|as duas|os dois|todas as|todos os)\s+)?"
    r"(?:\w+\s+)?(?:request|response|submission|query|call|message|attempt|save|write|"
    r"requisi[cç][aã]o|requisi[cç][oõ]es|resposta|respostas|solicita[cç][aã]o|solicita[cç][oõ]es|envio|consulta|"
    r"grava[cç][aã]o|tentativa|mensagem|chamada|petici[oó]n|respuesta|solicitud|consulta)s?\s+"
    r"(?:is |are |was |were |é |são |foi |foram |fica |ficam |es |son |fue )?"
    r"(?:sent|received|processed|submitted|executed|attempted|made|done|answered|delivered|"
    r"arrives?(?: together)?|enviad[oa]s?|recebid[oa]s?|processad[oa]s?|submetid[oa]s?|executad[oa]s?|"
    r"tentad[oa]s?|feit[oa]s?|respondid[oa]s?|entregue?s?|cheg(?:a|am)(?: junt[oa]s)?|recibid[oa]s?|"
    r"procesad[oa]s?|enviad[oa]s?)\b[^.;]{0,25}[.!]?\s*$|"
    r"^\s*(?:the |o |a )?(?:form|system|formul[aá]rio|sistema)\s+(?:processes|receives|processa|recebe)\s+"
    r"(?:the |a |o )?(?:attempt|submission|request|tentativa|envio|requisi[cç][aã]o)\s*[.!]?\s*$",
    re.IGNORECASE,
)
# "X is shown or access is denied": two different outcomes offered as the oracle.
ALTERNATIVE_OUTCOMES = re.compile(
    r"\b(?:is|are|becomes?|shows?|displays?|accepts?|opens?|é|são|fica|ficam|exibe|mostra|aceita|abre)\b"
    r"[^.;]{0,60}?\s(?:or|ou)\s+(?:(?:the|a|o|os|as)\s+)?[^.;]{0,30}?\b"
    r"(?:is|are|shows?|displays?|denies|denied|rejects?|rejected|opens?|é|são|fica|ficam|exibe|mostra|"
    r"nega|negad[oa]|recusa|recusad[oa]|abre)\b",
    re.IGNORECASE,
)
# Semantic fixtures (ACTOR_A, ENTITY_ACTIVE_A, DEVICE_B) must be described in test_data.
FIXTURE_NAME = re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]*[A-Z0-9]\b")
# The fixture naming convention: a role or entity plus a short instance suffix
# (USER_A, ORDER_B, DEVICE_1, PAYMENT_CAPTURED_100, EMAIL_NEW). Such a name is always a
# fixture, even when the same token happens to appear in code or existing tests.
FIXTURE_SHAPE = re.compile(r"_(?:[A-Z]|\d{1,4}|NEW|NOVO|NOVA|NUEVO|NUEVA)$")
ACTION_VERB = re.compile(
    r"\b(?:access|open|search|locate|select|enter|provide|scan|read|confirm|submit|consult|click|"
    r"verify|review|choose|cancel|finalize|save|filter|export|move|pass|start|log in|"
    r"acess|abr|pesquis|localiz|selecion|inform|fornec|confirm|envi|consult|clic|verific|"
    r"revis|escolh|cancel|finaliz|salv|filtr|export|mov|inici|autentic|reconhe[cç])\w*\b|"
    r"\b(?:ler|l[eê]|leia|lendo|passar|passe|passa)\b",
    re.IGNORECASE,
)
SEQUENCE_MARKER = re.compile(
    r"(?:;|\s(?:>|→)\s|\b(?:then|and then|next|after that|depois|e depois|em seguida|e ent[aã]o|ap[oó]s isso)\b)",
    re.IGNORECASE,
)
AUTH_ONLY = re.compile(
    r"^\s*(?:autentic\w*|fa[cç]a login|fazer login|efetuar login|entrar no (?:sistema|aplicativo)|"
    r"logar|log in|sign in|authenticate|iniciar sess[aã]o|iniciar sesi[oó]n)\b[^,;]{0,60}$",
    re.IGNORECASE,
)
AUTH_WORDS = re.compile(r"\b(?:login|autentic|authentic|sign in|senha|password|credencia|credential|sess[aã]o|session)", re.IGNORECASE)
# A step that deliberately changes the environment or suppresses a physical signal to
# create a test condition. How to do that is never invented: the step needs evidence that
# supports it (an evidence_ref whose `supports` lists the step), or the procedure keeps
# the scenario and declares UNKNOWN_SETUP_PATH / MISSING_EXECUTION_SURFACE.
ENVIRONMENT_CONTROL = re.compile(
    r"\b(?:restart|reboot|stop|kill|shut\s*down|power\s*(?:off|down|cycle)|unplug|disconnect|interrupt|"
    r"take\s+down|bring\s+down|throttle|cover|shield|obstruct|block|suppress|jam|"
    r"reinici\w*|deslig\w*|derrub\w*|desconect\w*|interromp\w*|par(?:ar|e)|mat(?:ar|e)|"
    r"cobr(?:ir|a)|blind\w*|obstru\w*|bloque\w*|suprim\w*|impe[cç]\w*|deten\w*|apag(?:ar|ue|a)|cubr\w*|tap(?:ar|e))\b"
    r"[^.;:]{0,50}?\b(?:service|server|process|daemon|worker|container|database|db|broker|queue|network|"
    r"connection|link|power|device|hardware|sensor|reader|antenna|scanner|printer|terminal|signal|tag|label|"
    r"servi[cç]o|servidor|processo|cont[eê]iner|banco(?: de dados)?|fila|rede|conex[aã]o|liga[cç][aã]o|energia|"
    r"dispositivo|equipamento|sensor|leitor|antena|impressora|terminal|sinal|etiqueta|"
    r"servicio|red|conexi[oó]n|equipo|lector|se[nñ]al|base de datos|cola)s?\b|"
    # the same manipulation phrased object-first: "with the label covered", "rede desconectada"
    r"\b(?:service|server|process|container|database|network|connection|power|device|sensor|reader|antenna|"
    r"scanner|signal|tag|label|servi[cç]o|servidor|processo|banco|rede|conex[aã]o|energia|dispositivo|"
    r"equipamento|leitor|antena|sinal|etiqueta|servicio|red|lector|se[nñ]al)s?\b[^.;:]{0,20}?\b"
    r"(?:covered|shielded|blocked|obstructed|disconnected|unplugged|powered (?:off|down)|stopped|killed|"
    r"cobert[oa]s?|blindad[oa]s?|obstru[ií]d[oa]s?|bloquead[oa]s?|desconectad[oa]s?|desligad[oa]s?|"
    r"parad[oa]s?|derrubad[oa]s?|cubiert[oa]s?|apagad[oa]s?|detenid[oa]s?)\b",
    re.IGNORECASE,
)
_COMPARATOR = (
    r"(?:<=|>=|<|>|≤|≥|at most|at least|up to|within|under|below|above|less than|more than|no more than|"
    r"em at[eé]|at[eé]|no m[aá]ximo|no m[ií]nimo|pelo menos|menos de|mais de|dentro de|inferior a|superior a|"
    r"abaixo de|acima de|hasta|en menos de|como m[aá]ximo|como m[ií]nimo|al menos|m[aá]s de|por debajo de|por encima de)"
)
_LOAD_UNIT = (
    r"(?:ms|milliseconds?|milissegundos?|s|sec|seconds?|seg|segundos?|min|minutes?|minutos?|"
    r"(?:requests?|req|requisi[cç][oõ]es|events?|eventos|messages?|mensagens|reads?|readings?|leituras|"
    r"transactions?|transa[cç][oõ]es|transacciones|operations?|opera[cç][oõ]es|operaciones|calls?|chamadas|"
    r"llamadas|solicitudes|peticiones)\s*(?:/|per|por)\s*"
    r"(?:s|sec|second|segundo|min|minute|minuto)|rps|tps|qps|"
    r"(?:concurrent|simultaneous) (?:users?|sessions?|connections?)|"
    r"(?:usu[aá]rios|sess[oõ]es|conex[oõ]es|sesiones|conexiones) (?:simult[aâ]ne[oa]s|concorrentes|concurrentes))"
)
# A pass/fail load, latency or capacity threshold asserted in an expected result.
LOAD_THRESHOLD = re.compile(
    _COMPARATOR + r"\s*(?P<number>\d+(?:[.,]\d+)?)\s*" + _LOAD_UNIT + r"(?![\w/])",
    re.IGNORECASE,
)
INDEPENDENT_VARIANTS = re.compile(
    r"\b(?:separately|execute separately|valid and invalid|each variant|repeat for each|"
    r"cada variante|v[aá]lido e inv[aá]lido|separadamente|repetir para cada)\b",
    re.IGNORECASE,
)


_text = text  # one shared helper (common.text)

# T07: people need more than a fixture's name. Who runs the suite comes from the profile's modality.
from profiles import HUMAN_MODALITIES  # noqa: E402


def check_fixture_details(row: dict[str, Any], label: str, locale: str, errors: list[str]) -> dict[str, Any]:
    """The optional details of one test_data row, checked for structure only: what the fixture is,
    what it must satisfy, how a person finds or prepares one, and how it differs from the case's
    other fixtures. Their meaning is the agent's, from the sources; absent fields stay absent."""
    details: dict[str, Any] = {}
    for field in ("entity", "how_to_obtain"):
        if row.get(field) in (None, ""):
            continue
        value = _text(row[field])
        if not isinstance(row[field], str) or not value:
            errors.append(f"{label} {field} must be text")
            continue
        if PLACEHOLDER.search(value):
            errors.append(f"{label} {field} is a placeholder; state it from the sources or declare MISSING_FIXTURE")
        check_locale(f"{label}.{field}", value, locale, errors)
        details[field] = value
    if row.get("eligibility") not in (None, []):
        items = row["eligibility"]
        if not isinstance(items, list) or not all(isinstance(i, str) and _text(i) for i in items):
            errors.append(f"{label} eligibility must be a list of conditions")
        else:
            details["eligibility"] = [_text(i) for i in items]
            for condition in details["eligibility"]:
                check_locale(f"{label}.eligibility", condition, locale, errors)
    if row.get("differs_from") not in (None, []):
        items = row["differs_from"]
        if not isinstance(items, list) or not all(isinstance(i, dict) and _text(i.get("name"))
                                                  and _text(i.get("difference")) for i in items):
            errors.append(f"{label} differs_from rows require name and difference")
        else:
            details["differs_from"] = [{"name": _text(i["name"]), "difference": _text(i["difference"])}
                                       for i in items]
            for other in details["differs_from"]:
                check_locale(f"{label}.differs_from", other["difference"], locale, errors)
    return details


def check_fixture_coverage(rows: list[dict[str, Any]], unknowns: list[dict[str, Any]],
                           profile: dict[str, Any] | None, label: str, errors: list[str]) -> None:
    """A difference names another fixture of the same case. When people run the suite, every fixture
    says how to find or prepare it, an entity says what it must satisfy, and fixtures of the same
    entity say how they differ; a fixture no source lets the agent describe is declared as a
    MISSING_FIXTURE unknown naming it, never invented."""
    names = {row["name"] for row in rows}
    for row in rows:
        for other in row.get("differs_from", []):
            if other["name"] == row["name"] or other["name"] not in names:
                errors.append(f"{label} test data {row['name']!r} differs_from names {other['name']!r}, "
                              "which is not another fixture of this case")
    modality = (profile or {}).get("modality")
    if modality not in HUMAN_MODALITIES:
        return
    pending = " ".join(u["detail"] for u in unknowns if u["kind"] == "MISSING_FIXTURE")
    by_entity: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(row['name'])}(?![A-Za-z0-9_])", pending):
            continue
        if not row.get("how_to_obtain"):
            errors.append(f"{label} test data {row['name']!r}: people run this suite ({modality}); say how to find or "
                          "prepare it (how_to_obtain), or declare a MISSING_FIXTURE unknown naming it")
        if row.get("entity"):
            if not row.get("eligibility"):
                errors.append(f"{label} test data {row['name']!r} is an existing {row['entity']!r}; state what it must "
                              "satisfy to be usable (eligibility)")
            by_entity.setdefault(" ".join(row["entity"].lower().split()), []).append(row)
    for group in by_entity.values():
        if len(group) > 1:
            for row in group:
                if not row.get("differs_from"):
                    errors.append(f"{label} test data {row['name']!r} shares its entity with "
                                  f"{[r['name'] for r in group if r is not row]}; say how they differ (differs_from)")


# Literal technical content in a step (paths, query strings, inline JSON, code identifiers
# such as reader_name) is data, not actions: it must not be counted as verbs or separators.
_LITERAL = re.compile(r"\S*[/=]\S*|\{[^{}]*\}|\[[^\[\]]*\]|`[^`]*`|\"[^\"]*\"|\b\w*_\w*\b")


def compressed_action(action: str) -> bool:
    """One written action that hides a multi-action sequence."""
    prose = _LITERAL.sub(" ", action)
    verbs = ACTION_VERB.findall(prose)
    markers = SEQUENCE_MARKER.findall(prose)
    commas = prose.count(",")
    return (len(verbs) >= 3 and (markers or commas >= 2)) or (len(verbs) >= 2 and len(markers) >= 1)


def hidden_subtest(action: str) -> bool:
    return bool(INDEPENDENT_VARIANTS.search(action))


def classify(unknowns: list[dict[str, Any]], suitability: str, basis: str, blocking_question: bool) -> dict[str, Any]:
    """Derive execution status and automation readiness from material unknowns only."""
    kinds = [str(item["kind"]) for item in unknowns]
    material = [kind for kind in kinds if kind in MATERIAL_UNKNOWNS]
    if basis == "EXPLORATORY":
        status = "EXPLORATORY"
    elif "EXTERNAL_DEPENDENCY_UNAVAILABLE" in material:
        status = "BLOCKED_EXTERNAL_DEPENDENCY"
    elif material or blocking_question:
        status = "NEEDS_REVIEW"
    else:
        status = "READY"
    readiness_values = [MATERIAL_UNKNOWNS[kind][1] for kind in material]
    readiness_values += [AUTOMATION_UNKNOWNS[kind] for kind in kinds if kind in AUTOMATION_UNKNOWNS]
    if suitability == "MANUAL_ONLY":
        automation_readiness = "NOT_APPLICABLE"
    elif basis == "EXPLORATORY":
        automation_readiness = "NEEDS_POLICY"
    else:
        automation_readiness = next((value for value in READINESS_ORDER if value in readiness_values), "READY")
    return {
        "status": status, "automation_readiness": automation_readiness,
        "readiness_blockers": list(dict.fromkeys(kinds + (["BLOCKING_QUESTION"] if blocking_question else []))),
    }


def validate_procedures(payload: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    errors = unknown_keys(payload, PROCEDURE_KEYS, "procedures")
    locale = context["locale"]
    tests = context["tests"]
    by_ref: dict[str, dict[str, Any]] = {}
    for test in tests:
        by_ref[test["key"]] = test
        by_ref[test["id"]] = test
    question_keys = set(context["question_keys"])
    blocking_by_test = context.get("blocking_by_test", {})
    blocking_questions = set(context.get("blocking_questions", set()))
    source_tokens = set(context.get("source_tokens", set()))
    procedures: dict[str, dict[str, Any]] = {}
    oracle_texts: dict[str, set[str]] = {}
    for item in payload.get("procedures", []) or []:
        ref = _text(item.get("test"))
        test = by_ref.get(ref)
        label = f"procedure for {ref or '<missing>'}"
        if test is None:
            errors.append(f"{label} names an unknown Test Case")
            continue
        if test["id"] in procedures:
            errors.append(f"{label} is supplied twice")
        extra = sorted(set(item) - PROCEDURE_FIELDS)
        if extra:
            errors.append(f"{label} contains runtime-owned or unknown fields {extra}")
        preconditions = [_text(value) for value in item.get("preconditions", []) or [] if _text(value)]
        test_data = item.get("test_data", []) or []
        steps = item.get("steps", []) or []
        if not preconditions:
            errors.append(f"{label} requires the starting context as preconditions")
        for value in preconditions:
            if GENERIC_PRECONDITION.search(value):
                errors.append(f"{label} has a generic precondition {value!r}; state the real starting context")
            check_locale(f"{label}.precondition", value, locale, errors)
        normalized_data = []
        for row in test_data:
            name, description = _text(row.get("name")), _text(row.get("description"))
            if not name or not description:
                errors.append(f"{label} test_data rows require name and description")
            if PLACEHOLDER.search(f"{name} {description}"):
                errors.append(f"{label} test data {name!r} is a placeholder; use a semantic fixture with clear properties")
            check_locale(f"{label}.test_data.{name}", description, locale, errors)
            normalized_data.append({"name": name, "description": description,
                                    **check_fixture_details(row, f"{label} test data {name!r}", locale, errors)})
        unknowns = []
        for unknown in item.get("unknowns", []) or []:
            kind = str(unknown.get("kind", ""))
            if kind not in MATERIAL_UNKNOWNS and kind not in AUTOMATION_UNKNOWNS:
                errors.append(f"{label} unknown kind {kind!r} is not supported")
            if not _text(unknown.get("detail")):
                errors.append(f"{label} unknown {kind} requires detail")
            question = _text(unknown.get("question")) or None
            if question and question not in question_keys:
                errors.append(f"{label} unknown {kind} links unknown question {question}")
            unknowns.append({"kind": kind, "detail": _text(unknown.get("detail")), "question": question})
        missing_oracle = any(unknown["kind"] == "MISSING_ORACLE" for unknown in unknowns)
        evidence_refs = [dict(ref) for ref in item.get("evidence_refs", []) or [] if isinstance(ref, dict)]
        supported_steps = {int(n) for ref in evidence_refs for n in ref.get("supports", []) or []
                           if str(n).isdigit()}
        path_unknown = any(unknown["kind"] in PATH_UNKNOWNS for unknown in unknowns)
        designed = " ".join(str(test.get(field, "")) for field in ("title", "objective", "trigger", "expected"))
        designed_numbers = {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", designed)}
        if not evidence_refs and not any(unknown["kind"] in PATH_UNKNOWNS for unknown in unknowns):
            errors.append(
                f"{label} is not grounded in selected evidence; cite evidence_refs for the execution path "
                "or declare MISSING_EXECUTION_SURFACE / UNKNOWN_SETUP_PATH"
            )
        about_auth = bool(AUTH_WORDS.search(f"{test['title']} {test['trigger']} {test['objective']}"))
        normalized_steps = []
        established = " ".join(preconditions)
        if not steps:
            errors.append(f"{label} requires at least one step")
        for number, step in enumerate(steps, 1):
            action, expected = _text(step.get("action")), _text(step.get("expected_result"))
            if not action:
                errors.append(f"{label} step {number} requires an action")
            if not expected and not missing_oracle:
                errors.append(f"{label} step {number} requires an observable expected_result")
            acting = ACTING_FIXTURE.match(action)
            if acting and not re.search(rf"\b{re.escape(acting.group(1))}\b", established):
                errors.append(
                    f"{label} step {number} acts as {acting.group(1)}, but no precondition or earlier step gives "
                    f"{acting.group(1)} a usable starting context (an open session, a configured credential or "
                    "client, a device in hand); state it in the preconditions")
            established += " " + action
            if ABSTRACT_ACTION.search(action):
                errors.append(f"{label} step {number} action is abstract; say who does which atomic action to which target (and where, with which semantic data) as the evidence supports, or keep the known intent and declare MISSING_EXECUTION_SURFACE / UNKNOWN_SETUP_PATH")
            if expected and ABSTRACT_OBSERVATION.search(expected):
                errors.append(f"{label} step {number} expected result is not observable")
            elif expected and semantically_empty(expected, {row["name"] for row in normalized_data}):
                errors.append(
                    f"{label} step {number} expected result names nothing specific ({expected!r}); say which "
                    "state, message, record, counter or outcome becomes observable")
            for part, prose in (("action", action), ("expected result", expected)):
                if malformed_prose(prose):
                    errors.append(f"{label} step {number} {part} is truncated or unbalanced: {prose[-60:]!r}")
            if expected and ACTION_ECHO.search(expected):
                errors.append(
                    f"{label} step {number} expected result only says the action happened; state what becomes "
                    "observable (status, counter, state, message, record)")
            if expected and ALTERNATIVE_OUTCOMES.search(expected):
                errors.append(
                    f"{label} step {number} expected result offers alternative outcomes; the oracle must be one "
                    "deterministic result — when the policy is unknown, declare it (UNRESOLVED_PERMISSION, "
                    "AMBIGUOUS_POLICY) instead of accepting either")
            if AUTH_ONLY.search(action) and not about_auth:
                errors.append(
                    f"{label} step {number} only authenticates; put the signed-in actor in preconditions and "
                    "describe the real execution path"
                )
            if hidden_subtest(action):
                errors.append(f"{label} step {number} hides independent variants; they belong to separate Test Cases")
            if ENVIRONMENT_CONTROL.search(action) and number not in supported_steps and not path_unknown:
                errors.append(
                    f"{label} step {number} changes the environment or suppresses a signal to create the test "
                    "condition; cite the evidence that says how (an evidence_ref whose `supports` lists this step) "
                    "or keep the scenario and declare UNKNOWN_SETUP_PATH / MISSING_EXECUTION_SURFACE — never invent "
                    "the technique")
            for threshold in LOAD_THRESHOLD.finditer(expected):
                if threshold.group("number").replace(",", ".") not in designed_numbers:
                    errors.append(
                        f"{label} step {number} asserts the threshold {threshold.group(0)!r}, which the designed "
                        "Test Case does not state; an undefined SLA stays undefined — record the observed values "
                        "(rate, latency, errors) as the result and link the Question that asks for the threshold. "
                        "Load schedules belong in the action or test_data as experiment configuration")
            check_locale(f"{label} step {number} action", action, locale, errors)
            check_locale(f"{label} step {number} expected_result", expected, locale, errors)
            normalized_steps.append({
                "step": number, "action": action, "expected_result": expected or None,
                "needs_clarification": not expected,
            })
        case_text = " ".join([*preconditions, *(s["action"] for s in normalized_steps)])
        variants = check_execution_variants(item.get("execution_variants"), label,
                                            {row["name"] for row in normalized_data}, case_text, locale, errors,
                                            {u["question"] for u in unknowns if u.get("question")})
        contract = check_request_contract(item.get("request_contract"), label, designed_numbers, errors)
        defined = {row["name"] for row in normalized_data}
        check_fixture_coverage(normalized_data, unknowns, context.get("profile"), label, errors)
        used_text = " ".join([*preconditions, *(s["action"] + " " + (s["expected_result"] or "") for s in normalized_steps),
                              *[variant["description"] for variant in variants],
                              *([str(contract.get("body") or ""), str(contract.get("fixture_pool") or "")] if contract else []),
                              *[_text(v) for v in item.get("postconditions", []) or []],
                              *[_text(v) for v in item.get("cleanup", []) or []]])
        # Codes and constants the selected sources themselves use are vocabulary, not fixtures.
        undefined = sorted(set(FIXTURE_NAME.findall(used_text)) - defined - source_tokens)
        if undefined:
            errors.append(
                f"{label} uses fixtures {undefined} that test_data does not describe; a reader of this Test Case "
                "alone must know who or what each fixture is")
        if len(normalized_steps) == 1:
            action = normalized_steps[0]["action"]
            if len(_text(item.get("single_step_reason")).split()) < 3:
                errors.append(
                    f"{label} has one step; explain in single_step_reason why one action completes the failure domain"
                )
            if compressed_action(action):
                errors.append(f"{label} compresses a multi-action flow into one step: {action!r}")
        oracle_step = int(item.get("oracle_step") or len(normalized_steps) or 1)
        alignment = _text(item.get("oracle_alignment"))
        if test["basis"] in {"ACCEPTANCE", "DERIVED", "CHARACTERIZATION"} and normalized_steps and not missing_oracle:
            if not 1 <= oracle_step <= len(normalized_steps):
                errors.append(f"{label} oracle_step {oracle_step} is outside the procedure")
            else:
                observed = normalized_steps[oracle_step - 1]["expected_result"] or ""
                # Word overlap is only a first signal: a concrete observation may share no word with
                # the designed oracle (an HTTP code, "exactly one reading"). The agent then states how
                # the step proves the oracle; the runtime keeps and surfaces that statement.
                overlap = similarity(observed, test["expected"])
                if overlap < 0.4 and not grounded_alignment(alignment, observed, test["expected"]):
                    errors.append(
                        f"{label} step {oracle_step} does not observe the designed oracle {test['expected']!r}; "
                        "observe it, point oracle_step at the step that does, or state in oracle_alignment how this "
                        "step's result proves it (naming what the step shows and what the oracle requires)"
                    )
                # Same words, opposite polarity ("no membership is created" / "a membership is created")
                # is a contradiction when the negation applies to the aligned clause.
                if opposite_wording(observed, test["expected"], locale_language(locale)):
                    errors.append(f"{label} step {oracle_step} states the opposite of the designed oracle "
                                  f"{test['expected']!r}: {observed!r}")
                observed_numbers = set(ORACLE_NUMBER.findall(observed))
                lost = [value for value in ORACLE_LITERAL.findall(str(test["expected"]))
                        if not FIXTURE_SHAPE.search(value)
                        and (value not in observed_numbers if ORACLE_NUMBER.fullmatch(value)
                             else value.strip('"“”') not in observed)]
                if lost:
                    errors.append(
                        f"{label} step {oracle_step} drops what the designed oracle states exactly {lost}; keep the "
                        "message, number or code the Test Case is judged by")
                oracle_texts.setdefault(normalize(observed), set()).add(normalize(str(test["expected"])))
        claim_steps = check_claim_steps(item.get("claim_steps"), test, normalized_steps, label, errors)
        automation = item.get("automation") if isinstance(item.get("automation"), dict) else {}
        suitability = str(automation.get("suitability", ""))
        layer = str(automation.get("layer", ""))
        hint = str(automation.get("tool_hint", "NONE"))
        if suitability not in SUITABILITY:
            errors.append(f"{label} automation.suitability must be one of {SUITABILITY}")
        if layer not in LAYERS:
            errors.append(f"{label} automation.layer must be one of {LAYERS}")
        if hint not in TOOL_HINTS:
            errors.append(f"{label} automation.tool_hint must be one of {TOOL_HINTS}")
        names_request = any(NAMED_REQUEST.search(step["action"]) for step in normalized_steps)
        if test.get("primary_type") in LOAD_TYPES and layer in REQUEST_LAYERS and names_request and contract is None:
            errors.append(
                f"{label} is a {test['primary_type']} experiment on a request its steps name; describe that request in "
                "request_contract (method, endpoint, parameters, body, fixture_pool, varies, measurements) so an "
                "executor can build it without reopening the sources")
        blocking = bool(blocking_by_test.get(test["id"])) or any(
            unknown["question"] in blocking_questions for unknown in unknowns
        )
        classification = classify(unknowns, suitability, test["basis"], blocking)
        for value in item.get("postconditions", []) or []:
            check_locale(f"{label}.postcondition", value, locale, errors)
        cleanup = [_text(v) for v in item.get("cleanup", []) or [] if _text(v)]
        restoration = check_restoration(item.get("restoration"), cleanup, label, errors)
        procedures[test["id"]] = {
            "preconditions": preconditions, "test_data": normalized_data, "steps": normalized_steps,
            "postconditions": [_text(v) for v in item.get("postconditions", []) or [] if _text(v)],
            "cleanup": cleanup, **({"restoration": restoration} if restoration else {}),
            "notes": [_text(v) for v in item.get("notes", []) or [] if _text(v)],
            "unknowns": unknowns, "oracle_step": oracle_step, "evidence_refs": evidence_refs,
            "single_step_reason": _text(item.get("single_step_reason")) or None,
            "automation_suitability": suitability, "automation_layer": layer,
            "automation_tool_hint": hint, **classification,
            "execution_variants": variants, "request_contract": contract,
            **({"claim_steps": claim_steps} if claim_steps else {}),
            **({"oracle_alignment": alignment} if alignment else {}),
        }
        if missing_oracle and not any(u["question"] for u in unknowns if u["kind"] == "MISSING_ORACLE"):
            errors.append(f"{label} MISSING_ORACLE requires the Question that asks for the oracle")
    # One oracle wording shared by procedures designed for different oracles is boilerplate
    # standing in for per-case semantics.
    for observed, designs in oracle_texts.items():
        if observed and len(designs) >= BOILERPLATE_ORACLE_LIMIT:
            errors.append(
                f"{len(designs)} procedures designed for different oracles observe the same result {observed!r}; "
                "each oracle step must observe its own Test Case's oracle")
    missing = [test["id"] for test in tests if test["id"] not in procedures]
    if missing:
        errors.append(f"{len(missing)} Test Case(s) have no procedure: " + ", ".join(missing[:20]))
    plan = validate_execution_plan(payload.get("execution_plan"), by_ref, locale, errors)
    matrices = validate_variant_matrices(payload.get("variant_matrices"), by_ref, errors)
    if errors:
        raise StageError("procedures", errors)
    return {"procedures": procedures, "warnings": procedure_warnings(procedures), "metrics": procedure_metrics(procedures),
            **({"execution_plan": plan} if plan else {}),
            **({"variant_matrices": matrices} if matrices else {})}


def validate_execution_plan(raw: Any, by_ref: dict[str, dict[str, Any]], locale: str,
                            errors: list[str]) -> dict[str, Any] | None:
    """Resolve the agent's explicit phases and evidence-backed ordering to canonical IDs."""
    if raw is None:
        return None
    if (not isinstance(raw, dict) or set(raw) - {"phases", "dependencies"}
            or not isinstance(raw.get("phases"), list) or not isinstance(raw.get("dependencies", []), list)):
        errors.append("execution_plan requires phases and accepts a dependencies list")
        return None
    placements: dict[str, tuple[int, int]] = {}
    phases = []
    for phase in raw["phases"]:
        if (not isinstance(phase, dict) or set(phase) - {"name", "cases", "parallel"}
                or not isinstance(phase.get("name"), str) or not phase["name"].strip()
                or not isinstance(phase.get("cases"), list) or not phase["cases"]
                or not isinstance(phase.get("parallel", False), bool)):
            errors.append("execution_plan phase requires a name, case references and optional parallel boolean")
            continue
        name = phase["name"].strip()
        check_locale("execution_plan phase name", name, locale, errors)
        cases = []
        for ref in phase["cases"]:
            case = by_ref.get(_text(ref))
            if not case:
                errors.append(f"execution_plan phase {name!r} names unknown Test Case {ref!r}")
                continue
            case_id = case["id"]
            if case_id in placements:
                errors.append(f"execution_plan lists {case_id} more than once")
                continue
            placements[case_id] = (len(phases), len(cases))
            cases.append(case_id)
        phases.append({"name": name, "cases": cases, "parallel": phase.get("parallel", False)})
    missing = {test["id"] for test in by_ref.values()} - placements.keys()
    if missing:
        errors.append(f"execution_plan is missing Test Cases {', '.join(sorted(missing))}")
    dependencies = []
    seen = set()
    for dependency in raw.get("dependencies", []):
        if not isinstance(dependency, dict) or set(dependency) - {"before", "after", "reason", "evidence"}:
            errors.append("execution_plan dependency accepts before, after, reason and evidence")
            continue
        before = by_ref.get(_text(dependency.get("before")), {}).get("id")
        after = by_ref.get(_text(dependency.get("after")), {}).get("id")
        reason = _text(dependency.get("reason"))
        evidence = dependency.get("evidence")
        if (before not in placements or after not in placements or not reason or not isinstance(evidence, dict)
                or not _text(evidence.get("source")) or not _text(evidence.get("reference"))):
            errors.append("execution_plan dependency needs two placed cases, a reason and a selected source locator")
            continue
        start, end = placements[before], placements[after]
        if start >= end or (start[0] == end[0] and phases[start[0]]["parallel"]):
            errors.append(f"execution_plan dependency {before} -> {after} conflicts with the declared phase order")
        if (before, after) in seen:
            errors.append(f"execution_plan repeats dependency {before} -> {after}")
        seen.add((before, after))
        check_locale("execution_plan dependency reason", reason, locale, errors)
        dependencies.append({"before": before, "after": after, "reason": reason,
                             "evidence": {key: _text(evidence[key]) for key in ("source", "reference")}})
    return {"phases": phases, "dependencies": dependencies}


def validate_variant_matrices(raw: Any, by_ref: dict[str, dict[str, Any]],
                              errors: list[str]) -> list[dict[str, Any]]:
    """Preserve the declared rows. The runtime never generates combinations or new cases."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append("variant_matrices must be a list")
        return []
    matrices = []
    for matrix in raw:
        if not isinstance(matrix, dict) or set(matrix) != {"name", "axes", "rows"}:
            errors.append("each variant matrix requires name, axes and rows")
            continue
        name, axes, rows = matrix["name"], matrix["axes"], matrix["rows"]
        if (not isinstance(name, str) or not name.strip() or not isinstance(axes, list) or not axes
                or any(not isinstance(axis, str) or not axis.strip() for axis in axes)
                or len({axis.strip().casefold() for axis in axes}) != len(axes)
                or not isinstance(rows, list) or not rows):
            errors.append("variant matrix requires a name, distinct axis labels and at least one row")
            continue
        label = f"variant matrix {name!r}"
        normalized = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"values", "cases", "evidence"}:
                errors.append(f"{label} row requires values, cases and evidence")
                continue
            values, cases, evidence = row["values"], row["cases"], row["evidence"]
            if (not isinstance(values, list) or len(values) != len(axes)
                    or any(not isinstance(value, str) or not value.strip() for value in values)):
                errors.append(f"{label} row needs one value per axis")
                continue
            if not isinstance(cases, list) or not cases or any(_text(ref) not in by_ref for ref in cases):
                errors.append(f"{label} row must name existing Test Cases")
                continue
            if not isinstance(evidence, dict) or not _text(evidence.get("source")) or not _text(evidence.get("reference")):
                errors.append(f"{label} row requires a selected source locator")
                continue
            ordered_values = tuple(value.strip() for value in values)
            ids = [by_ref[_text(ref)]["id"] for ref in cases]
            if ordered_values in seen or len(set(ids)) != len(ids):
                errors.append(f"{label} repeats a combination or a case within the row")
                continue
            seen.add(ordered_values)
            normalized.append({"values": list(ordered_values), "cases": ids,
                               "evidence": {key: _text(evidence[key]) for key in ("source", "reference")}})
        matrices.append({"name": name.strip(), "axes": [axis.strip() for axis in axes], "rows": normalized})
    return matrices


# PM-38: how a variant is judged. SAME is the default when a variant has no oracle, so older payloads
# keep their bytes. An outcome is recorded by whoever runs the case, never written in its design.
VARIANT_JUDGMENTS = ("SAME", "VARIANT_SPECIFIC", "INFORMATIONAL", "BLOCKED")
VARIANT_ORACLE_FIELDS = {"SAME": (), "VARIANT_SPECIFIC": ("expected", "fails_when"), "INFORMATIONAL": ("reason",),
                         "BLOCKED": ("question",)}
PRERECORDED = {"result", "outcome", "verdict", "status", "observed", "passed", "failed"}


def check_variant_oracle(raw: Any, label: str, questions: set[str] | None, locale: str,
                         errors: list[str]) -> dict[str, Any] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        errors.append(f"{label} oracle must be an object with a judgment")
        return None
    judgment = _text(raw.get("judgment")).upper()
    if judgment not in VARIANT_JUDGMENTS:
        errors.append(f"{label} oracle judgment must be one of {VARIANT_JUDGMENTS}")
        return None
    allowed = VARIANT_ORACLE_FIELDS[judgment]
    extra = sorted(set(raw) - {"judgment", *allowed})
    if extra:
        why = ("; whoever runs the case records the outcome, the design never does"
               if set(extra) & PRERECORDED else "")
        errors.append(f"{label} oracle {judgment} takes only {['judgment', *allowed]} (got {extra}){why}")
    oracle: dict[str, Any] = {"judgment": judgment}
    if judgment == "VARIANT_SPECIFIC":
        expected, fails = _text(raw.get("expected")), _text(raw.get("fails_when"))
        if len(expected.split()) < 3 or len(fails.split()) < 3:
            errors.append(f"{label} oracle VARIANT_SPECIFIC states what this variant must show (`expected`) and "
                          "which observed divergence fails it (`fails_when`)")
        for name, value in (("expected", expected), ("fails_when", fails)):
            check_locale(f"{label}.oracle.{name}", value, locale, errors)
        oracle.update(expected=expected, fails_when=fails)
    elif judgment == "INFORMATIONAL":
        reason = _text(raw.get("reason"))
        if len(reason.split()) < 3:
            errors.append(f"{label} oracle INFORMATIONAL says why the observation is recorded but not judged (`reason`)")
        check_locale(f"{label}.oracle.reason", reason, locale, errors)
        oracle["reason"] = reason
    elif judgment == "BLOCKED":
        question = _text(raw.get("question"))
        if not question or (questions is not None and question not in questions):
            errors.append(f"{label} oracle BLOCKED names the Question that blocks judging this variant; the case "
                          "must cite that Question in an unknown")
        oracle["question"] = question
    return oracle


def check_execution_variants(raw: Any, label: str, fixtures: set[str], case_text: str, locale: str,
                             errors: list[str], questions: set[str] | None = None) -> list[dict[str, Any]]:
    """Other ways to run the same case. Each cites evidence and names the concrete resource it
    runs through: a described fixture the case itself already uses, never one a neighbouring
    scenario happens to use. Shared by canonical procedures and post-suite cases."""
    variants = []
    if raw is not None and not isinstance(raw, list):
        errors.append(f"{label} execution_variants must be a list")
        return variants
    for variant in raw or []:
        variant = variant if isinstance(variant, dict) else {}
        kind, description = _text(variant.get("kind")), _text(variant.get("description"))
        refs = variant.get("evidence_refs") or []
        if set(variant) & PRERECORDED:
            errors.append(f"{label} execution variant {kind} records {sorted(set(variant) & PRERECORDED)}; whoever "
                          "runs the case records the outcome, the design never does")
        resources = [name for name in FIXTURE_NAME.findall(description)
                     if name in fixtures and re.search(rf"\b{re.escape(name)}\b", case_text)]
        if kind not in EXECUTION_VARIANT_KINDS:
            errors.append(f"{label} execution_variants kind must be one of {EXECUTION_VARIANT_KINDS}")
        elif len(description.split()) < 4:
            errors.append(f"{label} execution variant {kind} must describe how that execution differs")
        elif (not isinstance(refs, list) or not refs or any(
                not isinstance(ref, dict) or not _text(ref.get("source")) or not _text(ref.get("reference"))
                for ref in refs)):
            errors.append(f"{label} execution variant {kind} needs evidence_refs showing that this case can run that way "
                          "(source and locator for each reference)")
        elif not resources:
            errors.append(
                f"{label} execution variant {kind} must name the concrete resource it runs through: a fixture "
                "described in test_data that this case's preconditions or steps already use")
        else:
            check_locale(f"{label}.execution_variant", description, locale, errors)
            evidence = []
            for ref in refs:
                normalized = {"source": _text(ref["source"]), "reference": _text(ref["reference"])}
                bounds = {key: ref[key] for key in ("line_start", "line_end") if key in ref}
                if (any(type(bound) is not int or bound < 1 for bound in bounds.values())
                        or "line_end" in bounds and "line_start" not in bounds):
                    errors.append(f"{label} execution variant {kind} has an invalid evidence line range")
                normalized.update(bounds)
                if normalized not in evidence:
                    evidence.append(normalized)
            oracle = check_variant_oracle(variant.get("oracle"), f"{label} execution variant {kind}", questions,
                                          locale, errors)
            variants.append({"kind": kind, "description": description, "evidence_refs": evidence,
                             **({"oracle": oracle} if oracle else {})})
    return variants


def check_request_contract(raw: Any, label: str, stated_numbers: set[str], errors: list[str]) -> dict[str, Any] | None:
    """The request a load or concurrency experiment repeats: a description, not a tool
    invocation, asserting no threshold the design (or related cases) does not state."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) - set(REQUEST_CONTRACT_FIELDS):
        errors.append(f"{label} request_contract accepts only {REQUEST_CONTRACT_FIELDS}")
        raw = {}
    contract: dict[str, Any] = {}
    for field in REQUEST_CONTRACT_FIELDS:
        value = raw.get(field)
        contract[field] = [_text(v) for v in value if _text(v)] if isinstance(value, list) else _text(value) or None
    for field in REQUEST_CONTRACT_REQUIRED:
        if not contract[field]:
            errors.append(f"{label} request_contract.{field} is required")
    contract_text = " ".join(v if isinstance(v, str) else " ".join(v) for v in contract.values() if v)
    if TOOL_SYNTAX.search(contract_text):
        errors.append(f"{label} request_contract describes the request, not a tool invocation")
    measurements = contract["measurements"]
    measured = " ".join(measurements) if isinstance(measurements, list) else measurements or ""
    for threshold in LOAD_THRESHOLD.finditer(measured):
        if threshold.group("number").replace(",", ".") not in stated_numbers:
            errors.append(
                f"{label} request_contract.measurements asserts {threshold.group(0)!r}, which the designed "
                "Test Case does not state; measure and record the value instead")
    return contract


def source_vocabulary(texts: Any) -> set[str]:
    """Codes and constants the selected sources use (error codes, settings names): not
    fixtures. Fixture-shaped names are never vocabulary, so a fixture used in a procedure
    must be described in its test data even if the token also occurs in the sources."""
    return {token for text in texts for token in FIXTURE_NAME.findall(text or "")
            if not FIXTURE_SHAPE.search(token)}


def _template(action: str) -> str:
    text = re.sub(r"\b[A-Z][A-Z0-9_]{2,}\b", "<fixture>", action)
    return " ".join(re.sub(r"\d+", "<n>", text).casefold().split())


def procedure_metrics(procedures: dict[str, dict[str, Any]]) -> dict[str, Any]:
    actions = [_template(step["action"]) for item in procedures.values() for step in item["steps"]]
    counts: dict[str, int] = {}
    for action in actions:
        counts[action] = counts.get(action, 0) + 1
    repeated = sum(count for count in counts.values() if count > 1)
    return {
        "procedures_generated": len(procedures),
        "procedures_with_evidence_refs": sum(bool(item["evidence_refs"]) for item in procedures.values()),
        "procedures_requiring_additional_evidence": sum(
            any(u["kind"] in PATH_UNKNOWNS for u in item["unknowns"]) for item in procedures.values()
        ),
        "distinct_evidence_sources_cited": len({ref.get("source") for item in procedures.values() for ref in item["evidence_refs"]}),
        # Each distinct (source, section) pair is one targeted lookup shared by every procedure citing it.
        "targeted_source_lookups": len({(ref.get("source"), ref.get("reference")) for item in procedures.values()
                                        for ref in item["evidence_refs"]}),
        "repeated_step_template_ratio": round(repeated / len(actions), 3) if actions else 0.0,
    }


# A cleanup that resets something the case does not own (shared fixtures, a database, an outside
# system). Only a warning: the agent judges whether the reset is really the case's own undo.
SHARED_RESET = re.compile(
    r"\b(?:reset|re-?seed|reload|restore|wipe|truncate|redefin\w*|restaur\w*|recarreg\w*|reinici\w*|"
    r"restablec\w*|recarg\w*)\b.*\b(?:fixtures?|seed|database|banco|base de datos|environment|ambiente|"
    r"entorno|sandbox|device|dispositivo|partner|parceiro|socio)\b", re.IGNORECASE)


# A step that observes a trace being written: a refused change can still log, audit or append
# history. Only a warning: whether the trace matters to the next case is the agent's judgement.
TRACE = re.compile(r"\b(?:audit\w*|auditor\w*|logs?|history|trail|hist[oó]ric\w*|historial|bit[aá]cora|trilha)\b",
                   re.IGNORECASE)
WRITTEN = re.compile(r"\b(?:logged|recorded|written|created|added|appended|registrad\w*|gravad\w*|criad\w*|"
                     r"cread\w*|añadid\w*|anotad\w*)\b", re.IGNORECASE)


def leaves_trace(procedure: dict[str, Any]) -> bool:
    return any(TRACE.search(text) and WRITTEN.search(text)
               for step in procedure["steps"] for text in (step["action"], step["expected_result"] or ""))


def procedure_warnings(procedures: dict[str, dict[str, Any]]) -> list[str]:
    warnings = []
    metrics = procedure_metrics(procedures)
    if len(procedures) >= 10 and metrics["repeated_step_template_ratio"] > 0.5:
        warnings.append(
            f"PROCEDURE_BOILERPLATE: {metrics['repeated_step_template_ratio']:.0%} of steps repeat another step's template"
        )
    implicit = sorted(t for t, p in procedures.items() if p["cleanup"] and not p.get("restoration"))
    if implicit:
        warnings.append("RESTORATION_IMPLICIT: cleanup without a declared restoration is read as SELF_CLEANING for "
                        f"{', '.join(implicit[:10])}; declare restoration when the cleanup is a shared reset")
    aligned = sorted(t for t, p in procedures.items() if p.get("oracle_alignment"))
    if aligned:
        warnings.append("ORACLE_ALIGNED_BY_AGENT: the oracle step of " + ", ".join(aligned[:10]) + " shares few words "
                        "with the designed oracle; the stated oracle_alignment is the reviewer's evidence")
    shared = sorted(t for t, p in procedures.items() if p.get("restoration") in {None, "SELF_CLEANING"}
                    and any(SHARED_RESET.search(line) for line in p["cleanup"]))
    if shared:
        warnings.append("SHARED_RESET_AS_SELF_CLEANING: the cleanup of " + ", ".join(shared[:10]) + " resets shared "
                        "fixtures, a database or outside state, yet the case reads as self-cleaning; declare "
                        "REQUIRES_FIXTURE_RESET, ISOLATED_DATABASE or EXTERNAL_STATE unless it only undoes its own changes")
    traced = sorted(t for t, p in procedures.items() if p.get("restoration") == "READ_ONLY" and leaves_trace(p))
    if traced:
        warnings.append("READ_ONLY_WITH_TRACE: " + ", ".join(traced[:10]) + " is declared READ_ONLY, yet a step observes "
                        "a log, audit or history entry being written; a refused change can still leave a trace. Keep "
                        "READ_ONLY only if nothing a later case reads changes; otherwise declare SELF_CLEANING, "
                        "REQUIRES_FIXTURE_RESET or EXTERNAL_STATE")
    for test_id, procedure in procedures.items():
        for step in procedure["steps"]:
            if len(procedure["steps"]) > 1 and compressed_action(step["action"]):
                warnings.append(f"POSSIBLE_MULTI_ACTION_STEP: {test_id} step {step['step']}")
    return warnings


def audit_case(case: dict[str, Any]) -> list[str]:
    """Read-only quality signals for an already published Test Case (ftd-check)."""
    reasons = []
    steps = case.get("steps", [])
    if not case.get("preconditions"):
        reasons.append("MISSING_STARTING_CONTEXT")
    if any(GENERIC_PRECONDITION.search(str(value)) for value in case.get("preconditions", [])):
        reasons.append("GENERIC_PRECONDITION")
    if not steps:
        reasons.append("MISSING_TRIGGER")
    for step in steps:
        action, expected = str(step.get("action", "")), step.get("expected_result")
        if ABSTRACT_ACTION.search(action):
            reasons.append("ABSTRACT_TRIGGER")
        if expected is None:
            reasons.append("MISSING_OBSERVABLE_ASSERTION")
        elif ABSTRACT_OBSERVATION.search(str(expected)):
            reasons.append("ABSTRACT_OBSERVATION")
        if hidden_subtest(action):
            reasons.append("HIDDEN_SUBTEST")
    if len(steps) == 1 and compressed_action(str(steps[0].get("action", ""))):
        reasons.append("PATH_COMPRESSION")
    if any(PLACEHOLDER.search(f"{row.get('name')} {row.get('description')}") for row in case.get("test_data", [])):
        reasons.append("PLACEHOLDER_TEST_DATA")
    if case.get("status") not in {None, "READY"}:
        reasons.append("STATUS_NOT_READY")
    return list(dict.fromkeys(reasons))
