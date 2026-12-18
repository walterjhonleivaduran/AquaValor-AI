import re
import time
from typing import Literal

from mvp.config import definitions, read_yaml
from mvp.ids import folded
from mvp.schemas import Contract, Domain, Method, RetrievalPlan, Route, TradeParams
from .generation import local_generator
from .profile import identify_routes

_ECONOMIC = re.compile(r"\b(?:mercado|precio|compr|client|rentab|inver|ingreso|presupuesto|cost[eo]s?|econom|import|export|arancel|comercial|negocio|vender|price|market|trade|demand|demanda|budget|orcamento|hs\b)", re.I)
_TECHNICAL = re.compile(r"\b(?:como|how|produc|proces|extra|elabor|obten|prepar|tecnic|techni|escala|equipos?|tratam|congel|fresc)", re.I)
_TRADE = re.compile(r"\b(?:import|export|arancel|subpartida|partida|hs\b|eurostat|trade)", re.I)
_FEASIBILITY = re.compile(r"\b(?:rentabilidad|rentable|inversion|invertir|presupuesto|budget|orcamento|return on investment)\b")

_ASPECTS = {
    "process": r"\b(?:como\s+(?:(?:puedo|podria|se puede|se)\s+)?(?:obten|aprovech|produc|hac|elabor)|por donde|que (?:proceso|puedo hacer)|explica el proceso)",
    "equipment": r"\b(?:equip(?:o|amiento)|maquinari|que (?:tecnologia|materiales)|que necesito para proces)",
    "parameters": r"\b(?:condiciones de procesamiento|condiciones (?:optimas|de extraccion|se recomiendan)|temperatura|tiempo de (?:proceso|extraccion)|parametros)",
    "options": r"\b(?:alternativ|opcion|variante|compar|diferencia|que productos|que proceso evitar)",
    "buyers": r"\b(?:comprador|comprar|clientes?|a quien (?:le )?vend|a que tipo de cliente|a que sectores?|sectores? (?:industriales?|compradores?)|oportunidades? comerciales|a quien se lo)",
    "recommend": r"\b(?:recomiend|recomend|conviene|prioriz|evaluar primero|por donde (?:emp|arr)|que alternativa podria evaluar)",
    "quantity": r"\b(?:cuant[oa]s?\s+(?:kg|kilos|kilogramos|polvo|producto|cantidad)|cuanto (?:podria|obtendria|se obtendria|saldria|produciria)|que rendimiento(?: de [^?.!,;]{2,50})?\s+(?:obtendria|lograria|podria obtener)|estima(?:r|cion)?\s+(?:el )?rendimiento|cuant[oa]s?\s+hidrolizado)",
    "quality": r"\b(?:que calidad|calidad (?:midio|mide|midieron|evaluaron|reporto)|especificaciones de calidad|controles? de calidad|niveles? de (?:calcio|fosforo))",
    "resources": r"\b(?:cuant[oa]s?\s+(?:(?:litros?|kilos?|kg)\s+de\s+)?(?:agua|enzima|insumos?|maltodextrina)|consumo de (?:agua|enzima|insumos?|energia)|capacidad (?:de procesamiento|por lote)|balance de (?:agua|masa))",
    "investment": r"\b(?:invertir|inversion|capex|capital inicial|cuanto (?:cuesta|costaria) montar)",
    "profitability": r"\b(?:rentab|ganancia|margen|beneficio neto|retorno|punto de equilibrio|opex|precio\s+exact|costos? de (?:produccion|operacion)|ingresos?)",
    "novel": r"\b(?:malla|tamiz|micr[oó]metr|granulometr|bloom|viscosidad|(?:secaron|seco|secado)\s+en\s+horno|capacidad emulsi|composicion proximal|histamina|punto isoelec|hidroxiprolina)\w*",
    "trade": r"\b(?:serie|eurostat|hs\s*\d{6})\b",
}


def aspects_of(query):
    text = folded(query)
    aspects = [intent for intent, pattern in _ASPECTS.items() if re.search(pattern, text)]
    # Specific experimental questions need passage-level evidence even if they also mention temperature.
    if "novel" in aspects and "parameters" in aspects and "condiciones" not in text:
        aspects.remove("parameters")
    if not aspects and re.search(r"\b(?:que\s+(?:valor|dato|resultado|metodo|dosis|reactivo|propiedad|concentracion)|"
                                r"cual\s+(?:fue|era|es la concentracion)|se midio|se determino|se reporto)\b", text):
        aspects.append("novel")
    return aspects


def asks_for_options(query):
    return bool(re.search(r"\b(?:alternativ|productos\b|opciones\b|options\b|opcoes\b|coproduct)", folded(query)))


def asks_exact_financial(query):
    return bool(re.search(
        r"\b(?:precio|rentabilidad|margen|price|profitability|preco|rentabilidade)\w*\b.{0,24}\b(?:exact|exat)\w*"
        r"|\b(?:exact|exat)\w*\s+(?:price|profitability|preco|rentabilidade)\b", folded(query),
    ))


class RouterOutput(Contract):
    intent: Literal["technical", "commercial", "mixed", "unknown"]
    graph: bool


def intent_and_routes(query, routes):
    text = folded(query)
    commercial = bool(_ECONOMIC.search(text))
    technical = bool(_TECHNICAL.search(text))
    selected = identify_routes(query, routes)
    mixed = commercial and (technical or (selected and _FEASIBILITY.search(text)))
    intent = "mixed" if mixed else "commercial" if commercial else "technical" if selected else "unknown"
    return intent, selected


def rule_plan(settings, query, retry=0):
    routes = definitions(settings.config_dir)
    intent, selected = intent_and_routes(query, routes)
    aspects = aspects_of(query)
    if not selected and intent == "unknown" and re.search(
        r"\b(?:pescad\w*|pesquer\w*|salmon|sardina|merluza|jurel|caballa|calamar|pota|trucha)\b", folded(query)
    ):
        intent = "technical"
    if selected and {"investment", "profitability"} & set(aspects):
        intent = "mixed"
    if not selected and intent == "commercial" and not re.search(
        r"\b(?:pescad|pesquer|aquacul|acuicul|marin|fish|eurostat|350300|350400|283526)", folded(query)
    ):
        intent = "unknown"
    domains = [Domain.tech, Domain.econ] if intent == "mixed" else [Domain.econ] if intent == "commercial" else [Domain.tech]
    if intent == "commercial" and selected and ("buyers" in aspects or re.search(
            r"\b(?:oportunidad|opportunit|aplicacion|application)\w*", folded(query))):
        domains.append(Domain.tech)
    methods = [Method.lexical, Method.semantic]
    if selected and Domain.tech in domains:
        methods.append(Method.graph)
    params = None
    if Domain.econ in domains and _TRADE.search(folded(query)):
        hs = re.search(r"\b(?:350300|350400|283526)\b", query)
        code = hs.group() if hs else routes[selected[0]]["hs"] if len(selected) == 1 else None
        if code:
            cat = read_yaml(settings.config_dir / "sql_operations.yaml")["trade_series"]
            years = re.findall(r"\b202[0-9]\b", query)
            start = min(years) + "-01" if years else "2024-01"
            end = max(years) + "-12" if years else "2025-12"
            params = TradeParams(hs=code, start=start, end=end, limit=cat["default_limit"])
            methods.append(Method.sql)
    return RetrievalPlan(
        query=query, intent=intent, domains=domains, methods=methods,
        filters=selected, top_k=settings.fused_k, retry=retry,
        allowed_operation="trade_series" if params else None, sql_params=params,
        reason="Plan local validado contra el catálogo de operaciones.", aspects=aspects,
    )


def build_plan(settings, query, retry, deadline):
    base = rule_plan(settings, query, retry)
    if retry or base.intent == "unknown":
        return base, []
    if base.filters and (base.aspects or _ECONOMIC.search(folded(query)) or _TECHNICAL.search(folded(query))):
        return base.model_copy(update={"reason": "Ruta y propósito explícitos en la consulta. Plan validado por reglas."}), []
    data = {
        "consulta": query, "intents_validos": ["technical", "commercial", "mixed", "unknown"],
        "dominios_permitidos": [x.value for x in base.domains],
        "metodos_permitidos": [x.value for x in base.methods],
    }
    instruction = (
        "Clasifica la consulta de un sistema de subproductos pesqueros. Emite únicamente JSON. "
        "Selecciona dominios y métodos del catálogo. Usa 'graph' solo si son útiles las relaciones. "
        "'sql' solo se permite si figura en el catálogo del backend y la consulta trata una serie aduanera."
    )
    for i in range(2):
        try:
            result = local_generator(settings).receive(instruction, data, RouterOutput, 35, min(deadline, time.monotonic() + 30))
            methods = [Method.lexical, Method.semantic]
            if result.graph and Method.graph in base.methods:
                methods.append(Method.graph)
            if base.sql_params:
                methods.append(Method.sql)
            return base.model_copy(update={
                "methods": methods,
                "reason": "Clasificación local contrastada con el catálogo y la cobertura solicitada.",
            }), []
        except (ValueError, RuntimeError, OSError, ImportError, TimeoutError):
            data["reparacion"] = "Repite solo con los dominios y métodos permitidos de la lista."
    return base, ["Router degradado para esta consulta: se usó el plan documental validado."]
