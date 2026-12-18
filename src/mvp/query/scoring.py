"""Evaluate study strength, plant fit and commercial evidence with the configured weights."""
from decimal import Decimal, ROUND_HALF_UP

from mvp.config import definitions, read_yaml
from mvp.ids import folded
from mvp.schemas import RouteAssessment
from .profile import equipment_match, matching


def equipment_fit(required, profile):
    reuse, verify, acquire = [], [], []
    for equipment in required:
        if equipment_match(equipment, profile.unavailable_equipment):
            acquire.append(equipment)
        elif equipment_match(equipment, profile.available_equipment):
            reuse.append(equipment)
        else:
            verify.append(equipment)
    return reuse, verify, acquire


def stars_for(assessment):
    if assessment is None or assessment.score is None:
        return None
    return float((Decimal(str(assessment.score)) * 10).quantize(Decimal("1"), rounding=ROUND_HALF_UP) / 2)


def assess_option(settings, fact, profile, evidence, market, equipment):
    weights = read_yaml(settings.config_dir / "decision_weights.yaml")
    reuse, verify, acquire = equipment
    scale = fact.scale
    state = folded(str(profile.state.value or ""))
    matches = bool(state and any(folded(term) in state for term in fact.tested_states))
    fraction = str(profile.fraction.value or "")
    fraction_veto = bool(fraction and not matching(fraction, definitions(settings.config_dir)[fact.route]["fraction"]))
    state_veto = bool(state and fact.tested_states and not matches)
    veto = fraction_veto or state_veto
    reasons = []
    if fraction_veto:
        reasons.append(f"La fracción declarada ({fraction}) difiere de la estudiada.")
    if state_veto:
        reasons.append(f"El estado declarado ({profile.state.value}) no coincide con el estudiado en esta variante.")
    elif matches:
        reasons.append(f"El ensayo incluyó el estado declarado ({profile.state.value}).")
    elif fact.tested_states:
        reasons.append("Confirma el estado de la materia prima antes de replicar el ensayo.")

    direct = any(e.route == fact.route and e.grade == "Directa" for e in evidence)
    technical = (1.0 if scale == "Piloto" else .75) if direct else .5
    # Partial matches are not treated as owned or ready to operate. Unlisted equipment earns no credit.
    shell = " ".join(folded(str(item.value)) for item in profile.available_equipment)
    thermal_check = ("calentamiento" in shell and "tanque" in shell and
                     any("control" in folded(equipment) for equipment in verify))
    resources = None
    if acquire or reuse or thermal_check:
        equipment_credit = (len(reuse) + (.5 if thermal_check else 0)) / len(fact.equipment)
        resources = min(1.0, equipment_credit)
        reasons.append("El equipo declarado debe confirmarse por capacidad, materiales y control del proceso.")
    commercial = .5 if any(note.kind == "application" for note in market) else .25 if market else None
    if commercial is not None:
        reasons.append("La información comercial orienta qué validar con compradores.")
    criteria = {"evidencia": technical, "recursos": resources, "mercado": commercial, "economia": None}
    observed = {key: weight for key, weight in weights.items() if criteria[key] is not None}
    coverage = sum(observed.values())
    score = None
    if coverage >= .7 and resources is not None and not veto and not acquire:
        # Use the original weight of each criterion. Unknown evidence earns no points.
        score = round(sum(weight * criteria[key] for key, weight in observed.items()), 8)
    fit = "incompatible" if veto else "conditional" if acquire or verify or not matches else "compatible"
    technical_label = f"Estudiado a escala {scale.lower()}" if scale else "Procedimiento descrito en la literatura"
    market_label = ("Aplicaciones descritas; ventas por validar" if commercial == .5 else
                    "Contexto sectorial disponible" if commercial is not None else "Información comercial por reunir")
    return RouteAssessment(
        route_id=fact.route, eligibility=fit, criteria=criteria, weights=weights, score=score,
        coverage=coverage, technical_status=technical_label, commercial_status=market_label,
        economic_status="Faltan costos y precios del producto para estimar viabilidad",
        missing_inputs=["capacidad por etapa", "especificaciones y compradores del grado obtenido", "costos y precios locales"],
        evidence_ids=list(dict.fromkeys([*fact.refs, *(key for note in market for key in note.refs)])),
        reasons=reasons,
    )


def rank_options(options):
    def priority(option):
        card = option.assessment
        equipment = card.criteria["recursos"] or 0
        return (not option.acquire, card.eligibility == "compatible",
                card.criteria["evidencia"], equipment, card.criteria["mercado"] or 0)

    candidates = [option for option in options if option.assessment and option.assessment.eligibility != "incompatible"
                  and option.assessment.criteria["evidencia"] >= .75 and not option.acquire]
    if candidates and all(option.assessment.score is not None for option in candidates):
        return max(candidates, key=lambda option: (option.assessment.score, priority(option)))
    return max(candidates, key=priority) if candidates else None
