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

  await test("barra superior substitui os 3 botoes de regiao pelo dropdown #regionPresetSelect", () => {
    for (const legacyId of ["loadCrixasModelButton", "loadCrixasAnmButton", "loadGoiasBeltButton"]) {
      assert.ok(!html.includes(legacyId), `Botao legado ainda presente no HTML: ${legacyId}`);
    }
    assert.ok(html.includes('id="regionPresetSelect"'));
    assert.ok(html.includes('class="region-preset-select"'));
    assert.ok(html.includes('<option value="crixas-model" selected>Modelo Crixás (MAPDA)</option>'));
    assert.ok(html.includes('<option value="crixas-anm">Crixás ANM/SGB</option>'));
    assert.ok(html.includes('<option value="goias-belt">Faixa Goiás (SGB)</option>'));
    assert.ok(html.includes('id="uploadButton"'));
    assert.ok(html.includes('id="runAnalysisButton"'));
    assert.ok(html.includes('id="reportButton"'));
    assert.ok(html.includes('id="pitchModeButton"'));
  });

  await test("controles do mapa separam globais de exclusivos mantendo todas as funcoes", () => {
    for (const token of [
      'class="map-control-deck"',
      'data-map-mode="tactical"',
      'data-map-mode="geo"',
      'data-map-mode="subsurface"',
      'data-layer="prospectivity"',
      'data-layer="geochemistry"',
      'data-layer="risk"',
      'data-layer="uncertainty"',
      'id="mapModeOptionsBar"',
      'id="tacticalModeControls"',
      'id="geoModeControls"',
      'data-basemap="osm"',
      'data-basemap="satellite"',
      'id="subsurfaceControlsBar"',
      'id="toggle3dSatelliteBtn"',
      'id="toggleCrossSectionBtn"',
      'id="crossSectionSlider"',
    ]) {
      assert.ok(html.includes(token), `Elemento obrigatorio ausente no mapa: ${token}`);
    }
  });

  await test("styles.css inclui estilos do dropdown e da barra contextual do mapa", () => {
    for (const cls of [
      ".region-preset-select",
      ".map-control-deck",
      ".map-global-bar",
      ".map-mode-tab",
      ".map-mode-options",
      ".legend-heat-bar.is-uncertainty",
    ]) {
      assert.ok(css.includes(cls), `Classe CSS ausente: ${cls}`);
    }
  });

  await test("app.js implementa catalogo de presets, sincronizacao de CSV e controlador unificado de modos", () => {
    for (const symbol of [
      "PRESET_CATALOG",
      "selectRegionPreset",
      "syncRegionPresetSelect",
      "setActiveMapMode",
      "getActiveMapMode",
      'uncertainty: "Incerteza"',
    ]) {
      assert.ok(appJs.includes(symbol), `Simbolo esperado ausente em app.js: ${symbol}`);
    }
  });

  console.log(`\nALL ${passed} UX TOPBAR & MAP CONTROLS SMOKE TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
