"""Subagente Geólogo: gera justificativas auditáveis estritamente presas ao TreeSHAP."""

from __future__ import annotations

from typing import Any


def build_geologist_rationale(target: dict[str, Any]) -> str:
    """Produz parecer curto citando apenas os fatores SHAP presentes no payload."""
    sample_id = str(target.get("sample_id", "Amostra"))
    region = str(target.get("region", "Área avaliada"))
    score = float(target.get("score", 0.0))

    breakdown = target.get("shap_breakdown") or []
    factors = [str(f) for f in (target.get("shap_factors") or []) if str(f).strip()]
    if breakdown:
        cited = ", ".join(
            f"{item['feature']} ({float(item['contribution']):+.2f})"
            for item in breakdown[:3]
            if item.get("feature")
        )
    elif factors:
        cited = ", ".join(factors[:3])
    else:
        return f"Alvo {sample_id} ({region}) pontuou {score:.1f}%, sem fatores SHAP disponíveis para decomposição."

    return f"Alvo {sample_id} ({region}) ranqueado com {score:.1f}% pelos fatores TreeSHAP: {cited}."
