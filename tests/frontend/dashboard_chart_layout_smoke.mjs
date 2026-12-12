import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, "..", "..");
const mvpDir = path.join(repoRoot, "mvp");

async function runTests() {
  let passed = 0;
  async function test(name, fn) {
    await fn();
    passed += 1;
    console.log(`PASS: ${name}`);
  }

  const html = fs.readFileSync(path.join(mvpDir, "index.html"), "utf8");
  const css = fs.readFileSync(path.join(mvpDir, "styles.css"), "utf8");
  const appJs = fs.readFileSync(path.join(mvpDir, "app.js"), "utf8");

  await test("index.html usa 3 KPI cards individuais, grafico unico Top 5/8/10 e tabela compacta", () => {
    assert.ok(!html.includes("+6 vs rodada anterior"), "Texto placeholder antigo ainda presente em index.html");
    assert.ok(!html.includes("Au, As e Cu dominantes"), "Texto placeholder antigo ainda presente em index.html");
    for (const token of [
      'class="kpi-card"',
      'id="targetCountHint"',
      'id="strongCountHint"',
      'id="confidenceRangeHint"',
      'data-chart-limit="5"',
      'data-chart-limit="8"',
      'data-chart-limit="10"',
      'id="chartTooltip"',
      'id="compactTopTargetsCard"',
      'id="compactTargetRows"',
      'id="jumpToReviewBtn"',
      'id="sidebarReportAction"',
      'id="sidebarQuickPdfBtn"',
      'id="sidebarPendingAction"',
      'class="header-campaign-bar"',
      'class="header-utility-actions"',
      'aria-pressed="true"',
      "<th>Fatores de Influência</th>",
      "<th>Validação Geológica</th>",
      "Análise de Prospectividade Mineral",
      "Executar Análise",
    ]) {
      assert.ok(html.includes(token), `Elemento esperado ausente em index.html: ${token}`);
    }
    for (const forbidden of [
      "Revisão HITL",
      "Feedback HITL",
      "Fatores SHAP",
      "Outliers brutos",
      "Upload geoquímico",
      "Workflow",
      "Rodar Motor MAPDA",
      "Cross-Section",
      "Prospectivity Score",
    ]) {
      assert.ok(!html.includes(forbidden), `Jargao de IA/Dev ainda presente em index.html: ${forbidden}`);
    }
  });

  await test("app.js implementa Lollipop horizontal real, seletor de limite, tabela compacta e terminologia geologica", () => {
    assert.ok(!appJs.includes('"A11"'), "Eixo ficticio A1-A11 ainda presente em app.js");
    for (const symbol of [
      "SCENARIO_CONFIG",
      "computeDashboardMetrics",
      "computeTargetConfidenceInterval",
      "chartDisplayLimit",
      "renderDashboardBreakdowns",
      "compactTargetRows",
      "formatGeologicalFactor",
      "formatValidationStatus",
    ]) {
      assert.ok(appJs.includes(symbol), `Simbolo esperado ausente em app.js: ${symbol}`);
    }
  });

  await test("styles.css usa fundo #f4f6f5 com cards brancos e estilos do Lollipop + tabela compacta", () => {
    for (const token of [
      "#f4f6f5",
      ".kpi-card",
      ".dashboard-main-col",
      ".chart-limit-switch",
      ".compact-targets-table",
      ".compact-status-dot",
      ".chart-tooltip",
      ".header-campaign-bar",
      ".scenario-cutoff-pill",
      ".quality-action-row",
      ".sidebar-report-actions",
    ]) {
      assert.ok(css.includes(token), `Estilo esperado ausente em styles.css: ${token}`);
    }
  });

  console.log(`\nALL ${passed} DASHBOARD CHART & LAYOUT SMOKE TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
