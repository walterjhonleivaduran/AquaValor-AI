import time

import pytest

from mvp.config import definitions, load_settings
from mvp.query.business import scenario_for
from mvp.query.grounded import Draft, Entailment, grounded_answer, measured_outcome
from mvp.query.profile import profile
from mvp.query.router import rule_plan
from mvp.query.synthesis import catalog
from mvp.schemas import Domain, EvidenceRecord


def sample_source(span):
    return EvidenceRecord(evidence_id="tech:sample", domain=Domain.tech, kind="chunk", doc_id="tech:sample",
                          chunk_id="tech:sample", locator="p. 9", span=span, title="Tuna bone results",
                          url="https://example.org/paper", corpus_version="test", route="atun")


def test_multi_intent_plan_and_equipment_polarity():
    settings = load_settings()
    query = ("En Lima tengo piel salada de tilapia y cuento con un baño de agua, pero no tengo ultrasonido. "
             "¿Qué equipos necesito, cuál me conviene y cuánto tendría que invertir?")
    result = profile(query, definitions(settings.config_dir))
    plan = rule_plan(settings, query)
    assert {"equipment", "recommend", "investment"} <= set(plan.aspects)
    assert set(plan.domains) == {Domain.tech, Domain.econ}
    assert result.location.value == "Lima"
    assert [v.value for v in result.available_equipment] == ["baño de agua"]
    assert [v.value for v in result.unavailable_equipment] == ["ultrasonido"]


@pytest.mark.parametrize(("mass", "expected"), [("500 kg", 37.0), ("1,2 toneladas", 88.8), ("dos toneladas", 148.0)])
def test_mass_balance_preserves_basis_and_unit(mass, expected):
    settings = load_settings()
    result = profile(f"Proceso {mass} por semana de residuos frescos de anchoveta.", definitions(settings.config_dir))
    fact = next(f for f in catalog(settings.config_dir) if f.yield_basis)
    exercise = scenario_for(result, fact)
    assert exercise.output_kg == expected
    assert exercise.period == "por semana"
    assert exercise.evidence_ids == fact.refs
    incompatible = profile(f"Proceso {mass} de residuos congelados de anchoveta.", definitions(settings.config_dir))
    assert scenario_for(incompatible, fact) is None


def test_discovery_formats_a_quantity_linked_to_the_actual_passage():
    item = sample_source("The powder was sieved with a 63 µm screen in one laboratory run.")
    claim = measured_outcome("¿Qué tamaño de malla se usó?", [item])
    assert "63 µm" in claim.text and claim.evidence_ids == [item.evidence_id]
    assert not measured_outcome("¿Qué tamaño de malla se usó?", [
        sample_source("The powder was ground for 65 min.")
    ])


def test_generator_rejects_a_new_measurement_and_uses_the_documented_one(monkeypatch):
    settings = load_settings().model_copy(update={"guard_mode": "rules"})
    plan = rule_plan(settings, "¿Qué malla usaron para tamizar el biocalcio de atún?")
    item = sample_source("The powder was sieved with a 63 µm screen in one laboratory run.")

    class Sender:
        def receive(self, system, payload, schema, max_tokens, deadline):
            assert schema is Draft
            return Draft(sentence="El polvo se tamizó con una malla de 80 micrómetros.", ref=1)

    monkeypatch.setattr("mvp.query.grounded.local_generator", lambda _: Sender())
    claims, reason = grounded_answer(settings, plan, [item], time.monotonic() + 5)
    assert reason and "63 µm" in claims[0].text and "80" not in claims[0].text


def test_generalized_prose_passes_through_a_second_check(monkeypatch):
    settings = load_settings().model_copy(update={"guard_mode": "rules"})
    plan = rule_plan(settings, "¿Qué valor de viscosidad midió el estudio de biocalcio de atún?")
    item = sample_source("The powder had a viscosity of 5 cP when measured after dispersal.")
    calls = []

    class Sender:
        def receive(self, system, payload, schema, max_tokens, deadline):
            calls.append(schema)
            if schema is Draft:
                return Draft(sentence="La viscosidad del polvo dispersado fue de 5 cP.", ref=1)
            return Entailment(decision="insufficient")

    monkeypatch.setattr("mvp.query.grounded.local_generator", lambda _: Sender())
    claims, reason = grounded_answer(settings, plan, [item], time.monotonic() + 5)
    assert calls == [Draft, Entailment]
    assert not claims and "semántico" in reason


@pytest.mark.live
def test_finance_and_quantity_both_reach_end_to_end():
    from mvp.query.workflow import execute

    settings = load_settings()
    if not all((settings.data_dir / "manifests" / f"{domain}-active.json").exists() for domain in Domain):
        pytest.skip("Se requieren los dos índices locales")
    finance = execute(settings, "¿Cuánto tendría que invertir para obtener biocalcio de huesos de atún y sería rentable en Perú?")
    response = finance["response"]
    assert response.status == "partial"
    assert "no puede cuantificarse" in response.answer
    assert {a.intent: a.status for a in response.aspects}.get("profitability") == "insufficient"
    result = execute(settings, "Tengo 500 kg diarios de residuos de anchoveta. ¿Cuántos kilos de hidrolizado en polvo saldrían con el rendimiento piloto?")
    response = result["response"]
    assert response.scenarios[0].output_kg == 37
    assert all(key in {e.evidence_id for e in response.evidence} for key in response.scenarios[0].evidence_ids)
