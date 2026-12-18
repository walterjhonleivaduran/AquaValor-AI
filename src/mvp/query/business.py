"""Respond to each requested aspect using verified processes and explicit inputs."""
from decimal import Decimal
import re

from mvp.ids import folded
from mvp.schemas import AnswerAspect, Scenario
from .profile import matching
from .scoring import rank_options
from .synthesis import format_number


def mass_kg(profile):
    if not profile.quantity_value.value or not profile.quantity_unit.value:
        return None
    value = Decimal(str(profile.quantity_value.value))
    unit = folded(profile.quantity_unit.value)
    return value * (Decimal(1000) if unit.startswith("t") else Decimal("0.001") if unit == "g" else Decimal(1))


def scenario_for(profile, fact):
    if not fact or not fact.yield_basis:
        return None
    input_kg = mass_kg(profile)
    if input_kg is None or not profile.species.value or not profile.fraction.value:
        return None
    if fact.route == "anchoveta" and not matching(str(profile.fraction.value),
                                                ["residuo", "residuos", "recorte", "recortes", "subproducto", "subproductos"]):
        return None
    state = folded(str(profile.state.value or ""))
    if fact.yield_basis.fresh_only and state and not state.startswith("fresc"):
        return None
    rate = Decimal(str(fact.yield_basis.percent))
    return Scenario(
        input_kg=float(input_kg), rate_percent=float(rate), output_kg=float(input_kg * rate / 100),
        period=profile.frequency.value, reported_basis=fact.yield_basis.basis,
        assumption=("El cálculo supone residuos frescos de composición y humedad comparables, con la separación y el secado del estudio. "
                    "Mide materia prima y polvo por lote antes de proyectar la producción de la planta."),
        evidence_ids=fact.refs,
    )


def resource_estimate(query, profile, fact):
    mass = mass_kg(profile)
    state = folded(str(profile.state.value or ""))
    fraction = folded(str(profile.fraction.value or ""))
    if (fact is None or mass is None or not matching(fraction, ["residuos", "residuo", "recortes", "recorte",
                                                                "subproductos", "subproducto"])
            or state and not state.startswith("fresc")):
        return None
    text = folded(query)
    period = f" ({profile.frequency.value})" if profile.frequency.value else " para la cantidad declarada"
    scale = f"Con {format_number(float(mass))} kg de residuos{period}, el ensayo piloto permite plantear este escenario. "
    quantities = []
    if any(term in text for term in ("agua", "insumo", "balance")):
        water = format_number(float(mass))
        quantities.append(f"Agua añadida a hidrólisis, {water} kg × 1 = {water} kg, aproximadamente {water} L "
                          "si se interpreta la relación 1 a 1 en masa y se adopta 1 kg/L. "
                          "Falta medir el agua de lavado, limpieza y servicios.")
    if any(term in text for term in ("enzima", "insumo", "balance")):
        enzyme = format_number(float(mass * Decimal("0.017")))
        quantities.append(f"Enzima, {format_number(float(mass))} kg × 1,7 % = {enzyme} kg, "
                          "si se reproduce la dosificación sobre el sustrato del ensayo.")
    if "capacidad" in text:
        quantities.append("Para estimar capacidad faltan volumen útil por lote, tiempo de carga y descarga, "
                          "y rendimiento del separador y del secador.")
    if not quantities:
        return None
    return scale + " ".join(quantities) + " Confirma frescura, composición y concentración del insumo antes de aplicarlo.", fact.refs


def declared_price(query, label):
    pattern = (
        rf"\b{label}\s+(?:de\s+)?(s/|pen|usd|eur|us\$|€)\s*"
        r"(\d+(?:[.,]\d{1,2})?)\s*(?:/|por\s+)(?:kg|kilo(?:gramo)?)\s+de\s+(?:polvo|hidrolizado\s+en\s+polvo)\b"
    )
    match = re.search(pattern, folded(query))
    if not match:
        return None
    currency = {"s/": "PEN", "us$": "USD", "€": "EUR"}.get(match[1], match[1].upper())
    return Decimal(match[2].replace(",", ".")), currency


def build_business(plan, profile, facts, options, materials, claims, exploratory, trade_count):
    results = {}
    selected = rank_options(options)
    chosen_profile = materials.get(selected.route_id, profile) if selected else profile
    location = f" en {profile.location.value}" if profile.location.value else " en tu localidad"
    selected_refs = selected.evidence_ids if selected else []
    query = folded(plan.query)

    def record(intent, status, value, refs=()):
        results[intent] = AnswerAspect(intent=intent, status=status, text=value, evidence_ids=list(dict.fromkeys(refs))[:12])

    for intent, kinds in (("process", {"process"}), ("parameters", {"process", "outcome"})):
        relevant = [claim for claim in claims if claim.kind in kinds]
        if relevant:
            lead = relevant[0]
            record(intent, "supported", lead.text, lead.evidence_ids)

    if options:
        conditions = " ".join(item.conditions or "" for item in options)
        line = "Las tecnologías se comparan por materia prima, escala del estudio, equipos y aplicaciones."
        if "piel húmeda" in conditions and "piel limpia y seca" in conditions:
            line += " Los rendimientos sobre piel húmeda y piel seca usan bases distintas."
        record("options", "supported" if len(options) > 1 else "conditional", line,
               [key for item in options for key in item.evidence_ids])

    option = selected or (options[0] if len(options) == 1 else None)
    if option and option.equipment:
        line = f"Para {option.title.lower()}, confirma la capacidad y el control de los equipos de la línea."
        available = [str(item.value) for item in chosen_profile.available_equipment]
        declared = ", ".join(available)
        if option.reuse:
            line += " Puedes aprovechar, previa verificación de capacidad, " + ", ".join(option.reuse) + "."
        if declared and not option.reuse:
            line += f" Revisa si {declared} cumplen la función y capacidad requeridas."
        if option.verify_equipment:
            line += " Por confirmar en planta: " + ", ".join(option.verify_equipment) + ". Si alguna etapa falta, cotiza el equipo o acceso para el ensayo."
        if option.acquire:
            line += " Consigue acceso o cotiza " + ", ".join(option.acquire) + "."
        if option.option_id == "t_lote" and any("congelación" in name for name in available):
            line += " Puedes usar la cámara para conservar la piel antes del ensayo. Verifica la temperatura y el manejo del lote."
        record("equipment", "conditional", line, option.evidence_ids)

    if selected:
        line = "Recomiendo primero un ensayo piloto de " + selected.title.lower() + ". "
        competitors = [option for option in options if option.option_id != selected.option_id]
        if competitors:
            basis = "se estudió a escala piloto" if selected.scale == "Piloto" else "aprovecha una extracción térmica por lotes"
            line += f"Es el punto de partida porque {basis}."
            if any(item.acquire for item in competitors):
                line += " Otras variantes requieren equipos que declaraste no tener."
            if any(item.route_id != selected.route_id for item in competitors):
                line += " Para las otras materias primas, confirma su preparación y realiza ensayos independientes."
        if chosen_profile.quantity_value.value:
            line += f" De los {format_number(chosen_profile.quantity_value.value)} {chosen_profile.quantity_unit.value}"
            if chosen_profile.frequency.value:
                line += f" ({chosen_profile.frequency.value})"
            line += ", destina una parte al primer lote y mide rendimiento y capacidad."
        if chosen_profile.budget.value is not None:
            line += f" Usa {chosen_profile.currency.value} {format_number(chosen_profile.budget.value)} como techo para comparar cotizaciones."
        line += " Antes de escalar, verifica calidad, costo por lote e interés de compra."
        record("recommend", "conditional", line, selected_refs)

    if "buyers" in plan.aspects:
        sectors = [fact for fact in facts if fact.kind == "application"]
        if "aceite" in query and "options" not in plan.aspects:
            sectors = []
        line = "En la evidencia recuperada no identifiqué compradores concretos con compra confirmada para tu producto."
        refs = []
        if sectors:
            summaries = {
                "t_usos": "gelatina para formuladores de alimentos y, tras validar el grado, cosmética y farmacéutica",
                "m_usos": "hidrolizado para formuladores de alimentos",
                "m_pienso": "fabricantes de piensos",
                "m_suplementos": "formuladores de suplementos",
                "u_usos": "biocalcio como ingrediente potencial para fabricantes de suplementos",
            }
            names = [summaries[fact.id] for fact in sectors if fact.id in summaries]
            if names:
                line += " Segmentos que puedes explorar: " + "; ".join(names) + "."
            refs.extend(key for fact in sectors for key in fact.refs)
        oil = next((fact for fact in facts if fact.id == "m_aceite"), None)
        if oil and ("aceite" in query or "options" in plan.aspects):
            line += " Para el aceite crudo, consulta a procesadores de aceite de pescado qué grado reciben."
            refs.extend(oil.refs)
        line += f" Solicita especificaciones, volumen y precio entregado{location}."
        record("buyers", "conditional" if refs else "insufficient", line, refs)

    if "investment" in plan.aspects:
        line = (f"La inversión necesaria{location} no puede cuantificarse con la evidencia recuperada. "
                "Cotiza capacidad por etapa, compra o servicio para equipos pendientes, instalación y adecuación. "
                "Estima por separado el capital de trabajo.")
        if profile.budget.value:
            line += f" Contrasta las cotizaciones con el presupuesto declarado de {profile.currency.value} {format_number(profile.budget.value)}."
        record("investment", "insufficient", line)
    if "profitability" in plan.aspects:
        line = (f"Faltan datos para estimar rentabilidad{location}. Mide los kg vendibles y cotiza insumos, energía, "
                "agua, mano de obra, análisis y logística. Calcula ingresos con kg vendibles × precio neto acordado. "
                "Con la inversión, costos y capital de trabajo, proyecta el flujo de caja.")
        econ = [key for claim in claims if claim.kind == "market" for key in claim.evidence_ids]
        record("profitability", "insufficient", line, econ)

    scenario = None
    if {"quantity", "profitability"} & set(plan.aspects) or ("recommend" in plan.aspects and selected):
        variant = selected.option_id if selected else options[0].option_id if len(options) == 1 else None
        if variant == "a_enzima":
            yield_fact = next((fact for fact in facts if fact.yield_basis and fact.variant == variant), None)
            scenario = scenario_for(materials.get("anchoveta", profile), yield_fact)
        if scenario:
            record("quantity", "conditional", "El rendimiento del ensayo permite un cálculo proporcional.", scenario.evidence_ids)
            price = declared_price(query, "precio de venta")
            cost = declared_price(query, "costo operativo")
            if price and "profitability" in plan.aspects and "exact" not in query:
                unit_price, currency = price
                gross = Decimal(str(scenario.output_kg)) * unit_price
                line = (f"Con el precio declarado de {currency} {format_number(float(unit_price))} por kg de polvo, "
                        f"el ingreso bruto condicionado sería {currency} {format_number(float(gross))} "
                        "para el periodo o lote indicado, si se vende toda la producción estimada.")
                if cost and cost[1] == currency:
                    cost_total = Decimal(str(scenario.output_kg)) * cost[0]
                    line += f" Con el costo operativo declarado, el costo sería {currency} {format_number(float(cost_total))}."
                line += " Para evaluar la rentabilidad faltan inversión, impuestos, capacidad comercial y precio contratado."
                record("profitability", "conditional", line, scenario.evidence_ids)
    if "resources" in plan.aspects and any(option.option_id == "a_enzima" for option in options):
        source = next((fact for fact in facts if fact.id == "a_enzima"), None)
        estimate = resource_estimate(plan.query, materials.get("anchoveta", profile), source)
        if estimate:
            record("resources", "conditional", estimate[0], estimate[1])
    if "quality" in plan.aspects:
        checks = [fact for fact in facts if fact.id in {"u_calidad", "a_calidad", "t_calidad"}]
        if checks:
            record("quality", "supported", " ".join(fact.text for fact in checks),
                   [key for fact in checks for key in fact.refs])
    if "novel" in plan.aspects and exploratory:
        record("novel", "supported", exploratory[0].text, exploratory[0].evidence_ids)
    if "trade" in plan.aspects and trade_count:
        record("trade", "supported", "Las referencias incluyen los registros de la serie aduanera solicitada.")
    targets = list(plan.aspects)
    if scenario and "quantity" not in targets:
        targets.append("quantity")
    missing = {
        "quantity": "Falta una masa asignada a la materia prima o un rendimiento con base y estado compatibles. ¿Qué fracción y estado tiene tu lote?",
        "resources": "Faltan una masa asignada y una dosificación documentada para el proceso elegido. ¿Qué cantidad y estado de materia prima usarás por lote?",
        "recommend": "Para elegir un primer ensayo, confirma el estado de la materia prima y el acceso al equipo crítico.",
    }
    for intent in targets:
        if intent not in results:
            record(intent, "insufficient", missing.get(
                intent, "La evidencia recuperada es insuficiente para esta parte de la consulta."))
    recommended = selected.option_id if selected and {"recommend", "options"} & set(targets) else None
    return [results[key] for key in targets], [scenario] if scenario else [], recommended
