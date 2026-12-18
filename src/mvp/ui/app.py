from collections import defaultdict
from html import escape
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from mvp.config import load_settings
from mvp.query.conversation import Conversation
from mvp.query.scoring import stars_for
from mvp.query.synthesis import format_number
from mvp.query.workflow import execute
from mvp.schemas import ResponsePayload
from mvp.ui.examples import EXAMPLES

st.set_page_config(page_title="AquaValor AI", page_icon="🌊", layout="wide")

_STATIC = Path(__file__).with_name("static")
_ART = {
    "Gelatina de piel de tilapia": "gelatina",
    "Hidrolizado proteico de anchoveta": "hidrolizado",
    "Biocalcio de espinas de atún": "biocalcio",
    "Aceite crudo de anchoveta": "aceite",
    "Colágeno de fracciones separadas": "colageno",
}
_ASPECTS = {
    "process": "Proceso", "equipment": "Equipos para el ensayo", "parameters": "Condiciones del ensayo",
    "options": "Comparación", "buyers": "A quién ofrecer el producto", "recommend": "Qué probar primero",
    "quantity": "Cantidad estimada", "resources": "Agua e insumos", "quality": "Calidad del producto", "investment": "Inversión",
    "profitability": "Rentabilidad", "novel": "Resultado del estudio", "trade": "Serie aduanera",
}
_FIT = {
    "compatible": "Alineada con los datos declarados",
    "conditional": "Requiere verificar materia prima o equipos",
    "incompatible": "La materia prima declarada difiere de la estudiada",
    "unknown": "Compatibilidad por evaluar",
}
_STATUS = {
    "answered": "Respuesta respaldada",
    "partial": "Respuesta con puntos por verificar",
    "abstained": "Información insuficiente",
    "unavailable": "Componente local indisponible",
    "blocked": "Consulta bloqueada",
}
_CRITERIA = {
    "evidencia": "Estudio técnico", "recursos": "Equipos declarados",
    "mercado": "Aplicaciones y mercado", "economia": "Datos de costos y ventas",
}
_STAGES = {
    "gate": "Comprobando la consulta…",
    "profile_node": "Interpretando el perfil…",
    "router": "Buscando documentos y datos…",
    "retrieve": "Verificando las fuentes…",
    "retry": "Ampliando la búsqueda…",
    "decision": "Evaluando los procesos…",
}


@st.cache_resource
def configured_settings():
    return load_settings()


@st.cache_data
def artwork(name):
    return (_STATIC / name).read_text(encoding="utf-8")


def document_references(response):
    used = {key for entries in (response.claims, response.options, response.aspects, response.scenarios)
            for entry in entries for key in entry.evidence_ids}
    for option in response.options:
        for note in option.applications + option.details:
            used.update(note.evidence_ids)
    groups = defaultdict(list)
    for item in response.evidence:
        key = item.doi.casefold().removeprefix("https://doi.org/") if item.doi else item.doc_id
        groups[key].append(item)
    ordered = sorted(groups.values(), key=lambda items: not any(item.evidence_id in used for item in items))
    numbers = {}
    for number, items in enumerate(ordered, 1):
        for item in items:
            numbers[item.evidence_id] = number
    return ordered, numbers, used


def numbered(text, keys, numbers):
    refs = " ".join(f"[{number}]" for number in dict.fromkeys(numbers[key] for key in keys if key in numbers))
    return f"{text} {refs}".rstrip()


def rating(option, key):
    value = stars_for(option.assessment)
    if value is None:
        st.caption("Información insuficiente para calificar")
        return
    star = "2,8 7,8 9,3 11,8 16,8 12,11 14,17 9,14 4,17 6,11"
    icons = []
    clip = f"rating-{key}"
    for i in range(5):
        points = " ".join(f"{int(x) + i * 19},{y}" for x, y in (point.split(",") for point in star.split()))
        icons.append(f'<polygon points="{points}" />')
    label = f"{format_number(value)} de 5 estrellas"
    visible = "".join(icons)
    st.markdown(
        f'<div class="av-rating"><svg viewBox="0 0 95 20" aria-hidden="true">'
        f'<defs><clipPath id="{clip}"><rect width="{19 * value}" height="20"/></clipPath></defs>'
        f'<g fill="#dbe2d9">{visible}</g><g fill="#a27630" clip-path="url(#{clip})">{visible}</g>'
        f'</svg><span>{label}</span></div>', unsafe_allow_html=True,
    )


def show_references(response, groups, used):
    if not groups:
        return
    cited = sum(any(item.evidence_id in used for item in items) for items in groups)
    fragments = response.retrieved_fragments
    documents = response.retrieved_documents
    label = "fuente citada" if cited == 1 else "fuentes citadas"
    with st.expander(f"Referencias y fragmentos ({cited} {label})"):
        if fragments is not None:
            st.caption(f"Búsqueda documental y estructurada · {documents} documentos únicos y {fragments} pasajes o registros recuperados.")
        st.caption(f"Fuentes del catálogo y la búsqueda disponibles para revisión · {len(groups)}. Documentos citados · {cited}.")
        for number, items in enumerate(groups, 1):
            document = items[0]
            st.markdown(f"**[{number}] {document.title}**")
            info = [document.authors, str(document.year) if document.year else None, document.publication,
                    document.document_type or (f"Formato {document.source_format.upper()}" if document.source_format else None)]
            if any(info):
                st.caption(" · ".join(value for value in info if value))
            if document.doi:
                st.caption(f"DOI {document.doi}")
            st.link_button("Abrir publicación o datos originales", str(document.alternate_url or document.url))
            with st.expander(f"Ver texto original de la fuente [{number}]"):
                shown = set()
                for item in items:
                    span = item.original_span or item.span
                    if (item.locator, span) in shown:
                        continue
                    shown.add((item.locator, span))
                    locator = "Registro de la serie" if item.kind == "sql" else item.locator
                    st.caption(locator)
                    st.text(span)
        if any(item.kind == "sql" for items in groups for item in items):
            st.caption("Las partidas HS agrupan categorías. El valor declarado no representa un precio del producto específico.")


def show_detail(option, numbers, shown, equipment_explained):
    st.markdown(f"#### {option.title}")
    if option.description not in shown:
        st.write(numbered(option.description, option.evidence_ids, numbers))
    if option.steps:
        steps = "".join(
            f'<li>{"<b aria-hidden=true>→</b>" if i else ""}<span>{escape(step)}</span></li>'
            for i, step in enumerate(option.steps)
        )
        st.markdown(f'<ol class="av-steps" aria-label="Etapas del procedimiento">{steps}</ol>', unsafe_allow_html=True)
    if option.equipment and not equipment_explained:
        st.write("Equipos del procedimiento. " + ", ".join(option.equipment) + ".")
    if option.conditions:
        st.write(numbered(option.conditions, option.evidence_ids, numbers))
    for note in option.details:
        if note.text not in shown:
            st.write(numbered(note.text, note.evidence_ids, numbers))
    if option.applications:
        with st.expander("Aplicaciones potenciales"):
            for note in option.applications:
                st.write(numbered(note.text, note.evidence_ids, numbers))
    card = option.assessment
    st.caption(card.economic_status)
    with st.expander("Cómo se evaluó este proceso"):
        for reason in card.reasons:
            st.write(reason)
        for key, weight in card.weights.items():
            value = card.criteria[key]
            observed = f"{value:.0%} del criterio" if value is not None else "dato pendiente"
            st.caption(f"{_CRITERIA[key]} · peso {weight:.0%} · {observed}")
        st.caption("Las estrellas expresan una recomendación preliminar para el perfil analizado.")


def queue_exploration(option):
    st.session_state.pending_exploration = option


def show_card(option, others, response, numbers, turn):
    key = f"{turn}-{option.option_id}"
    card = option.assessment
    with st.container(border=True):
        art = _ART.get(option.product)
        if art:
            st.markdown(f'<div class="av-card-art">{artwork(art + ".svg")}</div>', unsafe_allow_html=True)
        st.markdown(f'<h4 class="av-card-title">{escape(option.product or option.title)}</h4>', unsafe_allow_html=True)
        label = "Primer ensayo sugerido" if response.recommended_option == option.option_id else "Ruta para evaluar"
        if card.eligibility == "incompatible":
            label = "Requiere otra preparación de la materia prima"
        st.markdown(f'<span class="av-tag">{label}</span>', unsafe_allow_html=True)
        rating(option, key)
        st.write(numbered(option.description, option.evidence_ids, numbers))
        st.markdown(f"**Tecnología.** {option.technology}")
        if option.applications:
            with st.expander("Aplicaciones potenciales"):
                for application in option.applications:
                    st.write(numbered(application.text, application.evidence_ids, numbers))
        st.caption(f"{card.technical_status}. {card.commercial_status}. {_FIT[card.eligibility]}.")
        st.button("Explorar alternativa", key=f"explore-{key}", on_click=queue_exploration, args=(option,))
        if others:
            with st.expander(f"Otras tecnologías para este producto ({len(others)})"):
                for other in others:
                    st.markdown(f"**{other.title}**")
                    st.write(numbered(other.description, other.evidence_ids, numbers))
                    if other.acquire:
                        st.caption("Equipo que declaraste no tener. " + ", ".join(other.acquire))
                    rating(other, f"{turn}-{other.option_id}")
                    st.button(f"Explorar {other.title.lower()}", key=f"explore-{turn}-{other.option_id}",
                              on_click=queue_exploration, args=(other,))


def comparison(groups, chosen):
    if len(groups) < 2:
        return
    with st.expander("Comparar productos y tecnologías"):
        st.dataframe([{
            "Producto": option.product,
            "Tecnología": option.technology,
            "Escala": option.scale,
            "Equipos principales": ", ".join(option.equipment),
            "Información comercial": option.assessment.commercial_status,
            "Compatibilidad": _FIT[option.assessment.eligibility],
        } for option in chosen], hide_index=True)


def show_response(response: ResponsePayload, turn, explored):
    groups, numbers, used = document_references(response)
    elapsed = f" · {response.elapsed_seconds:.1f} s" if response.elapsed_seconds is not None else ""
    st.caption(_STATUS[response.status] + elapsed)
    lead = next((part for part in response.aspects if part.text == response.answer), None)
    first = response.claims[0] if response.claims else None
    refs = lead.evidence_ids if lead else first.evidence_ids if first and first.text in response.answer else []
    if not refs and response.scenarios and response.answer.startswith("El cálculo con el rendimiento del ensayo"):
        refs = response.scenarios[0].evidence_ids
    st.write(numbered(response.answer, refs, numbers))
    for warning in response.warnings:
        if not warning.startswith("Guardia degradada"):
            st.warning(warning)

    if len(response.materials) > 1:
        inputs = []
        for route, material in response.materials.items():
            if material.quantity_value.value:
                name = material.species.value or route
                period = f" ({material.frequency.value})" if material.frequency.value else ""
                inputs.append(f"{name}: {format_number(material.quantity_value.value)} {material.quantity_unit.value}{period}")
        if inputs:
            st.caption("Materia prima declarada · " + " · ".join(inputs))

    for scenario in response.scenarios:
        st.markdown("#### Producción potencial")
        period = f" ({scenario.period})" if scenario.period else ""
        line = (f"{format_number(scenario.input_kg)} kg{period} × {format_number(scenario.rate_percent)} % "
                f"= **{format_number(scenario.output_kg)} kg de producto en polvo**.")
        st.markdown(numbered(line, scenario.evidence_ids, numbers))
        st.caption(scenario.reported_basis + " " + scenario.assumption)

    shown = {response.answer}
    for part in response.aspects:
        if part.text in shown or (part.intent == "quantity" and response.scenarios):
            continue
        if response.options and part.intent in {"options", "process", "parameters"} and part.status == "supported":
            continue
        if part.intent != "trade" or part.status != "supported":
            st.markdown(f"#### {_ASPECTS[part.intent]}")
            st.write(numbered(part.text, part.evidence_ids, numbers))
            shown.add(part.text)

    products = defaultdict(list)
    for option in response.options:
        products[option.product].append(option)
    detail = next((option for option in response.options if option.option_id == explored), None)
    if detail:
        show_detail(detail, numbers, shown, any(part.intent == "equipment" and part.status != "insufficient"
                                               for part in response.aspects))
    elif products and response.status != "abstained":
        st.markdown("#### Alternativas de valorización")
        chosen = [next((item for item in entries if item.option_id == response.recommended_option), entries[0])
                  for entries in products.values()]
        for offset in range(0, len(chosen), 2):
            columns = st.columns(min(2, len(chosen) - offset))
            for column, option in zip(columns, chosen[offset:offset + 2]):
                with column:
                    show_card(option, [item for item in products[option.product] if item != option],
                              response, numbers, turn)
        comparison(products, chosen)
        if len(products) == 1 and len(response.options) > 1 and any(part.intent == "options" for part in response.aspects):
            with st.expander("Comparar tecnologías del mismo producto"):
                st.dataframe([{
                    "Tecnología": option.technology, "Escala": option.scale,
                    "Condiciones del estudio": option.conditions or option.description,
                    "Equipo del proceso": ", ".join(option.equipment),
                } for option in response.options], hide_index=True)
    claims = [claim for claim in response.claims if claim.text not in shown and
              (not response.options or claim.kind in {"outcome", "excerpt"} or "trade" in [a.intent for a in response.aspects])]
    if claims:
        with st.expander("Resultados y datos de los estudios"):
            for claim in claims:
                st.write(numbered(claim.text, claim.evidence_ids, numbers))
    if response.limitations or response.question_if_needed:
        with st.expander("Qué falta validar", expanded=response.status in {"abstained", "unavailable"}):
            for limitation in dict.fromkeys(response.limitations):
                st.write(limitation)
            if response.question_if_needed:
                st.write(response.question_if_needed)
    show_references(response, groups, used)


def indicators(folder: Path):
    path = folder / "metrics.json"
    if not path.is_file():
        st.info("Los indicadores estarán disponibles después de ejecutar la evaluación.")
        return
    metrics = json.loads(path.read_text(encoding="utf-8"))
    st.caption(f"Evaluación documental · {metrics['cases']} consultas del conjunto de prueba")
    chart = pd.DataFrame.from_dict(metrics["ranking"], orient="index")
    st.bar_chart(chart[["hit_at_5", "mrr_at_5"]], y_label="Proporción")
    st.dataframe(chart.round(3), width="stretch")
    for file, title in (("eda_coverage.png", "Cobertura documental"), ("svd.png", "Proyección léxica SVD")):
        figure = folder / file
        if figure.is_file():
            st.image(str(figure), caption=title)


def reset_conversation():
    for key in list(st.session_state):
        if key in {"history", "conversation", "pending_exploration", "example_category"} or key.startswith("example_question_"):
            del st.session_state[key]


settings = configured_settings()
style = artwork("aquavalor.css")
st.markdown(f"<style>{style}</style>", unsafe_allow_html=True)
st.markdown("""
<header class="av-hero">
    <div class="av-hero-title">
        <svg viewBox="0 0 48 48" aria-hidden="true">
            <rect width="48" height="48" rx="13" fill="#275b59"/>
            <path d="M9 27c7 1 10-9 17-9 5 0 7 4 13 3M9 33c7 1 10-7 17-7 5 0 7 4 13 3" fill="none" stroke="#dcebe1" stroke-width="2.2" stroke-linecap="round"/>
        </svg>
        <h1>AquaValor AI</h1>
    </div>
    <p class="av-subtitle">Inteligencia artificial para la valorización de subproductos pesqueros</p>
    <p>Descubre alternativas de aprovechamiento, tecnologías de procesamiento y oportunidades comerciales respaldadas por evidencia científica.</p>
    <p class="av-academic">Framework del MVP · Maestría en Inteligencia Artificial · UNMSM</p>
</header>
""", unsafe_allow_html=True)
history = st.session_state.setdefault("history", [])
conversation = st.session_state.setdefault("conversation", Conversation())
chat = st.chat_input("Pregunta por un subproducto o proceso", max_chars=2000)
consult, dashboard = st.tabs(["Consulta", "Indicadores"])

with consult:
    commands, reset = st.columns([3, 2])
    with commands:
        if settings.guard_mode == "rules":
            st.caption("Protección activa mediante reglas locales.")
    with reset:
        st.button("Nueva conversación", on_click=reset_conversation, width="stretch")
    with st.expander("Consultas predeterminadas"):
        category = st.selectbox("Categoría", list(EXAMPLES), key="example_category")
        questions = dict(EXAMPLES[category])
        selected = st.selectbox("Consulta", list(questions), key=f"example_question_{category}")
        st.write(questions[selected])
        demo = st.button("Ejecutar consulta")
    exploration = st.session_state.pop("pending_exploration", None)
    query = chat or (questions[selected] if demo else None)
    if exploration:
        query = f"Explora {exploration.title.lower()}. ¿Qué proceso, equipos, condiciones, aplicaciones e información comercial se documentaron?"
    if query:
        with st.chat_message("user"):
            st.write(query)
        with st.status("Preparando la consulta…", expanded=False) as processing:
            def progress(node):
                if node in _STAGES:
                    processing.update(label=_STAGES[node])

            state = execute(settings, query, progress, conversation=conversation,
                            explore_option=exploration.option_id if exploration else None,
                            explore_route=exploration.route_id if exploration else None)
            response = state["response"]
            if response.status not in {"blocked", "unavailable"}:
                st.session_state.conversation = state["conversation"]
            processing.update(label=f"Consulta procesada en {response.elapsed_seconds:.1f} s",
                              state="complete", expanded=False)
        history.append((query, response, exploration.option_id if exploration else None))
    if history:
        question, response, explored = history[-1]
        if not query:
            with st.chat_message("user"):
                st.write(question)
        with st.chat_message("assistant"):
            show_response(response, len(history), explored)
        if len(history) > 1:
            with st.expander(f"Historial de esta conversación ({len(history)-1})"):
                for turn, (question, response, explored) in reversed(list(enumerate(history[:-1], 1))):
                    with st.chat_message("user"):
                        st.write(question)
                    with st.chat_message("assistant"):
                        show_response(response, turn, explored)

with dashboard:
    indicators(settings.output_dir)
