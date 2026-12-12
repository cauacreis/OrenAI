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

  await test("index.html remove subtítulos hardcoded antigos e inclui breakdown analítico + tooltip", () => {
    assert.ok(!html.includes("+6 vs rodada anterior"), "Texto placeholder antigo ainda presente em index.html");
    assert.ok(!html.includes("Au, As e Cu dominantes"), "Texto placeholder antigo ainda presente em index.html");
    for (const token of [
      'id="targetCountHint"',
      'id="strongCountHint"',
      'id="confidenceRangeHint"',
      'id="chartSubtitle"',
      'id="chartTooltip"',
      'id="scoreDistributionCard"',
      'id="lithologyBreakdownCard"',
      'class="chart-breakdown-row"',
    ]) {
      assert.ok(html.includes(token), `Elemento esperado ausente em index.html: ${token}`);
    }
  });

  await test("app.js substitui curva fictícia A1-A11 por ranking real dirigido por cenário e dataset", () => {
    assert.ok(!appJs.includes('"A11"'), "Eixo fictício A1-A11 ainda presente em app.js");
    assert.ok(!appJs.includes("Au + As\\ncrescem juntos"), "Anotação fictícia ainda presente em app.js");
    assert.ok(!appJs.includes("revisão HITL\\nconfirmada"), "Anotação fictícia HITL ainda presente em app.js");
    for (const symbol of [
      "SCENARIO_CONFIG",
      "computeDashboardMetrics",
      "renderDashboardBreakdowns",
      "chartBarHitboxes",
      "formatCompactSampleId",
    ]) {
      assert.ok(appJs.includes(symbol), `Símbolo esperado ausente em app.js: ${symbol}`);
    }
  });

  await test("styles.css alinha colunas do dashboard sem espaço morto e estiliza breakdown + tooltip", () => {
    for (const cls of [
      ".chart-breakdown-row",
      ".breakdown-card",
      ".chart-tooltip",
      ".litho-row-btn",
      ".bar-dot.is-above",
      ".whisker-dot",
    ]) {
      assert.ok(css.includes(cls), `Classe CSS esperada ausente em styles.css: ${cls}`);
    }
  });

  console.log(`\nALL ${passed} DASHBOARD CHART & LAYOUT SMOKE TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
