import math
import re
import time

from pydantic import Field

from mvp.ids import folded
from mvp.schemas import Contract, ProfileValue, UserProfile

_PATTERNS = {
    "state": r"\b(?:fresc[oa]s?|fresh|congelad[oa]s?|frozen|salad[oa]s?|refrigerad[oa]s?|precocid[oa]s?)\b",
    "frequency": r"\b(?:diariamente|diari[oa]s?|mensual(?:es)?|semanal(?:es)?|al día|por día|cada día|por semana|a la semana|cada semana|al mes|por mes|cada mes)\b",
    "scale": r"\b(?:escala piloto|escala industrial|escala laboratorio|laboratorio|piloto|industrial)\b",
    "location": r"\b(?:Perú|Peru|Coishco|Áncash|Ancash|Piura|Chimbote|Lima|Pisco|Brasil|Ecuador|Unión Europea)\b",
    "constraints": r"\b(?:sin|no dispongo de|no cuento con|no tengo|carezco de|without)\s+[^,.!?;]{2,70}",
    "business_goal": r"\b(?:desarrollar un producto de valor comercial|valor comercial|vender|comercializar|exportar|lanzar un producto|negocio rentable|para venta)\b",
}
_NUMBER = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_COUNT_WORDS = dict(zip("un una uno dos tres cuatro cinco seis siete ocho nueve diez once doce".split(),
                        [1, 1, 1, *range(2, 13)], strict=True))
_MASS = re.compile(
    rf"(?<![\w\d.,-])(?P<value>{_NUMBER}|{'|'.join(_COUNT_WORDS)})\s*(?P<unit>kg|g|t|toneladas?|kilogramos?)\b",
    re.I,
)
_MONEY = re.compile(
    rf"(?P<currency>S/|USD|PEN|EUR|US\$|€)\s*(?P<amount>{_NUMBER})", re.I,
)
_EQUIPMENT = re.compile(
    r"\b(?:bano de agua|bano maria|tanques?(?: de acero inoxidable| con agitacion)?|sistema de calentamiento|sistema de secado|camara de congelacion|reactor|centrifuga|secador(?: por atomizacion)?|"
    r"autoclave|ultrasonido|liofilizador|molin[oa]|filtro|prensa|horno|centrifuge)\b"
)
_AVAILABLE = re.compile(r"\b(?:tengo|dispongo de|cuento con|tenemos|equipado con)\b")
_UNAVAILABLE = re.compile(r"\b(?:sin|no tengo|no tenemos|no dispongo de|no cuento con|carezco de)\b")


def matching(text, choices):
    source = folded(text)
    for word in sorted(set(choices), key=len, reverse=True):
        needle = folded(word)
        match = re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", source)
        if match:
            return text[match.start():match.end()]
    return None


def equipment_match(value, declared):
    left = folded(value)
    def normalize_equipment(text):
        text = folded(text)
        text = re.sub(r"\btanques\b", "tanque", text)
        return re.sub(r"\bequipo de |\bsistema de ", "", text)

    left = normalize_equipment(left)
    return any(left == normalize_equipment(item.value) for item in declared if item.value)


def identify_routes(query, routes):
    species = [key for key, items in routes.items() if matching(query, items["species"])]
    if species:
        return species
    return [key for key, items in routes.items() if matching(query, items["products"])]


def profile(query, routes):
    payload = {}
    for field, synonyms in (("species", "species"), ("fraction", "fraction"), ("goal", "products")):
        found = matching(query, [alias for item in routes.values() for alias in item[synonyms]])
        if found:
            payload[field] = ProfileValue(value=found, origin="explicit", span=found)
    for field, pattern in _PATTERNS.items():
        hit = re.search(pattern, query, re.I)
        if field == "state" and not hit:
            raw = re.search(r"\b(?:espinas?|huesos?|piel(?:es)?|residuos?|recortes?)\s+(crud[oa]s?|sec[oa]s?)\b", query, re.I)
            if raw:
                payload[field] = ProfileValue(value=raw.group(1), origin="explicit", span=raw.group(1))
        if hit:
            payload[field] = ProfileValue(value=hit.group(), origin="explicit", span=hit.group())
    equipment = {"available_equipment": [], "unavailable_equipment": []}
    plain = folded(query)
    for item in _EQUIPMENT.finditer(plain):
        preceding = re.split(r"[.!?;]|\bpero\b|\by\s+(?=no\b)", plain[:item.start()])[-1]
        negations = list(_UNAVAILABLE.finditer(preceding))
        affirmations = list(_AVAILABLE.finditer(preceding))
        negative = negations and (not affirmations or negations[-1].end() >= affirmations[-1].end())
        cue = negations[-1] if negative else affirmations[-1] if affirmations else None
        if cue and len(preceding) - cue.end() <= 150:
            raw = query[item.start():item.end()]
            key = "unavailable_equipment" if negative else "available_equipment"
            equipment[key].append(ProfileValue(value=raw, origin="explicit", span=raw))
    payload.update(equipment)
    if equipment["available_equipment"]:
        payload["equipment"] = equipment["available_equipment"][0]
    weights = list(_MASS.finditer(query))
    weight = weights[0] if len(weights) == 1 else next((
        w for w in weights
        if re.match(r"\s*(?:(?:por|al)\s+\w+\s+|diari\w+\s+|semanal\w*\s+)?de\s+(?:piel|recorte|hueso|espina|residuo|subproducto)",
                    folded(query[w.end():]))
    ), None)
    if weight:
        number = _COUNT_WORDS.get(folded(weight["value"])) or re.sub(r"\s", "", weight["value"]).replace(",", ".")
        parsed = float(number)
        if math.isfinite(parsed) and parsed > 0:
            payload["quantity_value"] = ProfileValue(value=parsed, origin="explicit", span=weight["value"])
            payload["quantity_unit"] = ProfileValue(value=weight["unit"], origin="explicit", span=weight["unit"])
    budget = next((amount for amount in _MONEY.finditer(query)
                   if not re.search(r"\b(?:precio|costo|ingreso|venta)\b", folded(query[max(0, amount.start()-30):amount.start()]))
                   and not re.match(r"\s*(?:/|por)\s*(?:kg|kilo|tonelada)\b", query[amount.end():], re.I)), None)
    if budget:
        amount = re.sub(r"\s", "", budget["amount"]).replace(",", ".")
        parsed = float(amount)
        if math.isfinite(parsed):
            payload["budget"] = ProfileValue(value=parsed, origin="explicit", span=budget["amount"])
            payload["currency"] = ProfileValue(value=budget["currency"], origin="explicit", span=budget["currency"])
    return UserProfile(**payload)


class AmbiguousProfile(Contract):
    equipment: str | None = Field(default=None, max_length=60)
    location: str | None = Field(default=None, max_length=60)


def enrich_if_ambiguous(settings, query, initial, deadline):
    cue = re.search(r"\b(?:cuento con|solo dispongo de|we have|trabalho com|mi planta en)\b", folded(query))
    if not cue or initial.equipment.value or _MONEY.search(query[cue.end():]):
        return initial
    from .generation import local_generator

    try:
        suggestion = local_generator(settings).receive(
            "Extrae solo equipo o lugar mencionados expl\u00edcitamente. Copia la subcadena exacta o usa null.",
            {"query": query}, AmbiguousProfile, 50, min(deadline, time.monotonic()+20),
        )
    except (OSError, ValueError, RuntimeError, ImportError, TimeoutError):
        return initial
    updates = {}
    for field, value in suggestion.model_dump().items():
        if value and getattr(initial,field).value is None and value in query and len(value.split()) <= 6 and not _MONEY.search(value):
            updates[field] = ProfileValue(value=value, span=value, origin="explicit")
    return initial.model_copy(update=updates)
