from functools import lru_cache
import time
from typing import TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from mvp.config import definitions
from mvp.ids import folded
from mvp.ingest.clean import language
from mvp.schemas import AnswerOption, Claim, EvidenceRecord, ResponsePayload, RetrievalPlan, RouteAssessment, UserProfile
from .alternatives import for_profile
from .business import build_business
from .conversation import Conversation, material_profiles
from .corrective import expansion, rank_evidence, review
from .fusion import fuse
from .generation import generate
from .grounded import grounded_answer
from .guards import inspect, normalize
from .profile import profile
from .retrievers import retrieve
from .router import asks_exact_financial, build_plan
from .scoring import rank_options
from .synthesis import Fact, compose, format_number, verified_cards


class State(TypedDict, total=False):
    query: str
    profile: UserProfile
    plan: RetrievalPlan
    candidates: list[EvidenceRecord]
    evidence: list[EvidenceRecord]
    attempts: int
    assessment: list[RouteAssessment]
    response: ResponsePayload
    warnings: list[str]
    trace_id: str
    started: float
    deadline: float
    quality: str
    best_evidence: list[EvidenceRecord]
    timings: dict[str, float]
    indexes: dict
    blocker: str
    facts: list[Fact]
    trace: dict
    conversation: Conversation
    materials: dict[str, UserProfile]
    explore_option: str | None
    explore_route: str | None
    alternatives: list[AnswerOption]
    retrieved: dict[str, str]


_HINTS = {
    "es": ("La evidencia recuperada respalda los siguientes pasajes de referencia.", "La búsqueda no reunió respaldo suficiente para responder con trazabilidad.", "¿Qué especie, fracción y estado de conservación tienes disponibles?"),
    "en": ("The retrieved evidence supports the following source excerpts.", "The search did not yield sufficient evidence for a traceable answer.", "Which species, by-product and storage condition are available?"),
    "pt": ("A evidência recuperada sustenta os seguintes trechos das fontes.", "A busca não encontrou evidência suficiente para uma resposta rastreável.", "Qual espécie, subproduto e condição de armazenamento estão disponíveis?"),
}

DEMO_CASES = {
    "tilapia": "¿Cómo se obtiene gelatina de la piel de tilapia? ¿Qué condiciones de conservación se estudiaron?",
    "anchoveta": "¿Qué proceso se estudió para obtener hidrolizado proteico de residuos frescos de anchoveta?",
    "atun": "¿Qué evidencia experimental respalda el biocalcio de espinas de bonito listado o atún?",
    "comercio": "¿Qué serie de importación de gelatina HS 350300 reporta Eurostat para la UE desde Perú en 2025?",
    "mixta": "¿Cómo se hace gelatina de piel de tilapia y qué información comercial existe para la partida HS 350300?",
    "precio": "¿Cuál es el precio exacto por kg de biocalcio alimentario de atún en Coishco?",
    "sin_evidencia": "Tengo cáscaras de kiwi, ¿cómo fabrico un bioplástico certificado?",
}


@lru_cache(maxsize=4)
def workflow(settings):
    route_defs = definitions(settings.config_dir)

    def gate(state):
        verdict = inspect(settings, state["query"])
        result = {"query": normalize(state["query"]).strip(), "warnings": ([verdict.warning] if verdict.warning else [])}
        if verdict.allowed and "conversation" in state:
            resolved, materials, next_context = state["conversation"].prepare(
                result["query"], route_defs, state.get("explore_option"), state.get("explore_route"))
            if materials:
                result.update(query=resolved, materials=materials, conversation=next_context)
        if not verdict.allowed:
            message = verdict.reason or "Consulta bloqueada."
            status = "unavailable" if "no está disponible" in message else "blocked"
            result["response"] = ResponsePayload(status=status, answer=message, trace_id=state["trace_id"])
        return result

    def extract_profile(state):
        from .profile import enrich_if_ambiguous

        start = time.monotonic()
        initial = profile(state["query"], route_defs)
        result = enrich_if_ambiguous(settings, state["query"], initial, state["deadline"])
        from .profile import identify_routes

        selected = identify_routes(state["query"], route_defs)
        materials = state.get("materials") or material_profiles(state["query"], route_defs, selected)
        if len(selected) == 1 and selected[0] in materials:
            result = materials[selected[0]]
        return {"profile": result, "materials": materials,
                "timings": {**state["timings"], "profile": time.monotonic()-start}}

    def router(state):
        start = time.monotonic()
        plan, warnings = build_plan(settings, state["query"], state.get("attempts", 0), state["deadline"])
        timings = dict(state.get("timings", {}))
        timings["router"] = timings.get("router", 0) + time.monotonic() - start
        return {"plan": plan, "warnings": state["warnings"] + warnings, "timings": timings}

    def retrieval(state):
        start = time.monotonic()
        if state["plan"].intent == "unknown" or start >= state["deadline"]:
            return {"candidates": []}
        try:
            candidates, indexes = retrieve(settings, state["plan"], expansion(settings, state["plan"]))
        except (FileNotFoundError, ValueError, OSError, ImportError) as error:
            return {"candidates": [], "blocker": f"Índice o modelo de recuperación indisponible ({type(error).__name__})."}
        timings = dict(state.get("timings", {}))
        timings["retrieval"] = timings.get("retrieval", 0) + time.monotonic() - start
        return {"candidates": candidates, "indexes": indexes, "timings": timings}

    def validate(state):
        started = time.monotonic()
        verified = fuse(settings, state.get("best_evidence", []) + state["candidates"])
        verified = [e for e in verified if e.domain in state.get("indexes", {}) and state["indexes"][e.domain].source_exists(e)]
        evidence = rank_evidence(settings, state["plan"], verified)
        facts, references = verified_cards(settings, state["plan"], state.get("indexes", {}))
        if facts:
            evidence = list({e.evidence_id:e for e in references + evidence}.values())
            present = {ev.domain for ev in references}
            quality = "sufficient" if set(state["plan"].domains) <= present else "partial"
        else:
            quality = review(settings, state["plan"], evidence, state["deadline"])
        timings = dict(state["timings"])
        timings["review"] = timings.get("review", 0) + time.monotonic()-started
        retrieved = {**state.get("retrieved", {}), **{item.evidence_id: item.doc_id for item in verified}}
        return {"evidence": evidence, "best_evidence": verified[:20], "quality": quality, "facts": facts,
                "retrieved": retrieved,
                "timings": timings, "trace": {"reviewed_facts": [f.id for f in facts]}}

    def next_step(state):
        if ((state["quality"] == "irrelevant" or state["quality"] == "partial" and state["plan"].intent == "mixed")
                and state["plan"].intent != "unknown" and not state.get("blocker")
                and state.get("attempts", 0) < settings.max_retries and time.monotonic() < state["deadline"]):
            return "retry"
        return "decision"

    def retry(state):
        return {"attempts": state.get("attempts", 0) + 1}

    def decide(state):
        started = time.monotonic()
        focus = state.get("explore_option")
        if focus is None and "conversation" in state:
            focus = state["conversation"].focus
        alternatives = for_profile(settings, state["facts"], state["evidence"], state.get("materials", {}),
                                   state["profile"], focus)
        selected = rank_options(alternatives)
        ordered = ([selected] + [option for option in alternatives if option != selected]) if selected else alternatives
        assessment = list({option.route_id: option.assessment for option in reversed(ordered)}.values())
        return {"assessment": assessment, "alternatives": alternatives,
                "timings": {**state["timings"], "decision": time.monotonic()-started}}

    def answer(state):
        start = time.monotonic()
        detected, _ = language(state["query"], "es")
        lang = detected if detected in _HINTS else "es"
        supported, insufficient, follow_up = _HINTS[lang]
        warnings = list(dict.fromkeys(state["warnings"]))
        claims = []
        status = "abstained"
        question = None
        message = insufficient
        limits = []
        evidence = state["evidence"]
        options = state["alternatives"]
        facts = state.get("facts", [])
        context = state.get("conversation")
        focus = state.get("explore_option") or (context.focus if context else None)
        focused = next((option for option in options if option.option_id == focus), None)
        if focused:
            facts = [fact for fact in facts if fact.id == focus or
                     (fact.kind != "process" and fact.product == focused.product
                      and (not fact.variant or fact.variant == focus))]
        mode = "abstention"
        exploratory = []
        aspects = []
        scenarios = []
        trace = dict(state.get("trace", {}))
        if state.get("blocker"):
            status, message = "unavailable", state["blocker"]
        elif state["plan"].intent == "unknown":
            question = follow_up
        elif state["quality"] != "irrelevant":
            financial_exact = asks_exact_financial(state["query"])
            other_aspects = set(state["plan"].aspects) - {"profitability", "investment"}
            if financial_exact and not other_aspects:
                financial = folded(state["query"])
                if "rentabilidad" in financial:
                    message = "Con las fuentes disponibles no se puede calcular la rentabilidad exacta para el caso consultado."
                elif "precio" in financial:
                    message = "Con las fuentes disponibles no se puede verificar un precio exacto para el producto consultado."
                else:
                    message = "La evidencia disponible es insuficiente para una estimación financiera exacta."
                limits.append("Faltan rendimiento medido, costos por lote, inversión, precio de venta y volumen comprometido. Una partida arancelaria agrupa productos y no aporta esos datos.")
                supported_market = [fact for fact in facts if fact.kind == "market"]
                if supported_market and lang == "es":
                    claims = [Claim(text=fact.text, evidence_ids=fact.refs, kind=fact.kind) for fact in supported_market]
                trace["reason"] = "financial_estimate_missing_inputs"
            elif lang == "es" and facts:
                synthesis = compose(settings, state["plan"], state["profile"], facts, evidence, state["deadline"])
                if synthesis:
                    message, claims, _, limits, mode, issue = synthesis
                    status = "answered" if state["quality"] == "sufficient" else "partial"
                    if issue:
                        trace["synthesis_fallback"] = issue
            else:
                try:
                    exploratory, issue = grounded_answer(settings, state["plan"], evidence, state["deadline"])
                    claims = exploratory or generate(settings, state["query"], evidence, state["deadline"])
                    if claims:
                        message = exploratory[0].text if exploratory else supported
                        status = "partial"
                        mode = ("verified_fallback" if issue else "grounded_rag") if exploratory else "evidence_only"
                    if issue:
                        trace["synthesis_fallback"] = issue
                except (ValueError, RuntimeError, OSError, ImportError, TimeoutError) as error:
                    status = "unavailable"
                    warnings.append(f"Generación local pendiente para esta consulta ({type(error).__name__}).")
        if not limits and state["plan"].intent in ("commercial", "mixed"):
            limits.append("La evidencia sectorial y aduanera requiere validar grado, volumen, precio, comprador y costos.")
        if not limits and state["assessment"]:
            limits.append("Las condiciones reportadas corresponden a la escala y materia prima de cada fuente.")
        if ("novel" in state["plan"].aspects and state.get("facts") and not state.get("blocker")
                and state["quality"] != "irrelevant"):
            exploratory, issue = grounded_answer(settings, state["plan"], state["best_evidence"], state["deadline"])
            evidence = list({item.evidence_id: item for item in evidence + state["best_evidence"]}.values())
            if exploratory:
                claims = exploratory + claims
                mode = "verified_fallback" if issue else "grounded_rag"
            else:
                mode = "evidence_only"
            if issue:
                trace["synthesis_fallback"] = issue
        trade = []
        if state["plan"].sql_params and not asks_exact_financial(state["query"]):
            trade = [item for item in evidence if item.kind == "sql"]
            if trade:
                claims.extend(Claim(text=item.span, evidence_ids=[item.evidence_id], kind="market") for item in trade[:3])
                if status == "abstained":
                    message = "Encontré registros en la serie aduanera solicitada."
                    status, mode = "partial", "synthesis"
        other_aspects = set(state["plan"].aspects) - {"profitability", "investment"}
        recommended = None
        if lang == "es" and status not in ("unavailable", "blocked") and state["plan"].intent != "unknown":
            aspects, scenarios, recommended = build_business(
                state["plan"], state["profile"], facts, options, state["materials"], claims, exploratory, len(trade),
            )
            by_intent = {part.intent: part for part in aspects}
            if asks_exact_financial(state["query"]) and other_aspects:
                message = "Las fuentes disponibles no aportan un valor financiero exacto para el producto y el caso consultados."
                limits.append("Para calcularlo, valida cantidades vendibles, costos de planta y precio neto con cotizaciones y compradores.")
            elif not asks_exact_financial(state["query"]):
                primary = next((by_intent[k] for k in ("investment", "profitability", "novel", "resources", "quality", "recommend", "quantity")
                                if k in by_intent), None)
                if primary and primary.intent == "quantity" and scenarios:
                    item = scenarios[0]
                    period = f" ({item.period})" if item.period else " para la cantidad declarada"
                    message = (f"El cálculo con el rendimiento del ensayo da {format_number(item.output_kg)} kg de "
                               f"hidrolizado en polvo{period}, si se reproducen las condiciones del estudio.")
                elif primary:
                    message = primary.text
                if status == "answered" and any(part.status == "insufficient" for part in aspects):
                    status = "partial"
        cited = {key for claim in claims for key in claim.evidence_ids}
        cited.update(key for option in options for key in option.assessment.evidence_ids)
        cited.update(key for option in options for note in option.applications + option.details for key in note.evidence_ids)
        cited.update(key for part in aspects for key in part.evidence_ids)
        cited.update(key for scenario in scenarios for key in scenario.evidence_ids)
        displayed_section = [item for item in evidence if item.evidence_id in cited]
        remainder = [item for item in evidence if item.evidence_id not in cited][:8]
        timings = dict(state["timings"])
        timings["generation"] = time.monotonic() - start
        result = ResponsePayload(
            user_language=lang, status=status, answer=message, cards=state["assessment"], claims=claims,
            limitations=limits, question_if_needed=question, trace_id=state["trace_id"],
            evidence=displayed_section + remainder, warnings=warnings, options=options, mode=mode,
            aspects=aspects, scenarios=scenarios, materials=state["materials"], recommended_option=recommended,
            retrieved_documents=len(set(state["retrieved"].values())), retrieved_fragments=len(state["retrieved"]),
        )
        return {"response": result, "timings": timings, "trace": trace}

    builder = StateGraph(State)
    for name, node in (
        ("gate", gate), ("profile_node", extract_profile), ("router", router), ("retrieve", retrieval),
        ("validate", validate), ("retry", retry), ("decision", decide), ("answer", answer),
    ):
        builder.add_node(name, node)
    builder.add_edge(START, "gate")
    builder.add_conditional_edges("gate", lambda state: "stop" if "response" in state else "profile",
                                  {"stop": END, "profile": "profile_node"})
    builder.add_edge("profile_node", "router")
    builder.add_edge("router", "retrieve")
    builder.add_edge("retrieve", "validate")
    builder.add_conditional_edges("validate", next_step, {"retry": "retry", "decision": "decision"})
    builder.add_edge("retry", "router")
    builder.add_edge("decision", "answer")
    builder.add_edge("answer", END)
    return builder.compile()


def execute(settings, query, progress=None, *, conversation=None, explore_option=None, explore_route=None):
    now = time.monotonic()
    initial = {
        "query": query, "trace_id": uuid4().hex[:12], "started": now,
        "deadline": now + settings.time_budget_seconds, "attempts": 0, "timings": {},
    }
    if conversation is not None:
        initial.update(conversation=conversation, explore_option=explore_option, explore_route=explore_route)
    flow = workflow(settings)
    config = {"recursion_limit": 24}
    if progress is None:
        final = flow.invoke(initial, config=config)
    else:
        for event, update in flow.stream(initial, config=config, stream_mode=["updates", "values"]):
            if event == "values":
                final = update
            else:
                for node in update:
                    progress(node)
    elapsed = time.monotonic() - now
    final["timings"]["overall"] = elapsed
    final["response"] = final["response"].model_copy(update={"elapsed_seconds": elapsed})
    return final
