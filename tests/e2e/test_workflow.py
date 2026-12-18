from pathlib import Path

import pytest

from mvp.config import load_settings
from mvp.query.workflow import DEMO_CASES, execute
from mvp.query.retrievers import domain_index
from mvp.schemas import Domain


def test_workflow_abstains_without_recognized_material():
    reply = execute(load_settings().model_copy(update={"guard_mode": "rules"}), DEMO_CASES["sin_evidencia"])
    assert reply["response"].status == "abstained"
    assert reply["response"].question_if_needed
    assert not reply["response"].claims


def test_app_boots_without_network():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file("src/mvp/ui/app.py", default_timeout=35).run()
    assert not app.exception
    assert any("<h1>AquaValor AI</h1>" in item.value for item in app.markdown)
    assert any(tab.label == "Indicadores" for tab in app.tabs)


@pytest.mark.live
def test_active_snapshot_catalog_and_citation():
    settings = load_settings()
    if not (settings.data_dir / "manifests" / "tech-active.json").exists():
        pytest.skip("Se requieren los índices locales")
    index = domain_index(settings, Domain.tech)
    ids = index.ids
    item = index.evidence(ids[0])
    assert item and index.source_exists(item)
    assert not index.source_exists(item.model_copy(update={"doc_id": "tech:D999"}))


@pytest.mark.live
def test_active_sql_catalog():
    from mvp.index.structured import trade_series
    from mvp.schemas import TradeParams

    settings = load_settings()
    if not (settings.data_dir / "manifests" / "econ-active.json").exists():
        pytest.skip("Se requieren los índices locales")
    index = domain_index(settings, Domain.econ)
    data = trade_series(index.database, TradeParams(hs="350300", start="2025-01", end="2025-12", limit=5))
    assert len(data) == 5
    assert all(e.doc_id == "econ:S004_S04_full" and e.kind == "sql" and index.source_exists(e) for e in data)


@pytest.mark.live
def test_commercial_opportunities_have_verified_sources_in_both_domains():
    settings = load_settings()
    if not all((settings.data_dir / "manifests" / f"{domain}-active.json").exists()
               for domain in ("tech", "econ")):
        pytest.skip("Se requieren los dos índices locales")
    state = execute(settings, "¿Qué oportunidades comerciales existen para los hidrolizados proteicos de pescado?")
    response = state["response"]
    assert response.status == "answered"
    assert response.mode == "synthesis"
    assert "panificación" in response.answer
    referenced = {key for claim in response.claims for key in claim.evidence_ids}
    sources = {item.evidence_id: item for item in response.evidence}
    assert referenced <= sources.keys()
    assert {sources[key].domain for key in referenced} == {Domain.tech, Domain.econ}
    assert all(state["indexes"][sources[key].domain].source_exists(sources[key]) for key in referenced)


@pytest.mark.live
def test_exact_profitability_remains_an_abstention():
    settings = load_settings()
    if not all((settings.data_dir / "manifests" / f"{domain}-active.json").exists()
               for domain in ("tech", "econ")):
        pytest.skip("Se requieren los dos índices locales")
    response = execute(settings, "¿Cuál es la rentabilidad exacta de producir gelatina de tilapia en Perú?")["response"]
    assert response.status == "abstained"
    assert "rentabilidad" in response.answer
    assert any("inversión" in limit for limit in response.limitations)
