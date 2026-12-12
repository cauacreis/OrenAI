(function initOrenAIReportExporter(globalScope) {
  "use strict";

  const helpers = globalScope.OrenAIHelpers || {};
  const escapeHtml =
    typeof helpers.escapeHtml === "function"
      ? helpers.escapeHtml
      : function fallbackEscape(value) {
          return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
        };
  const formatGeologicalFactor =
    typeof helpers.formatGeologicalFactor === "function"
      ? helpers.formatGeologicalFactor
      : (value) => String(value ?? "");
  const formatValidationStatus =
    typeof helpers.formatValidationStatus === "function"
      ? helpers.formatValidationStatus
      : (status) => {
          if (status === "confirmado") return "Validado";
          if (status === "rejeitado") return "Descartado";
          return "Aguardando";
        };

  function formatCoordPair(target) {
    if (target && Number.isFinite(target.lat) && Number.isFinite(target.lon)) {
      return `${target.lat.toFixed(5)}, ${target.lon.toFixed(5)}`;
    }
    if (target && Number.isFinite(target.utmX) && Number.isFinite(target.utmY)) {
      return `UTM ${Math.round(target.utmX)}, ${Math.round(target.utmY)}`;
    }
    return "Projeção relativa";
  }

  function formatStatusLabel(status) {
    return formatValidationStatus(status, { compact: true });
  }

  function slugify(value) {
    return (
      String(value || "orenai-brief")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 48) || "orenai-brief"
    );
  }

  function buildReportPayload(context = {}) {
    const allTargets = Array.isArray(context.allTargets) ? context.allTargets : [];
    const filteredTargets = Array.isArray(context.filteredTargets)
      ? context.filteredTargets
      : allTargets;

    const sortedAll = [...allTargets].sort((a, b) => (b.score || 0) - (a.score || 0));
    const sortedFiltered = [...filteredTargets].sort((a, b) => (b.score || 0) - (a.score || 0));

    // Prioritize confirmed targets inside the active list, then top ranked targets.
    const confirmed = sortedFiltered.filter((t) => t.status === "confirmado");
    const nonConfirmed = sortedFiltered.filter((t) => t.status !== "confirmado");
    const prioritized = [...confirmed, ...nonConfirmed].slice(0, 12);

    const confirmedTotal = allTargets.filter((t) => t.status === "confirmado").length;
    const rejectedTotal = allTargets.filter((t) => t.status === "rejeitado").length;
    const pendingTotal = allTargets.filter((t) => t.status === "pendente").length;

    const now = context.generatedAt || new Date();
    const formattedDate =
      now instanceof Date
        ? now.toLocaleString("pt-BR", {
            dateStyle: "short",
            timeStyle: "short",
          })
        : String(now);

    const apiState = context.apiState || {};
    const isConnected = Boolean(apiState.online && apiState.predictionId);
    const rawAudit = context.auditReport && context.auditReport.sha256_hash ? context.auditReport : null;
    const audit = rawAudit
      ? {
          mode: "verified",
          reportId: String(rawAudit.report_id || ""),
          predictionId: String(rawAudit.prediction_id || apiState.predictionId || ""),
          sha256Hash: String(rawAudit.sha256_hash || ""),
          generatedBy: String(rawAudit.generated_by || "api"),
          projectName: String(rawAudit.project_name || "default"),
          createdAt: rawAudit.created_at ? String(rawAudit.created_at) : formattedDate,
          verified: typeof context.auditVerified === "boolean" ? context.auditVerified : null,
          loading: false,
          fallbackReason: null,
        }
      : {
          mode: "offline",
          reportId: null,
          predictionId: apiState.predictionId || null,
          sha256Hash: null,
          generatedBy: null,
          projectName: null,
          createdAt: null,
          verified: null,
          loading: Boolean(context.auditLoading),
          fallbackReason:
            context.auditFallbackReason ||
            (isConnected
              ? "Emitindo laudo imutável SHA-256 no servidor..."
              : "Relatório gerado em Modo Offline (sem registro no servidor). Conecte o servidor de análise e clique em 'Executar Análise' para emitir o selo SHA-256 imutável."),
        };

    return {
      generatedAt: formattedDate,
      datasetName: context.datasetState?.name || "malha_geoquimica.csv",
      datasetTitle: context.datasetState?.title || context.datasetState?.name || "Base ativa",
      sampleCount: context.datasetState?.samples ?? allTargets.length,
      variableCount: context.datasetState?.variables ?? 0,
      integrity: context.datasetState?.integrity ?? 95,
      scenarioLabel: context.scenarioLabel || "Padrão",
      confidenceRange: context.confidenceRange || "—",
      strongCount: context.strongCount ?? sortedAll.filter((t) => t.score >= 80).length,
      prioritizedTotal: context.prioritizedTotal ?? allTargets.length,
      engineMode: isConnected ? "online" : "offline",
      engineLabel: isConnected
        ? `Motor Conectado (${apiState.engine || "mapda_api"})`
        : "Modo Offline (Motor Estático Local)",
      modelVersion: apiState.modelVersion || "orenai_mapda_local",
      predictionId: apiState.predictionId || null,
      intent: apiState.intent || null,
      audit,
      filtersSummary: context.filtersSummary || "Sem filtros restritivos",
      mapImageDataUrl: context.mapImageDataUrl || null,
      mapCaption: context.mapCaption || "Mapa de prospectividade OrenAI",
      counts: {
        total: allTargets.length,
        filtered: filteredTargets.length,
        confirmed: confirmedTotal,
        rejected: rejectedTotal,
        pending: pendingTotal,
      },
      topTargets: prioritized,
      shapSpotlight: prioritized.slice(0, 6),
    };
  }

  function renderShapBreakdownHtml(target) {
    const breakdown = Array.isArray(target.shapBreakdown) ? target.shapBreakdown : [];
    if (breakdown.length > 0) {
      const maxAbs = Math.max(
        0.05,
        ...breakdown.map((item) => Math.abs(Number(item.contribution) || 0)),
      );
      return `
        <div class="shap-bars">
          ${breakdown
            .slice(0, 4)
            .map((item) => {
              const val = Number(item.contribution) || 0;
              const widthPct = Math.max(10, Math.min(100, Math.round((Math.abs(val) / maxAbs) * 100)));
              const sign = val >= 0 ? "+" : "";
              const cls = val >= 0 ? "positive" : "negative";
              return `
                <div class="shap-bar-row">
                  <span class="shap-feat">${escapeHtml(formatGeologicalFactor(item.feature))}</span>
                  <div class="shap-track"><div class="shap-fill ${cls}" style="width:${widthPct}%"></div></div>
                  <strong class="shap-val ${cls}">${sign}${val.toFixed(3)}</strong>
                </div>
              `;
            })
            .join("")}
        </div>
      `;
    }

    const factors = Array.isArray(target.factors) ? target.factors : [];
    return `
      <div class="shap-chips">
        ${factors.map((f) => `<span class="shap-chip">${escapeHtml(formatGeologicalFactor(f))}</span>`).join("")}
      </div>
    `;
  }

  function formatPercentileBadge(target) {
    if (target && Number.isFinite(Number(target.percentile))) {
      const p = Number(target.percentile).toFixed(1);
      const q = target.quartile ? ` · ${target.quartile}` : "";
      return `P${p}${q}`;
    }
    return "—";
  }

  function renderModalAuditSealHtml(audit) {
    if (!audit || audit.mode !== "verified") {
      const reason =
        (audit && audit.fallbackReason) ||
        "Relatório gerado em Modo Offline (sem snapshot registrado no servidor).";
      return `
        <div class="report-audit-seal is-offline">
          <div class="report-audit-head">
            <strong>${audit && audit.loading ? "Registrando selo SHA-256…" : "Modo Offline — Sem Selo SHA-256 do Servidor"}</strong>
            <span class="report-audit-pill is-offline">${audit && audit.loading ? "Sincronizando" : "Local"}</span>
          </div>
          <p class="report-audit-note">${escapeHtml(reason)}</p>
        </div>
      `;
    }

    const verifyBadge =
      audit.verified === true
        ? '<span class="report-audit-pill is-verified">Integridade verificada</span>'
        : audit.verified === false
          ? '<span class="report-audit-pill is-tampered">Hash divergente</span>'
          : '<span class="report-audit-pill is-verified">SHA-256 Imutável</span>';

    return `
      <div class="report-audit-seal is-verified">
        <div class="report-audit-head">
          <div>
            <strong>Selo de Integridade SHA-256</strong>
            <span class="report-audit-meta">Laudo <code>${escapeHtml(audit.reportId)}</code> · Emissor: ${escapeHtml(audit.generatedBy)}</span>
          </div>
          ${verifyBadge}
        </div>
        <div class="audit-hash-row">
          <code id="reportSha256Code" class="audit-hash-code">${escapeHtml(audit.sha256Hash)}</code>
          <span class="copy-inline">
            <button
              type="button"
              class="copy-coord-btn"
              command="--copy"
              commandfor="reportSha256Code"
              aria-label="Copiar hash SHA-256 do laudo"
              title="Copiar SHA-256"
            >
              <i data-lucide="copy" aria-hidden="true"></i>
            </button>
            <span class="copy-tip" role="status"></span>
          </span>
          <button
            type="button"
            class="ghost-button small"
            id="verifyReportHashButton"
            data-report-id="${escapeHtml(audit.reportId)}"
          >
            Verificar integridade
          </button>
        </div>
      </div>
    `;
  }

  function renderModalPreviewHtml(payload) {
    const engineClass = payload.engineMode === "online" ? "is-online" : "is-offline";
    const mapPreviewHtml = payload.mapImageDataUrl
      ? `
        <figure class="report-map-figure">
          <img src="${payload.mapImageDataUrl}" alt="Captura do mapa de prospectividade OrenAI" />
          <figcaption>${escapeHtml(payload.mapCaption)}</figcaption>
        </figure>
      `
      : "";

    const topRowsHtml = payload.shapSpotlight
      .map((target) => {
        const rationaleHtml = target.geologistRationale
          ? `<p class="report-rationale">${escapeHtml(target.geologistRationale)}</p>`
          : "";
        const warnings = Array.isArray(target.dataWarnings) ? target.dataWarnings : [];
        const warningText =
          warnings.length > 0
            ? warnings.join(" · ")
            : target.missingChemWarning
              ? "Fe e Mn zerados na amostra — validar ensaio antes de priorizar."
              : "";
        const warningHtml = warningText
          ? `<p class="report-warning">${escapeHtml(warningText)}</p>`
          : "";
        const coordText = formatCoordPair(target);
        const coordElId = `report-coord-${slugify(target.id)}`;
        const hasCopyableCoords =
          Number.isFinite(target.lat) && Number.isFinite(target.lon);
        const copyControlHtml = hasCopyableCoords
          ? `
            <span class="copy-inline">
              <button
                type="button"
                class="copy-coord-btn"
                command="--copy"
                commandfor="${escapeHtml(coordElId)}"
                aria-label="Copiar coordenadas de ${escapeHtml(target.id)}"
                title="Copiar Lat, Lon"
              >
                <i data-lucide="copy" aria-hidden="true"></i>
              </button>
              <span class="copy-tip" role="status"></span>
            </span>
          `
          : "";
        return `
          <div class="report-target-card">
            <div class="report-target-head">
              <div>
                <strong>${escapeHtml(target.id)}</strong>
                <span class="report-target-lito">${escapeHtml(target.lithology || target.region)}</span>
              </div>
              <div class="report-target-badges">
                <span class="report-score-pill">${escapeHtml(target.score)}%</span>
                <span class="percentile-pill">${escapeHtml(formatPercentileBadge(target))}</span>
                <span class="status-badge ${escapeHtml(target.status)}">${escapeHtml(formatStatusLabel(target.status))}</span>
              </div>
            </div>
            <div class="report-target-meta">
              <span class="report-coord-wrap">
                Coord.: <span id="${escapeHtml(coordElId)}">${escapeHtml(coordText)}</span>
                ${copyControlHtml}
              </span>
              <span>Risco: ${escapeHtml(target.risk ?? "—")}%</span>
            </div>
            ${renderShapBreakdownHtml(target)}
            ${rationaleHtml}
            ${warningHtml}
          </div>
        `;
      })
      .join("");

    return `
      <div class="report-meta-strip">
        <span class="report-engine-pill ${engineClass}">${escapeHtml(payload.engineLabel)}</span>
        <span>Base geoquímica: <strong>${escapeHtml(payload.datasetTitle)}</strong></span>
        ${payload.predictionId ? `<span>Registro: <code>${escapeHtml(payload.predictionId)}</code></span>` : ""}
        <span>Gerado em: ${escapeHtml(payload.generatedAt)}</span>
      </div>

      ${renderModalAuditSealHtml(payload.audit)}

      <div class="report-kpi-grid">
        <article>
          <span>Amostras / Alvos</span>
          <strong>${escapeHtml(payload.sampleCount)} / ${escapeHtml(payload.counts.filtered)}</strong>
          <small>${escapeHtml(payload.filtersSummary)}</small>
        </article>
        <article>
          <span>Anomalias fortes</span>
          <strong>${escapeHtml(payload.strongCount)}</strong>
          <small>Faixa: ${escapeHtml(payload.confidenceRange)}</small>
        </article>
        <article>
          <span>Validação Geológica</span>
          <strong>${escapeHtml(payload.counts.confirmed)} val. · ${escapeHtml(payload.counts.rejected)} desc.</strong>
          <small>${escapeHtml(payload.counts.pending)} aguardando</small>
        </article>
      </div>

      ${mapPreviewHtml}

      <div class="report-section-title">
        <span>Alvos Prioritários e Fatores de Influência</span>
        <small>Exibindo ${escapeHtml(payload.shapSpotlight.length)} destaques de ${escapeHtml(payload.counts.filtered)} alvos ativos</small>
      </div>
      <div class="report-target-list">
        ${topRowsHtml || '<p class="report-empty">Nenhum alvo disponível nos filtros atuais.</p>'}
      </div>
    `;
  }

  function buildStandaloneHtmlDocument(payload) {
    const mapImgBlock = payload.mapImageDataUrl
      ? `
        <section class="section avoid-break">
          <h2>Mapa de Prospectividade</h2>
          <figure class="map-box">
            <img src="${payload.mapImageDataUrl}" alt="Mapa de prospectividade OrenAI" />
            <figcaption>${escapeHtml(payload.mapCaption)}</figcaption>
          </figure>
        </section>
      `
      : "";

    const tableRows = payload.topTargets
      .map(
        (t, idx) => `
        <tr>
          <td><strong>#${idx + 1}</strong></td>
          <td><strong>${escapeHtml(t.id)}</strong></td>
          <td>${escapeHtml(t.lithology || t.region)}</td>
          <td class="mono">${escapeHtml(formatCoordPair(t))}</td>
          <td class="mono"><strong>${escapeHtml(t.score)}%</strong></td>
          <td class="mono">${escapeHtml(formatPercentileBadge(t))}</td>
          <td class="mono">${escapeHtml(t.risk ?? "—")}%</td>
          <td>${escapeHtml((t.factors || []).map((f) => formatGeologicalFactor(f)).join(", "))}</td>
          <td><span class="badge ${escapeHtml(t.status)}">${escapeHtml(formatStatusLabel(t.status))}</span></td>
        </tr>
      `,
      )
      .join("");

    const shapCards = payload.shapSpotlight
      .map((t) => {
        const warnings = Array.isArray(t.dataWarnings) ? t.dataWarnings : [];
        const warningText =
          warnings.length > 0
            ? warnings.join(" · ")
            : t.missingChemWarning
              ? "Fe e Mn zerados na amostra — checar laboratório."
              : "";
        return `
          <article class="shap-card avoid-break">
            <div class="shap-card-head">
              <div>
                <strong>${escapeHtml(t.id)}</strong> — ${escapeHtml(t.lithology || t.region)}
                <div class="muted small mono">${escapeHtml(formatCoordPair(t))}</div>
              </div>
              <div>
                <span class="score-tag">${escapeHtml(t.score)}%</span>
                <span class="badge ${escapeHtml(t.status)}">${escapeHtml(formatStatusLabel(t.status))}</span>
              </div>
            </div>
            ${renderShapBreakdownHtml(t)}
            ${t.geologistRationale ? `<p class="rationale">${escapeHtml(t.geologistRationale)}</p>` : ""}
            ${warningText ? `<p class="warn-line">⚠ ${escapeHtml(warningText)}</p>` : ""}
          </article>
        `;
      })
      .join("");

    const intentLine = payload.intent
      ? `Commodity: ${escapeHtml(payload.intent.commodity || "ouro")} · Domínio: ${escapeHtml(payload.intent.specialist_active || "Ouro Orogênico")}`
      : `Cenário: ${escapeHtml(payload.scenarioLabel)}`;

    return `<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <title>OrenAI Relatório Técnico — ${escapeHtml(payload.datasetTitle)}</title>
  <style>
    @page { size: A4; margin: 14mm; }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 24px;
      background: #f7f6f2;
      color: #17191b;
      font-family: Inter, "Segoe UI", system-ui, -apple-system, sans-serif;
      font-size: 13px;
      line-height: 1.45;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }
    .sheet {
      max-width: 960px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #d7d2c8;
      border-radius: 10px;
      padding: 28px 32px;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 16px;
      padding-bottom: 16px;
      border-bottom: 2px solid #117e7f;
    }
    .brand-eyebrow {
      color: #117e7f;
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.06em;
      text-transform: uppercase;
    }
    h1 { margin: 4px 0 6px; font-size: 24px; line-height: 1.15; }
    h2 { margin: 0 0 10px; font-size: 16px; color: #0b6d6f; border-bottom: 1px solid #e5dfd5; padding-bottom: 6px; }
    .meta-right { text-align: right; font-size: 12px; color: #45494a; }
    .pill {
      display: inline-block;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
      margin-bottom: 6px;
    }
    .pill.online { background: #dcefed; color: #0b6d6f; border: 1px solid #117e7f; }
    .pill.offline { background: rgba(201,135,43,0.16); color: #744b13; border: 1px solid #c9872b; }
    .audit-seal-box {
      margin: 14px 0 18px;
      padding: 12px 14px;
      border-radius: 8px;
      border: 1px solid #d7d2c8;
      background: #faf9f6;
    }
    .audit-seal-box.is-verified { border-color: #117e7f; background: #f2f9f8; }
    .audit-seal-box.is-offline { border-color: #c9872b; background: rgba(201,135,43,0.08); }
    .audit-seal-title { font-size: 12px; font-weight: 800; text-transform: uppercase; color: #0b6d6f; margin-bottom: 4px; }
    .audit-seal-box.is-offline .audit-seal-title { color: #744b13; }
    .audit-hash-line {
      margin-top: 6px;
      padding: 6px 8px;
      border-radius: 6px;
      background: #ffffff;
      border: 1px solid #d7d2c8;
      font-family: ui-monospace, Consolas, monospace;
      font-size: 11px;
      word-break: break-all;
      overflow-wrap: anywhere;
    }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
      margin: 18px 0 22px;
    }
    .kpi {
      border: 1px solid #e5dfd5;
      border-radius: 8px;
      padding: 10px 12px;
      background: #faf9f6;
    }
    .kpi span { display: block; font-size: 11px; color: #55595e; text-transform: uppercase; font-weight: 700; }
    .kpi strong { display: block; margin-top: 4px; font-size: 18px; color: #117e7f; font-variant-numeric: tabular-nums; }
    .kpi small { color: #6f746f; font-size: 11px; }
    .section { margin-top: 22px; }
    .map-box { margin: 0; border: 1px solid #d7d2c8; border-radius: 8px; overflow: hidden; background: #fbfaf6; }
    .map-box img { display: block; width: 100%; max-height: 360px; object-fit: contain; background: #fbfaf6; }
    .map-box figcaption { padding: 8px 12px; font-size: 11.5px; color: #45494a; border-top: 1px solid #e5dfd5; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; }
    th, td { padding: 8px 9px; border-bottom: 1px solid #e5dfd5; text-align: left; vertical-align: top; }
    th { background: #f3f1eb; color: #45494a; font-size: 11px; text-transform: uppercase; }
    .mono { font-variant-numeric: tabular-nums; font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }
    .badge.confirmado { background: rgba(43,155,96,0.14); color: #1f6d45; }
    .badge.rejeitado { background: rgba(217,75,55,0.14); color: #8e2d24; }
    .badge.pendente { background: #dcefed; color: #0b6d6f; }
    .shap-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
    .shap-card {
      border: 1px solid #e5dfd5;
      border-radius: 8px;
      padding: 12px;
      background: #faf9f6;
    }
    .shap-card-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
      margin-bottom: 8px;
    }
    .score-tag { font-weight: 800; color: #117e7f; margin-right: 6px; font-variant-numeric: tabular-nums; }
    .shap-bars { display: grid; gap: 5px; margin-top: 6px; }
    .shap-bar-row { display: grid; grid-template-columns: 112px 1fr 52px; align-items: center; gap: 8px; font-size: 11.5px; }
    .shap-feat { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #3e4244; }
    .shap-track { height: 7px; border-radius: 999px; background: #e5dfd5; overflow: hidden; }
    .shap-fill.positive { height: 100%; background: #117e7f; border-radius: 999px; }
    .shap-fill.negative { height: 100%; background: #d94b37; border-radius: 999px; }
    .shap-val { text-align: right; font-variant-numeric: tabular-nums; }
    .shap-val.positive { color: #0b6d6f; }
    .shap-val.negative { color: #8e2d24; }
    .shap-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
    .shap-chip { padding: 2px 8px; border-radius: 999px; background: #edf0f0; color: #3e4244; font-size: 11px; font-weight: 700; }
    .rationale { margin: 8px 0 0; color: #3e4244; font-size: 12px; }
    .warn-line { margin: 6px 0 0; padding: 4px 8px; border-radius: 4px; background: rgba(201,135,43,0.16); color: #744b13; font-size: 11.5px; font-weight: 600; }
    .muted { color: #6f746f; }
    .small { font-size: 11px; }
    .avoid-break { break-inside: avoid; page-break-inside: avoid; }
    footer {
      margin-top: 24px;
      padding-top: 12px;
      border-top: 1px solid #e5dfd5;
      font-size: 11.5px;
      color: #55595e;
      display: flex;
      justify-content: space-between;
      gap: 12px;
    }
    @media print {
      body { background: #ffffff; padding: 0; }
      .sheet { border: 0; border-radius: 0; padding: 0; max-width: none; }
    }
  </style>
</head>
<body>
  <div class="sheet">
    <header>
      <div>
        <div class="brand-eyebrow">OrenAI · Relatório Técnico de Prospecção Mineral</div>
        <h1>${escapeHtml(payload.datasetTitle)}</h1>
        <div class="muted">${intentLine} · Arquivo: ${escapeHtml(payload.datasetName)}</div>
      </div>
      <div class="meta-right">
        <div class="pill ${payload.engineMode === "online" ? "online" : "offline"}">${escapeHtml(payload.engineLabel)}</div>
        <div>Gerado em: <strong>${escapeHtml(payload.generatedAt)}</strong></div>
        <div>Modelo: ${escapeHtml(payload.modelVersion)}</div>
        ${payload.predictionId ? `<div class="mono">ID: ${escapeHtml(payload.predictionId)}</div>` : ""}
      </div>
    </header>

    ${
      payload.audit && payload.audit.mode === "verified"
        ? `
      <section class="audit-seal-box is-verified avoid-break">
        <div class="audit-seal-title">Selo de Integridade SHA-256 · Laudo Imutável</div>
        <div class="small">Laudo ID: <span class="mono">${escapeHtml(payload.audit.reportId)}</span> · Projeto: <strong>${escapeHtml(payload.audit.projectName)}</strong> · Emissor: ${escapeHtml(payload.audit.generatedBy)}</div>
        <div class="audit-hash-line">SHA-256: ${escapeHtml(payload.audit.sha256Hash)}</div>
      </section>
    `
        : `
      <section class="audit-seal-box is-offline avoid-break">
        <div class="audit-seal-title">Modo Offline — Sem Selo SHA-256 do Servidor</div>
        <div class="small">${escapeHtml((payload.audit && payload.audit.fallbackReason) || "Relatório gerado localmente sem snapshot registrado na API.")}</div>
      </section>
    `
    }

    <section class="kpi-grid">
      <div class="kpi">
        <span>Amostras analisadas</span>
        <strong>${escapeHtml(payload.sampleCount)}</strong>
        <small>${escapeHtml(payload.variableCount)} variáveis · ${escapeHtml(payload.integrity)}% qualidade</small>
      </div>
      <div class="kpi">
        <span>Alvos no recorte</span>
        <strong>${escapeHtml(payload.counts.filtered)} / ${escapeHtml(payload.counts.total)}</strong>
        <small>${escapeHtml(payload.filtersSummary)}</small>
      </div>
      <div class="kpi">
        <span>Anomalias fortes</span>
        <strong>${escapeHtml(payload.strongCount)}</strong>
        <small>Confiança: ${escapeHtml(payload.confidenceRange)}</small>
      </div>
      <div class="kpi">
        <span>Validação Geológica</span>
        <strong>${escapeHtml(payload.counts.confirmed)} val.</strong>
        <small>${escapeHtml(payload.counts.rejected)} descartados · ${escapeHtml(payload.counts.pending)} aguardando</small>
      </div>
    </section>

    ${mapImgBlock}

    <section class="section">
      <h2>Top Alvos Priorizados</h2>
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Amostra</th>
            <th>Litologia / Região</th>
            <th>Coordenadas</th>
            <th>Índice</th>
            <th>Percentil</th>
            <th>Risco</th>
            <th>Fatores de Influência</th>
            <th>Validação</th>
          </tr>
        </thead>
        <tbody>
          ${tableRows || '<tr><td colspan="9">Nenhum alvo selecionado nos filtros atuais.</td></tr>'}
        </tbody>
      </table>
    </section>

    <section class="section">
      <h2>Justificativa Geoquímica e Fatores de Influência</h2>
      <div class="shap-grid">
        ${shapCards || "<p>Sem destaques para exibir.</p>"}
      </div>
    </section>

    <footer>
      <span>Soberania técnica: a decisão final de campanha e sondagem pertence exclusivamente ao geólogo responsável.</span>
      <span>OrenAI Prospecção Mineral</span>
    </footer>
  </div>
</body>
</html>`;
  }

  function buildPlainTextReport(payload) {
    const topTarget = payload.topTargets[0];
    const lines = [
      "OrenAI — Relatório Técnico de Prospecção Mineral",
      "================================================",
      `Gerado em: ${payload.generatedAt}`,
      `Ambiente: ${payload.engineLabel} (${payload.modelVersion})`,
      payload.predictionId ? `Registro ID: ${payload.predictionId}` : null,
      payload.audit && payload.audit.mode === "verified"
        ? `Laudo Imutável ID: ${payload.audit.reportId}`
        : null,
      payload.audit && payload.audit.mode === "verified"
        ? `SHA-256: ${payload.audit.sha256Hash}`
        : `Auditoria: ${(payload.audit && payload.audit.fallbackReason) || "Gerado em Modo Offline (sem SHA-256 do servidor)."}`,
      `Base geoquímica: ${payload.datasetTitle} (${payload.datasetName})`,
      `Amostras: ${payload.sampleCount} | Variáveis: ${payload.variableCount} | Qualidade dos dados: ${payload.integrity}%`,
      `Filtros: ${payload.filtersSummary}`,
      "",
      `Alvos no recorte: ${payload.counts.filtered} de ${payload.counts.total}`,
      `Anomalias fortes (>=80%): ${payload.strongCount}`,
      `Faixa de confiança: ${payload.confidenceRange}`,
      `Validação Geológica: ${payload.counts.confirmed} validados, ${payload.counts.rejected} descartados, ${payload.counts.pending} aguardando`,
      "",
      "Alvos Prioritários:",
      ...payload.topTargets.map(
        (t, idx) =>
          `${idx + 1}. ${t.id} | ${t.lithology || t.region} | Índice ${t.score}% | Risco ${t.risk ?? "—"}% | ${formatCoordPair(t)} | Validação: ${formatStatusLabel(t.status)} | Fatores: ${(t.factors || []).map((f) => formatGeologicalFactor(f)).join(", ")}`,
      ),
      "",
      topTarget && topTarget.geologistRationale
        ? `Parecer do alvo líder: ${topTarget.geologistRationale}`
        : null,
      "Soberania técnica: o modelo atua como apoio à decisão geológica e não substitui a validação de campo.",
    ];
    return lines.filter((line) => line !== null).join("\n");
  }

  function triggerBlobDownload(content, mimeType, fileName) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    globalScope.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadHtmlReport(payload) {
    const html = buildStandaloneHtmlDocument(payload);
    const fileName = `orenai-relatorio-${slugify(payload.datasetTitle)}.html`;
    triggerBlobDownload(html, "text/html;charset=utf-8", fileName);
    return fileName;
  }

  function downloadTextReport(payload) {
    const text = buildPlainTextReport(payload);
    const fileName = `orenai-mapda-brief-${slugify(payload.datasetTitle)}.txt`;
    triggerBlobDownload(text, "text/plain;charset=utf-8", fileName);
    return fileName;
  }

  function printReportPdf(payload) {
    if (typeof document === "undefined") return false;
    const html = buildStandaloneHtmlDocument(payload);
    const iframe = document.createElement("iframe");
    iframe.style.position = "fixed";
    iframe.style.right = "0";
    iframe.style.bottom = "0";
    iframe.style.width = "0";
    iframe.style.height = "0";
    iframe.style.border = "0";
    iframe.setAttribute("aria-hidden", "true");

    let cleaned = false;
    const cleanup = () => {
      if (cleaned) return;
      cleaned = true;
      iframe.remove();
    };

    iframe.addEventListener("load", () => {
      try {
        const win = iframe.contentWindow;
        if (!win) {
          cleanup();
          return;
        }
        win.addEventListener("afterprint", cleanup, { once: true });
        win.focus();
        win.print();
        globalScope.setTimeout(cleanup, 60000);
      } catch (_) {
        cleanup();
      }
    });

    iframe.srcdoc = html;
    document.body.appendChild(iframe);
    return true;
  }

  globalScope.OrenAIReportExporter = {
    buildReportPayload,
    renderModalPreviewHtml,
    buildStandaloneHtmlDocument,
    buildPlainTextReport,
    downloadHtmlReport,
    downloadTextReport,
    printReportPdf,
  };
})(typeof window !== "undefined" ? window : globalThis);
