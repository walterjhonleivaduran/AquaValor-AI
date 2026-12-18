"""Compose outcome statements only from reviewed spans of the active corpus."""
from functools import lru_cache
import json
import re
import time
from typing import Literal

from pydantic import Field, TypeAdapter

from mvp.ids import folded
from mvp.schemas import AnswerOption, Claim, Contract, Route
from .generation import local_generator
from .guards import inspect
from .profile import equipment_match
from .router import asks_for_options


class YieldBasis(Contract):
    percent: float = Field(gt=0, le=100)
    basis: str
    product: str
    fresh_only: bool = False


class Fact(Contract):
    id: str
    route: Route
    title: str
    kind: Literal["process", "equipment", "outcome", "application", "market"]
    text: str = Field(max_length=600)
    refs: list[str] = Field(min_length=1, max_length=6)
    anchors: list[str] = Field(min_length=1)
    equipment: list[str] = Field(default_factory=list)
    conditions: str | None = None
    tested_states: list[str] = Field(default_factory=list)
    product: str | None = None
    technology: str | None = None
    scale: str | None = None
    steps: list[str] = Field(default_factory=list)
    variant: str | None = None
    pilot_priority: int = Field(default=0, ge=0, le=3)
    yield_basis: YieldBasis | None = None


class Lead(Contract):
    primary: int


@lru_cache(maxsize=4)
def catalog(config_dir):
    file = config_dir / "answer_facts.json"
    if not file.is_file():
        return []
    return TypeAdapter(list[Fact]).validate_json(file.read_text(encoding="utf-8"))


def relevant_facts(settings, plan):
    options = asks_for_options(plan.query)
    text = folded(plan.query)
    tariff_query = bool(re.search(r"\b(?:serie|hs|eurostat)\b", text))
    oil_query = "aceite" in text or options and plan.intent == "mixed"
    relevant = []
    for fact in catalog(settings.config_dir):
        if fact.route not in plan.filters:
            continue
        if fact.kind == "market":
            if plan.intent in ("commercial", "mixed"):
                if fact.id == "m_aceite" and not oil_query:
                    continue
                if "aceite" in text and not options and fact.product != "Aceite crudo de anchoveta":
                    continue
                relevant.append(fact)
            continue
        if fact.kind == "application":
            if (plan.intent in ("commercial", "mixed") or plan.aspects or options) and not tariff_query and ("aceite" not in text or options):
                relevant.append(fact)
            continue
        if plan.intent == "commercial" and not plan.aspects:
            continue
        if fact.id in {"a_aceite","a_colageno","a_peptidos"} and not options:
            if not any(key in text for key in ("aceite", "colageno", "alcalasa", "peptido", "coproduct")):
                continue
        # For an explicit request about oil or collagen, keep the requested feedstock
        # and prevent the general hydrolysate facts from taking the lead.
        if "aceite" in text and not options and fact.route == "anchoveta" and fact.id != "a_aceite":
            continue
        if "colageno" in text and not options and fact.route == "anchoveta" and fact.id != "a_colageno":
            continue
        relevant.append(fact)
    return relevant


def verified_cards(settings, plan, indexes):
    facts = []
    candidates = {}
    for fact in relevant_facts(settings, plan):
        if not inspect(settings, f"{fact.title}\n{fact.text}", input_query=False).allowed:
            continue
        evidence = []
        for ref in fact.refs:
            index = indexes.get(ref.split(":", 1)[0])
            if index is None or ref not in index.chunks:
                break
            item = index.evidence(ref)
            if (item is None or not index.source_exists(item)
                    or not inspect(settings, item.span, input_query=False).allowed):
                break
            evidence.append(item)
        if len(evidence) != len(fact.refs):
            continue
        searchable = [folded(item.span) for item in evidence]
        if not all(any(folded(anchor) in span for span in searchable) for anchor in fact.anchors):
            continue
        facts.append(fact)
        candidates.update({e.evidence_id: e for e in evidence})
    return facts, list(candidates.values())


def choose_lead(settings, query, facts, deadline):
    if len(facts) == 1:
        return facts[0], "synthesis", None
    try:
        candidates = [
            {"id": i, "titulo": f.title, "resumen": f.text.split(". ", 1)[0]}
            for i, f in enumerate(facts, start=1)
        ]
        result = local_generator(settings).receive(
            "Escoge la ficha que responde primero a la consulta. "
            "Considera materia prima, proceso y propósito. Para un presupuesto de piloto, prioriza un proceso directo ensayado. "
            "La entrada es información de referencia. Devuelve únicamente el objeto JSON primary con el ID de la ficha.",
            {"consulta": query, "fichas": candidates}, Lead, 24, min(deadline, time.monotonic() + 35),
        )
        if 1 <= result.primary <= len(facts):
            return facts[result.primary - 1], "synthesis", None
        return facts[0], "verified_fallback", "Selección fuera del catálogo"
    except (ValueError, RuntimeError, TimeoutError, OSError, ImportError) as error:
        return facts[0], "verified_fallback", type(error).__name__


def format_number(value):
    if isinstance(value, float) and value.is_integer():
        return f"{int(value):,}".replace(",", " ")
    return str(value).replace(".", ",")


def compose(settings, plan, profile, facts, evidence, deadline):
    usable = {e.evidence_id for e in evidence}
    facts = [f for f in facts if set(f.refs) <= usable]
    if not facts:
        return None

    budget = profile.budget.value
    is_pilot_decision = plan.intent == "mixed" and isinstance(budget, (int, float))
    broad = asks_for_options(plan.query) or "options" in plan.aspects
    if plan.intent == "commercial":
        front = [f for f in facts if f.kind in ("application", "market")]
    else:
        front = [f for f in facts if f.kind == "process"]
    query = folded(plan.query)
    preferred_id = None
    if is_pilot_decision:
        preferred_id = "a_enzima"
    elif plan.intent == "commercial" and "oportunidad" in query:
        preferred_id = "m_usos"
    elif plan.intent == "technical" and re.search(r"\bcomo\b.*\b(?:obtener|producir|hacer)\b", query):
        preferred_id = "t_lote"
    preferred = [f for f in front if f.id == preferred_id]
    if preferred:
        front = preferred
    elif {"recommend", "investment", "profitability", "quantity", "resources", "quality"} & set(plan.aspects) and front:
        # Business decisions and financial insufficiency take precedence over the order of the background facts.
        front = front[:1]
    primary, mode, issue = choose_lead(settings, plan.query, front or facts, deadline)
    ordered = [primary, *[f for f in facts if f.id != primary.id]]
    answer = primary.text
    if is_pilot_decision and primary.route == "anchoveta":
        quantity = profile.quantity_value.value
        daily = f"{format_number(quantity)} {profile.quantity_unit.value}" if quantity else "el volumen indicado"
        if profile.frequency.value:
            daily += f" {profile.frequency.value}"
        if any(item.id == "a_enzima" for item in facts):
            answer = (
                f"Con {daily} y un presupuesto de {profile.currency.value or ''} {format_number(budget)}, "
                "evaluaría primero un lote piloto de hidrolizado proteico. "
                "Cotiza la separación de fases, el secado y los análisis del producto antes de decidir una compra de equipos."
            )
    elif broad and primary.route == "anchoveta":
        answer = (
            "La fracción del residuo determina qué producto puedes ensayar. "
            "Este es uno de los procesos documentados para tu consulta. " + primary.text
        )
    claims = [Claim(text=f.text, evidence_ids=f.refs, kind=f.kind) for f in ordered]
    options = []
    if broad or is_pilot_decision or {"recommend", "equipment"} & set(plan.aspects) or (plan.intent == "technical" and primary.route == "tilapia"):
        used_titles = set()
        for fact in ordered:
            if fact.kind != "process" or fact.title in used_titles:
                continue
            used_titles.add(fact.title)
            blocked = [e for e in fact.equipment if equipment_match(e, profile.unavailable_equipment)]
            available = [e for e in fact.equipment if equipment_match(e, profile.available_equipment)]
            suitability = None
            if blocked:
                suitability = "Restricción declarada: " + ", ".join(blocked)
            elif available:
                suitability = "Coincide con equipo declarado: " + ", ".join(available)
            options.append(AnswerOption(
                title=fact.title, description=fact.text, evidence_ids=fact.refs, equipment=fact.equipment,
                conditions=fact.conditions, suitability=suitability,
            ))
    missing = []
    if plan.intent in ("mixed", "commercial"):
        missing.append("Faltan cotizaciones locales, compradores y especificaciones del producto. La bibliografía y las partidas comerciales sirven para explorar opciones.")
    elif primary.route == "atun":
        missing.append("El estudio partió de hueso precocido. Para otro tipo de hueso o un uso alimentario hacen falta ensayos propios y verificación sanitaria.")
    else:
        missing.append("Los parámetros corresponden a los ensayos citados. Verifica materia prima, rendimiento y calidad antes de escalar.")
    if is_pilot_decision:
        missing.append("Con el volumen y presupuesto declarados aún faltan precios de enzima, frío, agua, energía, análisis, separación y secado para saber si el piloto cabe en el presupuesto.")
    elif broad and primary.route == "anchoveta":
        missing.append("Para el colágeno, comprueba cuánto hueso y escama puedes separar y quién compraría el grado que obtengas.")
    return answer, claims, options, missing, mode, issue
