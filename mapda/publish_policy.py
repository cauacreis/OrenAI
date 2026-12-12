"""Politica pura de publicacao de modelos supervisionados MAPDA (fail-closed).

Impede que modelos sem evidencia espacial robusta cheguem a producao. Classifica cada
modelo ou benchmark em tres niveis auditaveis:

  - ``APPROVED``     — evidencia espacial valida e acima de todos os limiares de producao.
  - ``EXPERIMENTAL`` — sinal real acima do acaso/prevalencia, mas abaixo do piso de producao;
                       so deve ser exibido com banner de aviso explicito.
  - ``REJECTED``     — fail-closed: protocolo nao espacial, positivos insuficientes, PR-AUC
                       abaixo/igual a prevalencia base ou metricas abaixo do piso minimo.
"""

from __future__ import annotations

import json
import math
import numbers
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

POLICY_VERSION = "orenai-pub-1"

STATUS_APPROVED: Literal["APPROVED"] = "APPROVED"
STATUS_EXPERIMENTAL: Literal["EXPERIMENTAL"] = "EXPERIMENTAL"
STATUS_REJECTED: Literal["REJECTED"] = "REJECTED"

PublicationStatus = Literal["APPROVED", "EXPERIMENTAL", "REJECTED"]

_SPATIAL_PROTOCOL_TOKENS: tuple[str, ...] = (
    "spatial",
    "espacial",
    "leave-one-region-out",
    "leave_one_region_out",
    "loro",
    "block",
    "bloco",
    "blind",
    "cego",
    "zero-shot",
    "zero_shot",
    "group",
    "geographic",
    "geografic",
    "holdout_region",
)

_FORBIDDEN_RANDOM_TOKENS: tuple[str, ...] = (
    "random",
    "aleatori",
    "iid",
    "in_sample",
    "in-sample",
    "train_only",
)


@dataclass(frozen=True)
class PublicationThresholds:
    """Limiares explicitos e configuraveis para certificacao de modelos MAPDA."""

    min_positives: int = 20
    approved_min_roc_auc: float = 0.65
    approved_min_lift_top20: float = 1.25
    approved_min_q4_fraction: float = 0.35
    approved_min_worst_region_roc_auc: float = 0.55
    experimental_min_roc_auc: float = 0.58
    experimental_min_lift_top20: float = 1.05
    experimental_min_q4_fraction: float = 0.25


DEFAULT_THRESHOLDS = PublicationThresholds()


@dataclass(frozen=True)
class PublicationDecision:
    """Veredito imutavel e auditavel da politica de publicacao."""

    status: PublicationStatus
    approved: bool
    policy_version: str
    protocol: str
    metrics: dict[str, Any]
    reasons: tuple[str, ...]
    pending_for_approval: tuple[str, ...]
    caveats: tuple[str, ...]
    banner: str

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["reasons"] = list(self.reasons)
        payload["pending_for_approval"] = list(self.pending_for_approval)
        payload["caveats"] = list(self.caveats)
        return payload


def is_spatial_protocol(protocol: str | None) -> bool:
    """Verifica se o protocolo declarado e espacial/nao-aleatorio (fail-closed)."""
    text = (protocol or "").strip().lower()
    if not text:
        return False
    if any(tok in text for tok in _FORBIDDEN_RANDOM_TOKENS):
        return False
    return any(tok in text for tok in _SPATIAL_PROTOCOL_TOKENS)


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def evaluate_model_publication(
    *,
    roc_auc: float,
    pr_auc: float,
    base_rate: float,
    lift_top20: float,
    q4_fraction: float,
    n_positives: int,
    protocol: str = "spatial_block_cv",
    n_samples: int | None = None,
    region_metrics: list[dict[str, Any]] | None = None,
    thresholds: PublicationThresholds = DEFAULT_THRESHOLDS,
) -> PublicationDecision:
    """Avalia metricas de validacao espacial e retorna veredito puro (APPROVED/EXPERIMENTAL/REJECTED)."""
    hard_failures: list[str] = []
    approval_gaps: list[str] = []
    experimental_failures: list[str] = []
    caveats: list[str] = []

    numeric_inputs = {
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "base_rate": base_rate,
        "lift_top20": lift_top20,
        "q4_fraction": q4_fraction,
    }
    for name, val in numeric_inputs.items():
        if not _is_finite_number(val):
            hard_failures.append(f"Metrica invalida ou nao finita: {name}={val!r}.")

    if not is_spatial_protocol(protocol):
        hard_failures.append(
            f"Protocolo '{protocol}' nao comprova validacao espacial/nao-aleatoria (risco de vazamento espacial)."
        )

    if not isinstance(n_positives, numbers.Integral) or isinstance(n_positives, bool) or int(n_positives) < thresholds.min_positives:
        hard_failures.append(
            f"Numero de positivos insuficiente para certificacao ({n_positives} < {thresholds.min_positives})."
        )

    if _is_finite_number(base_rate) and not (0.0 < float(base_rate) < 1.0):
        hard_failures.append(f"Prevalencia base fora do intervalo (0, 1): base_rate={base_rate}.")

    if hard_failures:
        return PublicationDecision(
            status=STATUS_REJECTED,
            approved=False,
            policy_version=POLICY_VERSION,
            protocol=str(protocol or ""),
            metrics={
                "roc_auc": roc_auc,
                "pr_auc": pr_auc,
                "base_rate": base_rate,
                "lift_top20": lift_top20,
                "q4_fraction": q4_fraction,
                "n_positives": n_positives,
                "n_samples": n_samples,
            },
            reasons=tuple(hard_failures),
            pending_for_approval=tuple(hard_failures),
            caveats=tuple(caveats),
            banner="MODELO REJEITADO — evidencia de validacao invalida ou insuficiente (fail-closed).",
        )

    roc_v = float(roc_auc)
    pr_v = float(pr_auc)
    br_v = float(base_rate)
    lift_v = float(lift_top20)
    q4_v = float(q4_fraction)
    pr_lift = pr_v / br_v

    # Regra dura: PR-AUC precisa superar estritamente a prevalencia base (classificador aleatorio)
    if pr_v <= br_v:
        msg = f"PR-AUC ({pr_v:.4f}) nao supera a prevalencia base ({br_v:.4f}, pr_lift={pr_lift:.2f}x)."
        approval_gaps.append(msg)
        experimental_failures.append(msg)

    # Criterios de PRODUCAO (APPROVED)
    if roc_v < thresholds.approved_min_roc_auc:
        approval_gaps.append(f"ROC-AUC ({roc_v:.4f}) < {thresholds.approved_min_roc_auc:.2f}.")
    if lift_v < thresholds.approved_min_lift_top20:
        approval_gaps.append(f"Lift@Top20 ({lift_v:.4f}x) < {thresholds.approved_min_lift_top20:.2f}x.")
    if q4_v < thresholds.approved_min_q4_fraction:
        approval_gaps.append(f"Fracao de positivos no Q4 ({q4_v:.4f}) < {thresholds.approved_min_q4_fraction:.2f}.")

    # Piso EXPERIMENTAL (abaixo disso -> REJECTED)
    if roc_v < thresholds.experimental_min_roc_auc:
        experimental_failures.append(
            f"ROC-AUC ({roc_v:.4f}) abaixo do piso experimental ({thresholds.experimental_min_roc_auc:.2f})."
        )
    if lift_v < thresholds.experimental_min_lift_top20:
        experimental_failures.append(
            f"Lift@Top20 ({lift_v:.4f}x) abaixo do piso experimental ({thresholds.experimental_min_lift_top20:.2f}x)."
        )
    if q4_v < thresholds.experimental_min_q4_fraction:
        experimental_failures.append(
            f"Fracao Q4 ({q4_v:.4f}) abaixo do piso experimental ({thresholds.experimental_min_q4_fraction:.2f})."
        )

    # Analise de estabilidade regional quando fornecida
    worst_region_auc: float | None = None
    worst_region_name: str | None = None
    if region_metrics:
        valid_regions = [
            r for r in region_metrics if isinstance(r, dict) and _is_finite_number(r.get("roc_auc"))
        ]
        if valid_regions:
            worst = min(valid_regions, key=lambda r: float(r["roc_auc"]))
            worst_region_auc = float(worst["roc_auc"])
            worst_region_name = str(worst.get("region") or "desconhecida")
            if worst_region_auc < thresholds.approved_min_worst_region_roc_auc:
                msg = (
                    f"Instabilidade regional: pior regiao '{worst_region_name}' teve "
                    f"ROC-AUC={worst_region_auc:.4f} < {thresholds.approved_min_worst_region_roc_auc:.2f}."
                )
                approval_gaps.append(msg)
                caveats.append(msg)
            for reg in valid_regions:
                r_name = str(reg.get("region") or "desconhecida")
                r_auc = float(reg["roc_auc"])
                r_lift = reg.get("lift_top20")
                if r_auc < 0.50:
                    caveats.append(f"Regiao '{r_name}' pior que acaso (ROC-AUC={r_auc:.4f}).")
                elif _is_finite_number(r_lift) and float(r_lift) < 1.0:
                    caveats.append(f"Regiao '{r_name}' sem ganho no Top-20 (lift={float(r_lift):.2f}x).")

    metrics_summary: dict[str, Any] = {
        "roc_auc": round(roc_v, 4),
        "pr_auc": round(pr_v, 4),
        "base_rate": round(br_v, 4),
        "pr_lift": round(pr_lift, 4),
        "lift_top20": round(lift_v, 4),
        "q4_fraction": round(q4_v, 4),
        "n_positives": int(n_positives),
        "n_samples": int(n_samples) if n_samples is not None else None,
        "worst_region": worst_region_name,
        "worst_region_roc_auc": round(worst_region_auc, 4) if worst_region_auc is not None else None,
    }

    if not approval_gaps:
        return PublicationDecision(
            status=STATUS_APPROVED,
            approved=True,
            policy_version=POLICY_VERSION,
            protocol=protocol,
            metrics=metrics_summary,
            reasons=(),
            pending_for_approval=(),
            caveats=tuple(caveats),
            banner="",
        )

    if not experimental_failures:
        banner = (
            "MODELO EXPERIMENTAL — sinal acima da prevalencia base, mas nao certificado para producao: "
            + "; ".join(approval_gaps)
        )
        return PublicationDecision(
            status=STATUS_EXPERIMENTAL,
            approved=False,
            policy_version=POLICY_VERSION,
            protocol=protocol,
            metrics=metrics_summary,
            reasons=tuple(approval_gaps),
            pending_for_approval=tuple(approval_gaps),
            caveats=tuple(caveats),
            banner=banner,
        )

    banner = "MODELO REJEITADO PARA PUBLICACAO — " + "; ".join(experimental_failures)
    return PublicationDecision(
        status=STATUS_REJECTED,
        approved=False,
        policy_version=POLICY_VERSION,
        protocol=protocol,
        metrics=metrics_summary,
        reasons=tuple(experimental_failures),
        pending_for_approval=tuple(approval_gaps),
        caveats=tuple(caveats),
        banner=banner,
    )


def evaluate_benchmark_file(
    path: str | Path,
    *,
    mode: Literal["loro", "crixas_zero_shot"] = "loro",
    thresholds: PublicationThresholds = DEFAULT_THRESHOLDS,
) -> PublicationDecision:
    """Le um JSON de benchmark espacial (ex.: `benchmark_goias_regions.json`) e aplica a politica."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Arquivo de benchmark nao encontrado: {file_path}")

    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return PublicationDecision(
            status=STATUS_REJECTED,
            approved=False,
            policy_version=POLICY_VERSION,
            protocol="",
            metrics={},
            reasons=(f"JSON de benchmark corrompido ou invalido: {exc}",),
            pending_for_approval=(f"JSON de benchmark corrompido ou invalido: {exc}",),
            caveats=(),
            banner="MODELO REJEITADO — arquivo de benchmark invalido.",
        )

    if not isinstance(data, dict):
        return PublicationDecision(
            status=STATUS_REJECTED,
            approved=False,
            policy_version=POLICY_VERSION,
            protocol="",
            metrics={},
            reasons=("Estrutura de benchmark deve ser um objeto JSON.",),
            pending_for_approval=("Estrutura de benchmark deve ser um objeto JSON.",),
            caveats=(),
            banner="MODELO REJEITADO — estrutura de benchmark invalida.",
        )

    protocol = str(data.get("protocol") or "")
    regions = data.get("regions") if isinstance(data.get("regions"), list) else []

    total_samples = data.get("total_samples")
    if total_samples is None and regions:
        total_samples = sum(int(r.get("n_samples") or 0) for r in regions if isinstance(r, dict))

    n_positives = data.get("n_positives")
    if n_positives is None and regions:
        n_positives = sum(int(r.get("n_positives") or 0) for r in regions if isinstance(r, dict))
    n_positives_int = int(n_positives) if isinstance(n_positives, (int, float)) else 0

    base_rate = data.get("base_rate")
    if base_rate is None and regions:
        reg_brs = [float(r["base_rate"]) for r in regions if isinstance(r, dict) and _is_finite_number(r.get("base_rate"))]
        if reg_brs:
            base_rate = sum(reg_brs) / len(reg_brs)
        elif total_samples and int(total_samples) > 0:
            base_rate = n_positives_int / int(total_samples)

    if mode == "crixas_zero_shot" and isinstance(data.get("crixas_zero_shot_mean"), dict):
        src = data["crixas_zero_shot_mean"]
        roc_auc = src.get("roc_auc")
        pr_auc = src.get("pr_auc")
        lift_top20 = src.get("lift_top20")
        q4_fraction = src.get("q4_fraction")
        region_breakdown = [
            {
                "region": r.get("region"),
                **(r.get("crixas_zero_shot") or {}),
            }
            for r in regions
            if isinstance(r, dict) and isinstance(r.get("crixas_zero_shot"), dict)
        ]
    else:
        roc_auc = data.get("mean_roc_auc", data.get("roc_auc"))
        pr_auc = data.get("mean_pr_auc", data.get("pr_auc"))
        lift_top20 = data.get("mean_lift_top20", data.get("lift_top20"))
        q4_fraction = data.get("mean_q4_fraction", data.get("q4_fraction"))
        region_breakdown = [r for r in regions if isinstance(r, dict)]

    return evaluate_model_publication(
        roc_auc=roc_auc if roc_auc is not None else float("nan"),
        pr_auc=pr_auc if pr_auc is not None else float("nan"),
        base_rate=base_rate if base_rate is not None else float("nan"),
        lift_top20=lift_top20 if lift_top20 is not None else float("nan"),
        q4_fraction=q4_fraction if q4_fraction is not None else float("nan"),
        n_positives=n_positives_int,
        protocol=protocol,
        n_samples=int(total_samples) if isinstance(total_samples, (int, float)) else None,
        region_metrics=region_breakdown or None,
        thresholds=thresholds,
    )
