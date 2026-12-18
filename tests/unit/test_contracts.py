from pathlib import Path

import pytest
from pydantic import ValidationError

from mvp.config import definitions, load_settings
from mvp.ingest.clean import clean_text, prepared_tokens
from mvp.query.profile import profile
from mvp.query.rrf import reciprocal_rank_fusion
from mvp.schemas import Domain, Method, RetrievalPlan, TradeParams


def test_rrf_deduplicates_within_each_list():
    ranked = reciprocal_rank_fusion({"tf": [("a", .8), ("a", .7), ("b", .6)], "e5": [("b", .95)]}, 60)
    assert ranked[0][0] == "b"
    assert ranked[0][1] == pytest.approx(1 / 63 + 1 / 61)
    assert ranked[1][2] == {"tf": 1}


@pytest.mark.parametrize("payload", [{"hs": "any"}, {"hs": "350300", "limit": 99},
                                     {"hs": "350300", "start": "2025-02", "end": "2025-01"}])
def test_sql_parameters_closed(payload):
    with pytest.raises(ValidationError):
        TradeParams.model_validate(payload)


def test_router_rejects_unknown_operations():
    hand_off = {"query": "Gelatina", "intent": "commercial", "domains": [Domain.econ],
                "methods": [Method.sql], "allowed_operation": "arbitrary", "reason": "test"}
    with pytest.raises(ValidationError):
        RetrievalPlan.model_validate(hand_off)


def test_profile_preserves_span_and_nulls():
    result = profile("Tengo 2,5 kg de piel de tilapia congelada.", definitions(load_settings().config_dir))
    assert result.quantity_value.value == 2.5
    assert result.quantity_value.span == "2,5"
    assert result.state.value == "congelada"
    assert result.budget.origin == "unknown"
    assert result.budget.value is None


def test_scientific_values_remain():
    source = "No usar a −20 °C ni mezclar NaCl con CaCO₃.\nRango de 4–6 %."
    cleaned = clean_text(source)
    assert "−20 °C" in cleaned and "4–6 %" in cleaned and "CaCO₃" in cleaned
    tokens = prepared_tokens(cleaned, "es")
    assert "no" in tokens and "ni" in tokens
    assert any("CaCO₃" in token for token in tokens)
