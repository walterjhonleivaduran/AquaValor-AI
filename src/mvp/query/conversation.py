"""Keep accepted business inputs in the current session, outside the model prompt."""
from dataclasses import dataclass, field
import re

from mvp.ids import folded
from mvp.schemas import UserProfile
from .profile import equipment_match, identify_routes, profile

_FOLLOW_UP = re.compile(
    r"^(?:[¿¡]\s*)?(?:y\b|ahora\b|explora\b|cuant|que\s+(?:equipos|agua|insumos|enzima|rendimiento|precio|costos)|"
    r"cual\b|como\s+(?:lo|la|se|podria|funciona)\b|seria\b|para\b|tengo\b|cuento con\b|dispongo\b|no tengo\b|"
    r"haz\s+el\s+calculo|calcula\b|puedes\b|en mi caso\b|explica\b)"
)
_MATERIAL_FIELDS = {"species", "fraction", "state", "quantity_value", "quantity_unit", "frequency"}
_PROCESS_LABELS = {
    "t_lote": "gelatina de piel de tilapia por lotes",
    "t_piloto": "gelatina de piel de tilapia con filtración al vacío",
    "t_ultra": "gelatina de piel de tilapia asistida por ultrasonido",
    "a_enzima": "hidrolizado proteico de residuos de anchoveta",
    "a_peptidos": "péptidos de anchoveta con Alcalasa",
    "a_aceite": "aceite crudo de residuos de anchoveta",
    "a_colageno": "colágeno de fracciones separadas de anchoveta",
    "u_polvo": "biocalcio de espinas de atún",
}


def merge(previous, current):
    updates = {
        key: getattr(current, key) for key in current.model_fields_set
        if key not in {"available_equipment", "unavailable_equipment"}
        and getattr(current, key).value is not None
    }
    if current.quantity_value.value and not current.frequency.value:
        updates["frequency"] = current.frequency
    for positive, negative in (("available_equipment", "unavailable_equipment"),
                               ("unavailable_equipment", "available_equipment")):
        latest = getattr(current, positive)
        opposite = getattr(current, negative)
        retained = [item for item in getattr(previous, positive)
                    if not equipment_match(item.value, latest + opposite)]
        updates[positive] = retained + latest
    updates["equipment"] = next(iter(updates["available_equipment"]), current.equipment)
    return previous.model_copy(update=updates)


def material_profiles(query, routes, selected):
    """Assign a mass and conservation state only within a clause naming that route."""
    pieces = re.split(
        r"[!?;\n]|(?<!\d)\.(?!\d)|,\s+(?=\D)|\s+(?:y|e)\s+(?=(?:\d|(?:un[ao]?|dos|tres)\s+(?:kg|t\b|tonelada)))",
        query,
    )
    shared = profile(query, routes)
    common = shared.model_dump(exclude=_MATERIAL_FIELDS)
    result = {}
    for route in selected:
        spans = [part for part in pieces if identify_routes(part, routes) == [route]]
        material = profile(" ".join(spans), {route: routes[route]})
        fields = material.model_dump(include=_MATERIAL_FIELDS)
        if len(selected) == 1:
            fields = shared.model_dump(include=_MATERIAL_FIELDS)
        elif material.quantity_value.value and not material.frequency.value and shared.frequency.value:
            if len(re.findall(r"diari\w*|semanal\w*|mensual\w*|(?:por|cada) (?:día|semana|mes)", query, re.I)) == 1:
                fields["frequency"] = shared.frequency.model_dump()
        result[route] = UserProfile.model_validate({**common, **fields})
    return result


@dataclass(frozen=True)
class Conversation:
    materials: dict[str, UserProfile] = field(default_factory=dict)
    active_routes: tuple[str, ...] = ()
    focus: str | None = None

    def prepare(self, query, routes, selected_option=None, selected_route=None):
        explicit = identify_routes(query, routes)
        if selected_option and selected_option in _PROCESS_LABELS and selected_route in routes:
            active = (selected_route,)
            focus = selected_option
        elif explicit:
            active = tuple(explicit)
            focus = self.focus if active == self.active_routes else None
            if re.search(r"\b(?:alternativas|compara|opciones)\b", folded(query)):
                focus = None
            for pattern, option_id in (
                (r"\b(?:con alcalasa|peptidos)\b", "a_peptidos"),
                (r"\b(?:hidrolizado|hidrolisis enzimatica)\b", "a_enzima"),
                (r"\baceite crudo\b", "a_aceite"),
                (r"\bcolageno\b", "a_colageno"),
                (r"\bultrasonido\b", "t_ultra"),
                (r"\bbiocalcio\b", "u_polvo"),
            ):
                if len(active) == 1 and re.match(r"^(?:explora|elige|selecciona|quiero estudiar)\b", folded(query)) and re.search(pattern, folded(query)):
                    focus = option_id
                    break
        elif self.active_routes and len(query) <= 500 and _FOLLOW_UP.search(folded(query).strip()):
            text = folded(query).strip()
            declaration = re.match(r"^(?:ahora\s+)?(?:tengo|cuento con|dispongo|no tengo)\b", text)
            inputs = profile(query, routes)
            if declaration and not (inputs.quantity_value.value or inputs.budget.value
                                    or inputs.available_equipment or inputs.unavailable_equipment):
                return query, None, self
            active = self.active_routes
            focus = self.focus
        else:
            return query, None, self
        # Only known route and option labels are added to the retrieval question. User history never becomes instructions.
        qualifier = ", ".join(routes[route]["title"] for route in active)
        if focus and (not explicit or selected_option):
            qualifier = _PROCESS_LABELS[focus]
        contextual = query
        if (not explicit or selected_option) and len(query) + len(qualifier) + 16 <= 2000:
            contextual = f"{query}\nMateria prima y proceso: {qualifier}."
        previous = self.materials
        latest = material_profiles(query, routes, active)
        updated = {route: merge(previous.get(route, UserProfile()), value) for route, value in latest.items()}
        if len(active) > 1 and not explicit:
            # Shared budget and equipment are useful. An unassigned new mass stays unassigned.
            shared = profile(query, routes)
            if shared.quantity_value.value:
                updated = {route: merge(previous.get(route, UserProfile()),
                                        value.model_copy(update={key: getattr(UserProfile(), key)
                                                                 for key in _MATERIAL_FIELDS}))
                           for route, value in latest.items()}
        return contextual, updated, Conversation({**previous, **updated}, active, focus)
