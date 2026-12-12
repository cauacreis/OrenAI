"""Gerador nativo de laudo técnico executivo em PDF (ReportLab) a partir do snapshot imutável.

Renderiza em memória um documento A4 auditável diretamente do `ReportArtifact` congelado
(`canonical_payload_json`, `summary_json` e `sha256_hash`), sem re-executar inferência
e sem depender de bibliotecas externas ao servidor.

Princípio de honestidade científica:
- As limitações e ressalvas são derivadas dos mesmos dados congelados exibidos no laudo
  (motor ativo, contagens HITL, incerteza do ensemble e avisos de qualidade de dados),
  evitando contradições entre texto fixo e evidência numérica.
- Todos os textos dinâmicos passam por escape XML antes de entrar em `Paragraph` para
  garantir robustez contra caracteres especiais (ex.: `<LD`, `Cu & Zn`).
"""

from __future__ import annotations

import datetime as dt
import io
from typing import TYPE_CHECKING, Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

if TYPE_CHECKING:
    from backend.db import ReportArtifact

# Paleta editorial OrenAI (ivory / ink / clay)
_INK = colors.HexColor("#141413")
_CLAY = colors.HexColor("#cc785c")
_CLAY_TINT = colors.HexColor("#f4e3db")
_IVORY = colors.HexColor("#faf8f5")
_MUTED = colors.HexColor("#57534e")
_BORDER = colors.HexColor("#dfd3cb")
_WHITE = colors.white

_OFFLINE_ENGINE_TOKENS = ("offline", "precomputed", "heuristic", "fallback", "anomaly", "mock")


def _esc(value: Any, default: str = "—") -> str:
    """Escapa texto dinâmico para uso seguro em ReportLab Paragraph (markup XML)."""
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    return xml_escape(text)


def _format_iso_timestamp(value: dt.datetime | str | None) -> str:
    """Normaliza timestamp do laudo em formato ISO-8601 UTC legível."""
    if value is None:
        return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    if isinstance(value, str):
        return value.strip() or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    else:
        value = value.astimezone(dt.timezone.utc)
    return value.replace(microsecond=0).isoformat()


def _extract_top_shap_factor(target: dict[str, Any]) -> str:
    """Retorna o principal fator SHAP legível para a tabela executiva de alvos."""
    factors = target.get("shap_factors")
    if isinstance(factors, list) and factors:
        first = str(factors[0]).strip()
        if first:
            return first

    breakdown = target.get("shap_breakdown")
    if isinstance(breakdown, list) and breakdown:
        ranked = sorted(
            (item for item in breakdown if isinstance(item, dict) and item.get("feature")),
            key=lambda item: abs(float(item.get("contribution", 0.0))),
            reverse=True,
        )
        if ranked:
            feat = str(ranked[0]["feature"]).strip()
            contrib = float(ranked[0].get("contribution", 0.0))
            return f"{feat} ({contrib:+.2f})"
    return "—"


def _format_status_label(status_val: Any) -> str:
    raw = str(status_val or "pendente").strip().lower()
    mapping = {
        "confirmado": "Confirmado",
        "rejeitado": "Rejeitado",
        "pendente": "Pendente",
    }
    return mapping.get(raw, raw.capitalize() if raw else "Pendente")


def _build_honest_disclaimers(
    *,
    engine_used: str,
    model_version: str,
    total_targets: int,
    confirmed_count: int,
    rejected_count: int,
    pending_count: int,
    high_uncertainty_count: int,
    targets: list[dict[str, Any]],
) -> list[tuple[str, str]]:
    """Deriva limitações técnicas diretamente do estado real do snapshot congelado."""
    disclaimers: list[tuple[str, str]] = [
        (
            "Alvo preditivo de IA não é Recurso ou Reserva Mineral (JORC / CBRR / NI 43-101)",
            "Este documento prioriza anomalias prospectivas a partir de dados geoquímicos e "
            "geoespaciais de superfície. Não constitui estimativa de Recurso ou Reserva Mineral "
            "sob os códigos CBRR, JORC ou NI 43-101. Decisões de sondagem, alocação de capital "
            "ou divulgação técnica exigem validação independente por Profissional Qualificado (QP/CP).",
        ),
    ]

    engine_lower = f"{engine_used} {model_version}".lower()
    if any(token in engine_lower for token in _OFFLINE_ENGINE_TOKENS):
        disclaimers.append(
            (
                "Modo pré-computado / offline / heurístico detectado",
                f"O snapshot foi gerado pelo motor '{engine_used}' (versão '{model_version}'), "
                "que opera em regime pré-computado, offline ou heurístico sem inferência supervisionada "
                "em tempo real do artefato principal MAPDA. Utilize este resultado apenas para "
                "triagem exploratória inicial e valide com o pipeline supervisionado ativo.",
            )
        )
    else:
        disclaimers.append(
            (
                "Natureza probabilística de superfície do motor ativo",
                f"Inferência executada pelo motor '{engine_used}' (modelo '{model_version}'). "
                "Os scores expressam similaridade estatística com padrões de superfície e proxies "
                "de depósitos conhecidos — não representam confirmação de mineralização em profundidade "
                "nem substituem furos de sonda ou mapeamento geológico de detalhe.",
            )
        )

    reviewed_count = confirmed_count + rejected_count
    if total_targets == 0:
        disclaimers.append(
            (
                "Lote sem alvos registrados",
                "O snapshot congelado não contém amostras pontuadas; verifique o dataset de entrada "
                "antes de tomar decisões operacionais.",
            )
        )
    elif reviewed_count == 0:
        disclaimers.append(
            (
                "Ausência de validação Human-in-the-Loop (HITL)",
                f"Todos os {total_targets} alvos deste snapshot permanecem com status 'pendente' "
                "(0 revisados por geólogo). Recomenda-se auditoria HITL antes de priorizar campo.",
            )
        )
    elif pending_count > 0:
        disclaimers.append(
            (
                "Cobertura parcial de revisão Human-in-the-Loop (HITL)",
                f"Foram revisados {reviewed_count} de {total_targets} alvos "
                f"({confirmed_count} confirmados, {rejected_count} rejeitados), restando "
                f"{pending_count} alvos pendentes de deliberação técnica no momento do congelamento.",
            )
        )
    else:
        disclaimers.append(
            (
                "Cobertura completa de revisão Human-in-the-Loop (HITL)",
                f"Todos os {total_targets} alvos do snapshot possuem revisão registrada "
                f"({confirmed_count} confirmados e {rejected_count} rejeitados). A decisão de campo "
                "permanece sob responsabilidade técnica do geólogo signatário.",
            )
        )

    warned_targets = 0
    unique_warnings: list[str] = []
    seen_warnings: set[str] = set()
    for target in targets:
        warnings_list = target.get("data_warnings") or []
        if isinstance(warnings_list, list) and warnings_list:
            warned_targets += 1
            for item in warnings_list:
                cleaned = str(item).strip()
                if cleaned and cleaned not in seen_warnings:
                    seen_warnings.add(cleaned)
                    unique_warnings.append(cleaned)

    if high_uncertainty_count > 0 or warned_targets > 0:
        parts: list[str] = []
        if high_uncertainty_count > 0:
            parts.append(
                f"{high_uncertainty_count} alvo(s) apresentam incerteza ALTA (maior dispersão "
                "entre membros do ensemble ou distância ao domínio de treino)"
            )
        if warned_targets > 0:
            preview = "; ".join(unique_warnings[:3])
            parts.append(
                f"{warned_targets} alvo(s) possuem alertas de qualidade de dados ({preview})"
            )
        detail = " e ".join(parts)
        disclaimers.append(
            (
                "Incerteza do ensemble e qualidade dos dados de entrada",
                f"Neste lote, {detail}. Recomenda-se checagem de QA/QC laboratorial, limites de "
                "detecção (<LD) e cobertura espacial antes de avançar com sondagem.",
            )
        )
    else:
        disclaimers.append(
            (
                "Incerteza do ensemble dentro do envelope nominal",
                "Nenhum alvo atingiu classificação de incerteza ALTA nem disparou alertas de "
                "qualidade de dados neste snapshot; ainda assim, baixa dispersão do modelo não "
                "elimina incerteza geológica intrínseca.",
            )
        )

    disclaimers.append(
        (
            "Imutabilidade e cadeia de custódia digital",
            "Este PDF foi gerado diretamente a partir do snapshot JSON canônico imutável selado "
            "pelo hash SHA-256 indicado no cabeçalho. Alterações posteriores de feedback HITL não "
            "modificam este laudo; a integridade pode ser auditada via GET /api/v1/reports/{id}/verify.",
        )
    )
    return disclaimers


def build_report_pdf_bytes(
    *,
    report_id: str,
    prediction_id: str,
    tenant_id: str,
    project_name: str,
    generated_by: str,
    sha256_hash: str,
    summary: dict[str, Any],
    canonical_payload: dict[str, Any],
    created_at: dt.datetime | str | None = None,
    top_n: int = 20,
) -> bytes:
    """Gera os bytes de um laudo técnico executivo A4 em PDF a partir do snapshot congelado."""
    raw_targets = canonical_payload.get("targets")
    targets: list[dict[str, Any]] = [t for t in raw_targets if isinstance(t, dict)] if isinstance(raw_targets, list) else []
    sorted_targets = sorted(targets, key=lambda item: float(item.get("score", 0.0)), reverse=True)
    top_targets = sorted_targets[: max(1, top_n)]

    total_targets = int(summary.get("total_targets", len(targets)))
    confirmed_count = int(summary.get("confirmed_count", sum(1 for t in targets if t.get("status") == "confirmado")))
    rejected_count = int(summary.get("rejected_count", sum(1 for t in targets if t.get("status") == "rejeitado")))
    pending_count = int(summary.get("pending_count", sum(1 for t in targets if t.get("status") == "pendente")))
    top_score = float(summary.get("top_score", max((float(t.get("score", 0.0)) for t in targets), default=0.0)))
    strong_count = sum(1 for t in targets if float(t.get("score", 0.0)) >= 80.0)
    q4_count = int(summary.get("q4_count", sum(1 for t in targets if t.get("quartile") == "Q4")))
    high_uncertainty_count = int(
        summary.get("high_uncertainty_count", sum(1 for t in targets if t.get("uncertainty_level") == "ALTA"))
    )

    dataset_name = str(canonical_payload.get("dataset_name") or "—")
    model_version = str(canonical_payload.get("model_version") or "—")
    engine_used = str(canonical_payload.get("engine_used") or "—")
    timestamp_iso = _format_iso_timestamp(created_at)

    styles = getSampleStyleSheet()
    style_kicker = ParagraphStyle(
        "orenai_kicker",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=_CLAY,
        spaceAfter=2,
    )
    style_title = ParagraphStyle(
        "orenai_title",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=_INK,
        alignment=0,
        spaceAfter=4,
    )
    style_subtitle = ParagraphStyle(
        "orenai_subtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=_MUTED,
        spaceAfter=8,
    )
    style_h2 = ParagraphStyle(
        "orenai_h2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=14,
        textColor=_INK,
        spaceBefore=10,
        spaceAfter=5,
    )
    style_body = ParagraphStyle(
        "orenai_body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=_INK,
    )
    style_small = ParagraphStyle(
        "orenai_small",
        parent=style_body,
        fontSize=7.8,
        leading=10.5,
        textColor=_MUTED,
    )
    style_mono = ParagraphStyle(
        "orenai_mono",
        parent=styles["Normal"],
        fontName="Courier-Bold",
        fontSize=8.2,
        leading=11,
        textColor=_INK,
    )
    style_cell = ParagraphStyle(
        "orenai_cell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.5,
        textColor=_INK,
    )
    style_cell_bold = ParagraphStyle(
        "orenai_cell_bold",
        parent=style_cell,
        fontName="Helvetica-Bold",
    )
    style_kpi_label = ParagraphStyle(
        "orenai_kpi_label",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7.2,
        leading=9,
        textColor=_MUTED,
    )
    style_kpi_value = ParagraphStyle(
        "orenai_kpi_value",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=15,
        textColor=_INK,
    )

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=f"OrenAI - Laudo Tecnico {report_id}",
        author="OrenAI MAPDA & MAS",
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
    )

    def _draw_page_chrome(canvas: Any, doc_obj: Any) -> None:
        canvas.saveState()
        page_w, page_h = A4
        # Barra superior fina em clay (identidade editorial OrenAI)
        canvas.setFillColor(_CLAY)
        canvas.rect(0, page_h - 3.5 * mm, page_w, 3.5 * mm, stroke=0, fill=1)

        # Rodapé auditável em todas as páginas
        footer_y = 11 * mm
        canvas.setStrokeColor(_BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(16 * mm, footer_y + 3.5 * mm, page_w - 16 * mm, footer_y + 3.5 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(_MUTED)
        canvas.drawString(16 * mm, footer_y, f"OrenAI  |  Laudo Técnico Imutável  |  {report_id}  |  Tenant: {tenant_id}")
        canvas.drawRightString(page_w - 16 * mm, footer_y, f"Página {doc_obj.page}")
        canvas.restoreState()

    story: list[Any] = []

    # 1. Cabeçalho editorial
    story.append(Paragraph("ORENAI  •  LAUDO TÉCNICO AUDITÁVEL DE PROSPECTIVIDADE MINERAL", style_kicker))
    story.append(Paragraph(f"Relatório Executivo — {_esc(project_name)}", style_title))
    story.append(
        Paragraph(
            f"Laudo <b>{_esc(report_id)}</b> &nbsp;|&nbsp; Predição <b>{_esc(prediction_id)}</b> "
            f"&nbsp;|&nbsp; Tenant <b>{_esc(tenant_id)}</b> &nbsp;|&nbsp; Emitido (UTC): <b>{_esc(timestamp_iso)}</b>",
            style_subtitle,
        )
    )

    # Metadados operacionais
    meta_rows = [
        [
            Paragraph(f"<b>Projeto:</b> {_esc(project_name)}", style_cell),
            Paragraph(f"<b>Dataset:</b> {_esc(dataset_name)}", style_cell),
        ],
        [
            Paragraph(f"<b>Motor ativo:</b> {_esc(engine_used)}", style_cell),
            Paragraph(f"<b>Versão do modelo:</b> {_esc(model_version)}", style_cell),
        ],
        [
            Paragraph(f"<b>Emitido por:</b> {_esc(generated_by)}", style_cell),
            Paragraph(f"<b>Timestamp ISO (UTC):</b> {_esc(timestamp_iso)}", style_cell),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[89 * mm, 89 * mm])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _IVORY),
                ("BOX", (0, 0), (-1, -1), 0.6, _BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, _BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 6))

    # 2. Selo de integridade SHA-256
    hash_box = Table(
        [
            [
                Paragraph("SELO DE INTEGRIDADE CRIPTOGRÁFICA (SHA-256 CANÔNICO)", style_kicker),
            ],
            [
                Paragraph(_esc(sha256_hash), style_mono),
            ],
            [
                Paragraph(
                    "Hash calculado sobre o snapshot JSON canônico imutável (alvos, métricas e decisões HITL). "
                    "Verifique via GET /api/v1/reports/{report_id}/verify.",
                    style_small,
                ),
            ],
        ],
        colWidths=[178 * mm],
    )
    hash_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _CLAY_TINT),
                ("LINEBEFORE", (0, 0), (0, -1), 3.0, _CLAY),
                ("BOX", (0, 0), (-1, -1), 0.5, _CLAY),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(hash_box)
    story.append(Spacer(1, 8))

    # 3. Resumo de KPIs
    story.append(Paragraph("1. Resumo Executivo e Auditoria HITL", style_h2))
    kpi_rows = [
        [
            Paragraph("TOTAL DE ALVOS", style_kpi_label),
            Paragraph("MAIOR SCORE", style_kpi_label),
            Paragraph("ALVOS FORTES (>=80)", style_kpi_label),
            Paragraph("QUARTIL Q4 / ALTA INC.", style_kpi_label),
        ],
        [
            Paragraph(str(total_targets), style_kpi_value),
            Paragraph(f"{top_score:.1f} / 100", style_kpi_value),
            Paragraph(str(strong_count), style_kpi_value),
            Paragraph(f"{q4_count} Q4  |  {high_uncertainty_count} Alta Inc.", style_kpi_value),
        ],
        [
            Paragraph("HITL CONFIRMADOS", style_kpi_label),
            Paragraph("HITL REJEITADOS", style_kpi_label),
            Paragraph("HITL PENDENTES", style_kpi_label),
            Paragraph("COBERTURA REVISÃO", style_kpi_label),
        ],
        [
            Paragraph(str(confirmed_count), style_kpi_value),
            Paragraph(str(rejected_count), style_kpi_value),
            Paragraph(str(pending_count), style_kpi_value),
            Paragraph(
                f"{((confirmed_count + rejected_count) / total_targets * 100.0):.0f}%"
                if total_targets > 0
                else "0%",
                style_kpi_value,
            ),
        ],
    ]
    kpi_table = Table(kpi_rows, colWidths=[44.5 * mm, 44.5 * mm, 44.5 * mm, 44.5 * mm])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _IVORY),
                ("BACKGROUND", (0, 1), (-1, 1), _WHITE),
                ("BACKGROUND", (0, 2), (-1, 2), _IVORY),
                ("BACKGROUND", (0, 3), (-1, 3), _WHITE),
                ("BOX", (0, 0), (-1, -1), 0.6, _BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, _BORDER),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(kpi_table)
    story.append(Spacer(1, 8))

    # 4. Tabela Top-20 alvos prioritários
    story.append(Paragraph(f"2. Top-{len(top_targets)} Alvos Prioritários", style_h2))
    if top_targets:
        header_style = ParagraphStyle(
            "orenai_tbl_hdr",
            parent=style_cell_bold,
            textColor=_WHITE,
            fontSize=7.4,
            leading=9.2,
        )
        table_rows: list[list[Any]] = [
            [
                Paragraph("#", header_style),
                Paragraph("Amostra", header_style),
                Paragraph("Região", header_style),
                Paragraph("Score", header_style),
                Paragraph("Perc. / Q", header_style),
                Paragraph("Incerteza", header_style),
                Paragraph("Status", header_style),
                Paragraph("Fator SHAP Principal", header_style),
            ]
        ]
        for idx, target in enumerate(top_targets, start=1):
            score_val = float(target.get("score", 0.0))
            percentile_val = float(target.get("percentile", 50.0))
            quartile_val = str(target.get("quartile") or "Q2")
            uncertainty_val = float(target.get("uncertainty", 0.25))
            uncertainty_lvl = str(target.get("uncertainty_level") or "BAIXA")
            status_txt = _format_status_label(target.get("status"))
            top_shap = _extract_top_shap_factor(target)

            table_rows.append(
                [
                    Paragraph(str(idx), style_cell_bold),
                    Paragraph(_esc(target.get("sample_id")), style_cell_bold),
                    Paragraph(_esc(target.get("region")), style_cell),
                    Paragraph(f"{score_val:.1f}", style_cell_bold),
                    Paragraph(f"P{percentile_val:.0f} / {_esc(quartile_val)}", style_cell),
                    Paragraph(f"{uncertainty_val:.2f} ({_esc(uncertainty_lvl)})", style_cell),
                    Paragraph(_esc(status_txt), style_cell),
                    Paragraph(_esc(top_shap), style_cell),
                ]
            )

        targets_table = Table(
            table_rows,
            colWidths=[8 * mm, 24 * mm, 30 * mm, 15 * mm, 20 * mm, 22 * mm, 20 * mm, 39 * mm],
            repeatRows=1,
        )
        targets_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), _INK),
                    ("TEXTCOLOR", (0, 0), (-1, 0), _WHITE),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [_WHITE, _IVORY]),
                    ("BOX", (0, 0), (-1, -1), 0.6, _INK),
                    ("INNERGRID", (0, 0), (-1, -1), 0.35, _BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        story.append(targets_table)
    else:
        story.append(
            Paragraph(
                "Nenhum alvo encontrado no snapshot canônico deste laudo.",
                style_body,
            )
        )
    story.append(Spacer(1, 10))

    # 5. Limitações e ressalvas honestas (derivadas dos dados)
    story.append(Paragraph("3. Limitações Técnicas, Escopo e Ressalvas", style_h2))
    disclaimers = _build_honest_disclaimers(
        engine_used=engine_used,
        model_version=model_version,
        total_targets=total_targets,
        confirmed_count=confirmed_count,
        rejected_count=rejected_count,
        pending_count=pending_count,
        high_uncertainty_count=high_uncertainty_count,
        targets=targets,
    )
    for title_txt, desc_txt in disclaimers:
        story.append(Paragraph(f"<b>{_esc(title_txt)}:</b> {_esc(desc_txt)}", style_body))
        story.append(Spacer(1, 3.5))

    doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)
    return buffer.getvalue()


def build_pdf_from_report_artifact(report: ReportArtifact, top_n: int = 20) -> bytes:
    """Wrapper direto para renderizar um registro ORM `ReportArtifact` em PDF."""
    return build_report_pdf_bytes(
        report_id=report.id,
        prediction_id=report.prediction_id,
        tenant_id=report.tenant_id,
        project_name=report.project_name,
        generated_by=report.generated_by,
        sha256_hash=report.sha256_hash,
        summary=report.summary_json or {},
        canonical_payload=report.canonical_payload_json or {},
        created_at=report.created_at,
        top_n=top_n,
    )
