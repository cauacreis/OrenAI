"""Subagente de Risco: audita lacunas laboratoriais e consistência espacial."""

from __future__ import annotations

from typing import Any


def evaluate_target_risk(target: dict[str, Any]) -> tuple[int, str, list[str]]:
    """Calcula pontuação de risco (0-100), faixa qualitativa e alertas acionáveis."""
    score = float(target.get("score", 50.0))
    warnings = list(target.get("data_warnings") or [])

    base_risk = max(12, min(68, round(82 - score * 0.65)))
    joined = " ".join(warnings).lower()
    if "fe e mn zerados" in joined:
        base_risk = min(90, base_risk + 24)
    if "sem ensaio direto de au/as" in joined:
        base_risk = min(90, base_risk + 8)
    if "distância de falha padrão" in joined:
        base_risk = min(90, base_risk + 6)

    dist_gold = target.get("dist_gold_km")
    if dist_gold is not None and float(dist_gold) > 10.0 and "fe e mn zerados" in joined:
        warnings.append(
            f"Amostra a {float(dist_gold):.1f} km de ouro catalogado com química incompleta — validar em campo antes de sondar."
        )

    level = "alto" if base_risk >= 55 else "moderado" if base_risk >= 30 else "baixo"
    return int(base_risk), level, warnings
