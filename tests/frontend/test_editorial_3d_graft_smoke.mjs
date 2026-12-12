import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, "..", "..");
const mvpDir = path.join(repoRoot, "mvp");
const require = createRequire(import.meta.url);

function loadTerrainModuleInSandbox() {
  const sandbox = {
    console,
    Math,
    Number,
    Float32Array,
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  const code = fs.readFileSync(path.join(mvpDir, "modules", "terrain-3d-engine.js"), "utf8");
  vm.runInContext(code, sandbox, { filename: "modules/terrain-3d-engine.js" });
  return sandbox.OrenTerrain3D;
}

async function runTests() {
  let passed = 0;

  async function test(name, fn) {
    await fn();
    passed += 1;
    console.log(`PASS: ${name}`);
  }

  await test("terrain-3d-engine.js carrega via window.OrenTerrain3D e via Node require com helpers de Crixas", () => {
    const engineVm = loadTerrainModuleInSandbox();
    const engineCjs = require(path.join(mvpDir, "modules", "terrain-3d-engine.js"));

    for (const engine of [engineVm, engineCjs]) {
      assert.ok(engine, "OrenTerrain3D deve ser exportado");

      // Crixas (GO): lon -49.96068, lat -14.59179 @ zoom 11
      const tile = engine.lonLatToTileXY(-49.96068, -14.59179, 11);
      assert.equal(tile.zoom, 11);
      assert.equal(tile.tileX, 739);
      assert.equal(tile.tileY, 1107);
      assert.ok(Number.isFinite(tile.x) && Number.isFinite(tile.y));

      // AWS Terrarium DEM height decoding: (R*256 + G + B/256) - 32768
      assert.equal(engine.decodeTerrariumHeight(128, 0, 0), 0);
      assert.equal(engine.decodeTerrariumHeight(130, 144, 0), 656);
      assert.equal(engine.decodeTerrariumHeight(127, 255, 0), -1);

      // URL builders (Esri uses z/y/x, Terrarium uses z/x/y.png)
      assert.equal(
        engine.buildEsriTileUrl(11, 739, 1107),
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/11/1107/739",
      );
      assert.equal(
        engine.buildTerrariumTileUrl(11, 739, 1107),
        "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/11/739/1107.png",
      );
    }
  });

  await test("computeTerrainReliefGrid gera relevo deterministico, finito, escalavel e aceita DEM externo", () => {
    const engine = loadTerrainModuleInSandbox();
    const crixasBounds = {
      minLat: -14.9236,
      maxLat: -14.1671,
      minLon: -50.1248,
      maxLon: -49.5149,
    };

    const g1 = engine.computeTerrainReliefGrid(crixasBounds, { cols: 24, rows: 16 }, { exaggeration: 2.0 });
    const g2 = engine.computeTerrainReliefGrid(crixasBounds, { cols: 24, rows: 16 }, { exaggeration: 2.0 });
    assert.equal(g1.cols, 24);
    assert.equal(g1.rows, 16);
    assert.equal(g1.source, "procedural_dem");
    assert.equal(g1.heightsMeters.length, 24 * 16);
    assert.equal(g1.worldHeights.length, 24 * 16);
    assert.ok(Array.from(g1.heightsMeters).every(Number.isFinite));
    assert.ok(Array.from(g1.worldHeights).every(Number.isFinite));
    assert.deepEqual(Array.from(g1.worldHeights), Array.from(g2.worldHeights), "Fallback deve ser 100% deterministico");
    assert.ok(g1.reliefMeters > 20, "Relevo geologico deve ter variacao topografica");

    const sampledCenter = g1.sampleWorldHeight(0.5, 0.5);
    assert.ok(Number.isFinite(sampledCenter) && sampledCenter >= 0);

    // Exagero 0 deve achatar completamente
    const flat = engine.computeTerrainReliefGrid(crixasBounds, { cols: 16, rows: 12 }, { exaggeration: 0 });
    assert.ok(Array.from(flat.worldHeights).every((y) => y === 0));

    // DEM externo (Terrarium)
    const ext = new Float32Array(12 * 8);
    for (let i = 0; i < ext.length; i += 1) ext[i] = 420 + (i % 12) * 35;
    const realDem = engine.computeTerrainReliefGrid(
      crixasBounds,
      { cols: 12, rows: 8 },
      { exaggeration: 2.0, externalHeights: ext },
    );
    assert.equal(realDem.source, "terrarium");
    assert.equal(realDem.minMeters, 420);
    assert.equal(realDem.maxMeters, 420 + 11 * 35);
    assert.ok(realDem.sampleWorldHeight(0.95, 0.5) > realDem.sampleWorldHeight(0.05, 0.5));
  });

  await test("subsurface-three.js integra OrenTerrain3D, relevo 3D, saias geologicas e preserva controles existentes", () => {
    const code = fs.readFileSync(path.join(mvpDir, "subsurface-three.js"), "utf8");
    for (const token of [
      "window.OrenTerrain3D",
      "applyReliefToTerrainMesh",
      "rebuildTerrainSkirts",
      "setReliefConfig(",
      "requestDemReliefForBounds",
      "THREE.Raycaster",
      "orenai:subsurface-select-target",
      "localClippingEnabled = true",
      "setCrossSection(",
      "setSatelliteEnabled(",
      "uncertainty:",
      "World_Imagery/MapServer/tile",
      "captureImage()",
    ]) {
      assert.ok(code.includes(token), `Token obrigatorio ausente em subsurface-three.js: ${token}`);
    }
  });

  await test("styles.css aplica paleta editorial Ivory/Ink/Clay preservando mobile <= 720px e topbar", () => {
    const css = fs.readFileSync(path.join(mvpDir, "styles.css"), "utf8");
    for (const token of [
      "#faf9f5",
      "#141413",
      "#cc785c",
      "--accent:",
      "--accent-deep:",
      "--accent-soft:",
      ".globe-entry-link",
      ".relief-slider-wrap",
      ".region-preset-select",
      ".map-control-deck",
      ".map-global-bar",
      ".map-mode-tab",
      ".map-mode-options",
      ".legend-heat-bar.is-uncertainty",
      "@media (max-width: 720px)",
      ".map-legend-widget",
      ".table-filters",
      ".pitch-hud",
      ".report-audit-seal",
      ".audit-hash-code",
      "100dvh",
    ]) {
      assert.ok(css.includes(token), `Regra/token CSS obrigatorio ausente em styles.css: ${token}`);
    }
  });

  await test("index.html conecta entrada.html, terrain-3d-engine.js e controles de Relevo 3D sem quebrar IDs", () => {
    const html = fs.readFileSync(path.join(mvpDir, "index.html"), "utf8");
    for (const token of [
      "OrenAI",
      'href="./entrada.html"',
      'src="./modules/terrain-3d-engine.js"',
      'id="toggle3dReliefBtn"',
      'id="reliefExaggerationSlider"',
      'id="regionPresetSelect"',
      'id="toggle3dSatelliteBtn"',
      'id="toggleCrossSectionBtn"',
      'id="crossSectionSlider"',
      'id="pitchModeButton"',
    ]) {
      assert.ok(html.includes(token), `Elemento obrigatorio ausente em index.html: ${token}`);
    }
  });

  await test("entrada.html existe, e leve (< 250 KB), tem Globo 3D + ETOPO 2022 + JS valido e liga para ./index.html", () => {
    const entradaPath = path.join(mvpDir, "entrada.html");
    assert.ok(fs.existsSync(entradaPath), "mvp/entrada.html deve existir");
    const stat = fs.statSync(entradaPath);
    assert.ok(stat.size < 250 * 1024, `mvp/entrada.html excedeu 250 KB: ${stat.size} bytes`);

    const html = fs.readFileSync(entradaPath, "utf8");
    for (const token of [
      "#faf9f5",
      "#141413",
      "#cc785c",
      'id="cv3d"',
      'id="cv2d"',
      "GRID_B64",
      'href="./index.html"',
      "Goiás &amp; Crixás",
      "Greenstone Belt de Crixás",
      "Iporá Oeste",
      "Pontalina",
    ]) {
      assert.ok(html.includes(token), `Conteudo obrigatorio ausente em mvp/entrada.html: ${token}`);
    }

    assert.ok(!html.includes('href="/sala.html'), "entrada.html nao deve ter links mortos para /sala.html");
    assert.ok(!html.includes('href="/app'), "entrada.html nao deve ter links mortos para /app");

    // Validate inline JS syntax
    const scriptMatch = html.match(/<script>([\s\S]*?)<\/script>/);
    assert.ok(scriptMatch && scriptMatch[1], "Bloco <script> deve existir em entrada.html");
    new vm.Script(scriptMatch[1], { filename: "mvp/entrada.html#script" });
  });

  console.log(`\nALL ${passed} FRONTEND EDITORIAL 3D GRAFT SMOKE TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
