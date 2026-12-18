import time
from types import SimpleNamespace

from mvp.config import definitions, load_settings
from mvp.query import synthesis
from mvp.query.profile import profile
from mvp.query.router import rule_plan
from mvp.schemas import Domain


def test_budget_grouped_by_spaces_keeps_its_full_value():
    settings = load_settings()
    query = "Tengo 100 kg diarios de residuos de anchoveta y un presupuesto de S/ 20 000. ¿Qué alternativa podría evaluar?"
    result = profile(query, definitions(settings.config_dir))
    assert (result.quantity_value.value, result.quantity_unit.value) == (100, "kg")
    assert result.budget.value == 20000
    assert rule_plan(settings, query).domains == [Domain.tech, Domain.econ]


def test_reviewed_facts_require_anchor_and_intact_source(monkeypatch):
    settings = load_settings().model_copy(update={"guard_mode": "rules"})
    plan = rule_plan(settings, "¿Cómo puedo obtener gelatina a partir de piel de tilapia?")
    fact = next(f for f in synthesis.catalog(settings.config_dir) if f.id == "t_lote")
    ref = fact.refs[0]
    monkeypatch.setattr(synthesis, "catalog", lambda _: [fact])
    verified_text = ". ".join(fact.anchors)
    evidence = SimpleNamespace(evidence_id=ref, span=verified_text)
    index = SimpleNamespace(chunks={ref: None}, evidence=lambda _: evidence, source_exists=lambda _: True)
    indexes = {Domain.tech: index}
    assert synthesis.verified_cards(settings, plan, indexes) == ([fact], [evidence])
    evidence.span = "Texto que carece del anclaje documental"
    assert synthesis.verified_cards(settings, plan, indexes) == ([], [])
    evidence.span = verified_text
    index.source_exists = lambda _: False
    assert synthesis.verified_cards(settings, plan, indexes) == ([], [])


def test_model_choice_and_fallback_preserve_every_supported_option(monkeypatch):
    settings = load_settings()
    query = "¿Qué productos de valor comercial puedo obtener de residuos de anchoveta?"
    plan = rule_plan(settings, query)
    user = profile(query, definitions(settings.config_dir))
    facts = [f for f in synthesis.relevant_facts(settings, plan) if f.kind == "process"]
    assert len(facts) == 4
    evidence = [SimpleNamespace(evidence_id=ref) for fact in facts for ref in fact.refs]
    model = SimpleNamespace(receive=lambda *args: synthesis.Lead(primary=3))
    monkeypatch.setattr(synthesis, "local_generator", lambda _: model)
    _, _, options, _, mode, _ = synthesis.compose(settings, plan, user, facts, evidence, time.monotonic()+40)
    assert mode == "synthesis"
    assert options[0].title == facts[2].title
    assert {option.title for option in options} == {fact.title for fact in facts}
    model.receive = lambda *args: synthesis.Lead(primary=999)
    _, _, options, _, mode, issue = synthesis.compose(settings, plan, user, facts, evidence, time.monotonic()+40)
    assert mode == "verified_fallback" and issue
    assert {option.title for option in options} == {fact.title for fact in facts}
