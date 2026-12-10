"""Agente Gestor Orquestrador (MAS): classificação de intenção e isolamento de silos MoE."""

from __future__ import annotations

from typing import Any

from agents.geologist_agent import build_geologist_rationale
from agents.risk_agent import evaluate_target_risk

_COMMODITY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "ouro": ("ouro", "gold", "au", "crixas", "crixás", "greenstone"),
    "cobre": ("cobre", "copper", "cu", "porfiro", "pórfiro", "carajas", "carajás"),
    "litio": ("litio", "lítio", "lithium", "pegmatito", "li"),
    "niobio": ("niobio", "nióbio", "nb"),
}

_SUPPORTED_SPECIALISTS: dict[str, str] = {
    "ouro": "subagent_ouro_orogenico",
}


def classify_intent(intent_text: str | None) -> dict[str, Any]:
    """Classifica intenção e garante Regra de Ouro #3 (isolamento estrito entre minerais)."""
    text = (intent_text or "").strip().lower()
    detected = "ouro"
    for commodity, keywords in _COMMODITY_KEYWORDS.items():
        if any(k in text for k in keywords):
            detected = commodity
            break

    specialist = _SUPPORTED_SPECIALISTS.get(detected)
    if specialist:
        return {
            "commodity": detected,
            "specialist_active": specialist,
            "silo_isolated": True,
            "warning": None,
        }

    return {
        "commodity": detected,
        "specialist_active": "none_loaded_silo_protected",
        "silo_isolated": True,
        "warning": (
            f"Silo protegido: nenhum subagente treinado para '{detected}' está ativo. "
            "Pesos do subagente de ouro NÃO são transferidos entre commodities."
        ),
    }


def run_mas_analysis(targets: list[dict[str, Any]], intent_text: str | None = None) -> dict[str, Any]:
    """Orquestra Subagente Geólogo e Subagente de Risco sob demanda para os alvos."""
    intent_info = classify_intent(intent_text)
    enriched: list[dict[str, Any]] = []

    for raw in targets:
        item = dict(raw)
        risk, risk_level, updated_warnings = evaluate_target_risk(item)
        item["risk"] = risk
        item["risk_level"] = risk_level
        item["data_warnings"] = updated_warnings
        item["geologist_rationale"] = build_geologist_rationale(item)
        item.pop("dist_gold_km", None)
        enriched.append(item)

    return {
        "intent": intent_info,
        "targets": enriched,
        "agent_summary": {
            "total_targets": len(enriched),
            "high_risk_count": sum(1 for t in enriched if t["risk_level"] == "alto"),
            "with_warnings_count": sum(1 for t in enriched if t["data_warnings"]),
            "specialist": intent_info["specialist_active"],
        },
    }
