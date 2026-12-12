"""Conversao de feedback HITL de geologos em rotulos de treino ponderados (Active Learning).

Aplica rigorosamente a Regra de Ouro RN-003 (isolamento por commodity), resolve conflitos
temporais mantendo a decisao mais recente por ``sample_id``, ignora registros ``pendente``
e devolve estatisticas auditaveis de deduplicacao, reversoes e conflitos com rotulos-proxy.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

POSITIVE_STATUSES: frozenset[str] = frozenset(
    {"confirmado", "confirmed", "aprovado", "approved", "approve"}
)
NEGATIVE_STATUSES: frozenset[str] = frozenset(
    {"rejeitado", "rejected", "reject", "falso_positivo"}
)
PENDING_STATUSES: frozenset[str] = frozenset({"pendente", "pending", ""})

DEFAULT_FEEDBACK_WEIGHT: float = 2.0
DEFAULT_PROXY_WEIGHT: float = 1.0

LABEL_COLUMNS: list[str] = [
    "sample_id",
    "label",
    "status",
    "sample_weight",
    "commodity",
    "geologist_id",
    "timestamp",
    "revision_count",
]


@dataclass(frozen=True)
class HitlLabelBuildResult:
    """Resultado auditavel da construcao de rotulos HITL para retreinamento."""

    commodity: str
    labels_df: pd.DataFrame
    stats: dict[str, int]


def _parse_timestamp_key(raw_ts: Any) -> tuple[int, float, str]:
    """Converte timestamp (ISO string ou datetime) para chave comparavel deterministica."""
    if raw_ts is None or raw_ts == "":
        return (0, 0.0, "")
    if isinstance(raw_ts, datetime):
        dt = raw_ts if raw_ts.tzinfo is not None else raw_ts.replace(tzinfo=timezone.utc)
        return (1, dt.timestamp(), dt.astimezone(timezone.utc).isoformat())

    text = str(raw_ts).strip()
    if not text:
        return (0, 0.0, "")
    iso_candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (1, dt.timestamp(), dt.astimezone(timezone.utc).isoformat())
    except ValueError:
        # Fallback deterministico por ordem lexicografica se formato nao for ISO
        return (1, 0.0, text)


def _normalize_proxy_lookup(
    proxy_labels: Mapping[str, Any] | pd.Series | None,
) -> dict[str, float | None]:
    if proxy_labels is None:
        return {}
    if isinstance(proxy_labels, pd.Series):
        items = proxy_labels.items()
    else:
        items = proxy_labels.items()
    lookup: dict[str, float | None] = {}
    for key, val in items:
        sid = str(key).strip()
        if val is None or (isinstance(val, (float, np.floating)) and np.isnan(val)):
            lookup[sid] = None
        else:
            num = float(val)
            lookup[sid] = None if num < 0 else num
    return lookup


def build_hitl_training_labels(
    feedback_records: Iterable[Mapping[str, Any]],
    *,
    expected_commodity: str = "ouro",
    feedback_weight: float = DEFAULT_FEEDBACK_WEIGHT,
    proxy_labels: Mapping[str, Any] | pd.Series | None = None,
    strict_commodity: bool = True,
) -> HitlLabelBuildResult:
    """Converte feedback HITL persistido em registros deduplicados e ponderados para treino.

    Regras:
      - ``confirmado``/``confirmed``/``approve`` -> ``1``
      - ``rejeitado``/``rejected``/``reject`` -> ``0``
      - ``pendente``/``pending`` -> ignorado e contabilizado em ``stats['n_ignored_pending']``
      - RN-003: registros de outra commodity levantam ``ValueError`` (se ``strict_commodity=True``)
        ou sao descartados e contabilizados em ``stats['n_commodity_filtered']``.
      - Em multiplos registros para o mesmo ``sample_id``, vence a decisao mais recente
        por ``timestamp``/``created_at`` (e, em empate ou ausencia, a ultima na sequencia).
    """
    if feedback_weight <= 0.0 or not np.isfinite(feedback_weight):
        raise ValueError(f"feedback_weight deve ser positivo e finito (recebido {feedback_weight}).")

    target_comm = expected_commodity.strip().lower()
    if not target_comm:
        raise ValueError("expected_commodity nao pode ser vazio.")

    stats: dict[str, int] = {
        "n_input_records": 0,
        "n_resolved": 0,
        "n_confirmed": 0,
        "n_rejected": 0,
        "n_ignored_pending": 0,
        "n_ignored_invalid": 0,
        "n_commodity_filtered": 0,
        "n_deduplicated": 0,
        "n_decision_flips": 0,
        "n_proxy_conflicts": 0,
        "n_promoted_from_buffer": 0,
    }

    # Mantem a entrada mais recente por sample_id + historico de revisoes
    latest_by_sid: dict[str, dict[str, Any]] = {}
    history_labels: dict[str, list[tuple[tuple[int, float, str, int], int]]] = {}

    for seq_idx, rec in enumerate(feedback_records):
        stats["n_input_records"] += 1
        if not isinstance(rec, Mapping):
            stats["n_ignored_invalid"] += 1
            continue

        raw_comm = rec.get("commodity", rec.get("mineral", rec.get("mineral_target", target_comm)))
        rec_comm = str(raw_comm if raw_comm is not None else target_comm).strip().lower() or target_comm
        if rec_comm != target_comm:
            if strict_commodity:
                raise ValueError(
                    f"Violacao RN-003: tentativa de misturar feedback de '{rec_comm}' no silo '{target_comm}'."
                )
            stats["n_commodity_filtered"] += 1
            continue

        raw_status = rec.get("status", rec.get("decision", ""))
        status_norm = str(raw_status if raw_status is not None else "").strip().lower()
        if status_norm in PENDING_STATUSES:
            stats["n_ignored_pending"] += 1
            continue
        if status_norm in POSITIVE_STATUSES:
            label = 1
            canonical_status = "confirmado"
        elif status_norm in NEGATIVE_STATUSES:
            label = 0
            canonical_status = "rejeitado"
        else:
            stats["n_ignored_invalid"] += 1
            continue

        raw_sid = rec.get("sample_id", rec.get("target_id"))
        sid = str(raw_sid).strip() if raw_sid is not None else ""
        if not sid:
            stats["n_ignored_invalid"] += 1
            continue

        raw_ts = rec.get("created_at", rec.get("timestamp", rec.get("updated_at")))
        has_ts, ts_epoch, ts_iso = _parse_timestamp_key(raw_ts)
        order_key = (has_ts, ts_epoch, ts_iso, seq_idx)

        rec_weight_raw = rec.get("sample_weight", rec.get("weight"))
        try:
            rec_weight = float(rec_weight_raw) if rec_weight_raw is not None else float(feedback_weight)
            if not np.isfinite(rec_weight) or rec_weight <= 0.0:
                rec_weight = float(feedback_weight)
        except (TypeError, ValueError):
            rec_weight = float(feedback_weight)

        geo_id = str(rec.get("geologist_id") or "").strip()

        history_labels.setdefault(sid, []).append((order_key, label))
        prev = latest_by_sid.get(sid)
        if prev is not None:
            stats["n_deduplicated"] += 1
        if prev is None or order_key >= prev["_order_key"]:
            latest_by_sid[sid] = {
                "_order_key": order_key,
                "sample_id": sid,
                "label": label,
                "status": canonical_status,
                "sample_weight": rec_weight,
                "commodity": target_comm,
                "geologist_id": geo_id,
                "timestamp": ts_iso or None,
            }

    proxy_lookup = _normalize_proxy_lookup(proxy_labels)

    rows: list[dict[str, Any]] = []
    for sid in sorted(latest_by_sid.keys()):
        entry = latest_by_sid[sid]
        hist = sorted(history_labels[sid], key=lambda item: item[0])
        revision_count = len(hist)
        # Conta mudancas efetivas de rotulo (ex.: confirmado -> rejeitado)
        for prev_item, curr_item in zip(hist, hist[1:]):
            if prev_item[1] != curr_item[1]:
                stats["n_decision_flips"] += 1

        if entry["label"] == 1:
            stats["n_confirmed"] += 1
        else:
            stats["n_rejected"] += 1

        if sid in proxy_lookup:
            proxy_val = proxy_lookup[sid]
            if proxy_val is None:
                stats["n_promoted_from_buffer"] += 1
            elif int(round(proxy_val)) != entry["label"]:
                stats["n_proxy_conflicts"] += 1

        rows.append(
            {
                "sample_id": sid,
                "label": int(entry["label"]),
                "status": entry["status"],
                "sample_weight": float(entry["sample_weight"]),
                "commodity": entry["commodity"],
                "geologist_id": entry["geologist_id"],
                "timestamp": entry["timestamp"],
                "revision_count": revision_count,
            }
        )

    stats["n_resolved"] = len(rows)
    labels_df = pd.DataFrame(rows, columns=LABEL_COLUMNS)
    return HitlLabelBuildResult(commodity=target_comm, labels_df=labels_df, stats=stats)


def apply_hitl_overrides(
    proxy_labels: pd.Series,
    hitl_labels: pd.DataFrame | HitlLabelBuildResult,
    *,
    feedback_weight: float = DEFAULT_FEEDBACK_WEIGHT,
    proxy_weight: float = DEFAULT_PROXY_WEIGHT,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Reconcilia rotulos humanos HITL sobre rotulos-proxy indexados por `sample_id`.

    Pontos da zona de buffer (`NaN` ou `-1` no proxy) que receberam decisao humana passam
    a ser treinaveis com peso `feedback_weight`. Retorna `(df_reconciliado, stats)` com
    colunas `['label', 'sample_weight', 'label_source']` sem mutar `proxy_labels`.
    """
    hitl_df = hitl_labels.labels_df if isinstance(hitl_labels, HitlLabelBuildResult) else hitl_labels

    out = pd.DataFrame(
        {
            "label": pd.to_numeric(proxy_labels, errors="coerce").astype(float),
            "sample_weight": np.full(len(proxy_labels), float(proxy_weight), dtype=float),
            "label_source": np.where(
                pd.to_numeric(proxy_labels, errors="coerce").isin([0, 1]),
                "proxy",
                "excluded_buffer",
            ),
        },
        index=proxy_labels.index.astype(str),
    )

    stats = {
        "n_applied": 0,
        "n_confirmed": 0,
        "n_rejected": 0,
        "n_promoted_from_buffer": 0,
        "n_proxy_conflicts": 0,
        "n_unmatched_samples": 0,
    }

    index_set = set(out.index)
    for _, row in hitl_df.iterrows():
        sid = str(row["sample_id"]).strip()
        if sid not in index_set:
            stats["n_unmatched_samples"] += 1
            continue

        h_label = int(row["label"])
        h_weight = float(row["sample_weight"]) if "sample_weight" in row and pd.notna(row["sample_weight"]) else float(feedback_weight)
        orig_val = out.at[sid, "label"]

        stats["n_applied"] += 1
        if h_label == 1:
            stats["n_confirmed"] += 1
        else:
            stats["n_rejected"] += 1

        if pd.isna(orig_val) or float(orig_val) < 0.0:
            stats["n_promoted_from_buffer"] += 1
        elif int(round(float(orig_val))) != h_label:
            stats["n_proxy_conflicts"] += 1

        out.at[sid, "label"] = float(h_label)
        out.at[sid, "sample_weight"] = h_weight
        out.at[sid, "label_source"] = "hitl"

    return out, stats
