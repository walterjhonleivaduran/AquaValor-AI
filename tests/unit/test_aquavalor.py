from pathlib import Path

from mvp.config import definitions, load_settings
from mvp.query.business import declared_price, resource_estimate
from mvp.query.conversation import Conversation, material_profiles
from mvp.query.scoring import stars_for
from mvp.query.synthesis import catalog
from mvp.schemas import RouteAssessment
from mvp.ui.examples import EXAMPLES


def test_multiple_masses_remain_with_their_materials():
    routes = definitions(load_settings().config_dir)
    question = "Recibo diariamente 800 kg de residuos frescos de anchoveta y 300 kg de espinas de atún. Tengo S/ 50 000."
    profiles = material_profiles(question, routes, ["anchoveta", "atun"])
    assert profiles["anchoveta"].quantity_value.value == 800
    assert profiles["anchoveta"].state.value == "frescos"
    assert profiles["atun"].quantity_value.value == 300
    assert profiles["atun"].state.value is None
    assert all(item.frequency.value == "diariamente" and item.budget.value == 50000 for item in profiles.values())


def test_follow_up_uses_the_selected_route_and_equipment_corrections():
    routes = definitions(load_settings().config_dir)
    empty = Conversation()
    _, _, first = empty.prepare("Tengo 800 kg diarios de residuos frescos de anchoveta.", routes)
    _, _, focus = first.prepare("Explora el hidrolizado proteico.", routes)
    query, profiles, _ = focus.prepare("¿Cuánta agua necesitaría?", routes)
    assert "anchoveta" in query and profiles["anchoveta"].quantity_value.value == 800
    _, _, with_mill = focus.prepare("Ahora tengo un molino.", routes)
    _, updated, _ = with_mill.prepare("Ahora no tengo molino.", routes)
    assert not updated["anchoveta"].available_equipment
    assert updated["anchoveta"].unavailable_equipment[0].value == "molino"
    _, _, reset = empty.prepare("¿Cuánta agua necesitaría?", routes)
    assert not reset.materials


def test_no_resource_extrapolation_for_incompatible_state_or_unassigned_mass():
    settings = load_settings()
    routes = definitions(settings.config_dir)
    source = next(fact for fact in catalog(settings.config_dir) if fact.id == "a_enzima")
    query = "800 kg diarios de residuos frescos de anchoveta. ¿Cuánta agua y enzima?"
    data = material_profiles(query, routes, ["anchoveta"])["anchoveta"]
    result, refs = resource_estimate(query, data, source)
    assert "800 L" in result and "13,6 kg" in result and refs == source.refs
    weekly = material_profiles(query.replace("diarios", "cada semana"), routes, ["anchoveta"])["anchoveta"]
    assert weekly.frequency.value == "cada semana"
    for unusable in (query.replace("frescos", "congelados"), query.replace("800 kg", "")):
        data = material_profiles(unusable, routes, ["anchoveta"])["anchoveta"]
        assert resource_estimate(unusable, data, source) is None


def test_stars_are_half_step_and_no_score_stays_missing():
    assessment = RouteAssessment(route_id="tilapia", eligibility="conditional", criteria={}, weights={},
                                 coverage=0.8, score=.45, technical_status="", commercial_status="",
                                 economic_status="", missing_inputs=[], evidence_ids=[], reasons=[])
    assert stars_for(assessment) == 2.5
    assert stars_for(assessment.model_copy(update={"score": None})) is None
    assert stars_for(assessment.model_copy(update={"score": 0})) == 0


def test_declared_drying_system_absence_is_an_equipment_constraint():
    from mvp.query.profile import profile
    from mvp.query.scoring import equipment_fit

    routes = definitions(load_settings().config_dir)
    user = profile("Dispongo de un molino, pero no tengo sistema de secado.", routes)
    assert equipment_fit(["molino", "sistema de secado", "filtro"], user) == (
        ["molino"], ["filtro"], ["sistema de secado"],
    )


def test_financial_scenario_requires_unit_price_and_product_basis():
    declared = declared_price("Precio de venta de S/ 20,50 por kg de hidrolizado en polvo.", "precio de venta")
    assert declared[1] == "PEN" and float(declared[0]) == 20.5
    assert declared_price("Precio de venta de S/ 20,50 por kg de residuo.", "precio de venta") is None
    assert declared_price("Tengo S/ 50 000 de presupuesto.", "precio de venta") is None


def test_examples_are_five_groups_of_two():
    assert len(EXAMPLES) == 5 and all(len(cases) == 2 for cases in EXAMPLES.values())
    assert len({query for cases in EXAMPLES.values() for _, query in cases}) == 10
    assert all((Path("src/mvp/ui/static") / (name + ".svg")).is_file()
               for name in ("gelatina", "hidrolizado", "biocalcio", "aceite", "colageno"))
