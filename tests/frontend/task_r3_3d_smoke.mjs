import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, "..", "..");
const mvpDir = path.join(repoRoot, "mvp");

function createSandbox() {
  const sandbox = {
    console,
    setTimeout,
    clearTimeout,
    URL,
    URLSearchParams,
    localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    location: { search: "" },
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);

  for (const rel of ["modules/ui-helpers.js", "modules/data-parser.js"]) {
    vm.runInContext(fs.readFileSync(path.join(mvpDir, rel), "utf8"), sandbox, { filename: rel });
  }
  return sandbox;
}

async function runTests() {
  let passed = 0;
  async function test(name, fn) {
    await fn();
    passed += 1;
    console.log(`PASS: ${name}`);
  }

  await test("computeUncertaintyMetrics aceita valor da API (0..1 e 0..100) e calcula fallback offline", () => {
    const sb = createSandbox();
    const fromApiUnit = sb.OrenAIDataParser.computeUncertaintyMetrics({
      score: 90,
      risk: 20,
      missingChemWarning: false,
      rawUncertainty: 0.72,
    });
    assert.equal(fromApiUnit.uncertainty, 0.72);
    assert.equal(fromApiUnit.uncertaintyPct, 72);
    assert.equal(fromApiUnit.uncertaintyLevel, "ALTA");

    const fromApiPct = sb.OrenAIDataParser.computeUncertaintyMetrics({
      score: 90,
      risk: 20,
      missingChemWarning: false,
      rawUncertainty: 41,
    });
    assert.equal(fromApiPct.uncertaintyPct, 41);
    assert.equal(fromApiPct.uncertaintyLevel, "MEDIA");

    const clean = sb.OrenAIDataParser.computeUncertaintyMetrics({
      score: 91,
      risk: 18,
      missingChemWarning: false,
    });
    const zeroed = sb.OrenAIDataParser.computeUncertaintyMetrics({
      score: 91,
      risk: 18,
      missingChemWarning: true,
    });
    assert.ok(zeroed.uncertaintyPct > clean.uncertaintyPct + 15, "Dado zerado deve elevar incerteza");
  });

  await test("CSV real de Crixas popula uncertaintyPct em targets, hotspots e meshPoints", () => {
    const sb = createSandbox();
    const csvText = fs.readFileSync(
      path.join(mvpDir, "demo-data", "orenai-crixas-modelo-predicoes-real.csv"),
      "utf8",
    );
    const profile = sb.OrenAIDataParser.parseCsvProfile(csvText);
    const mapped = sb.OrenAIDataParser.buildRealTargetsFromRows(profile.rows, profile.headers);
    assert.equal(mapped.ok, true);
    assert.ok(mapped.rankedTargets.every((t) => Number.isFinite(t.uncertaintyPct)));
    assert.ok(mapped.topHotspots.every((h) => Number.isFinite(h.uncertaintyPct)));
    assert.ok(mapped.meshPoints.every((m) => Number.isFinite(m.uncertaintyPct)));
  });

  await test("subsurface-three.js expoe Cross-Section, Satelite 3D, clipping e camada Incerteza", () => {
    const code = fs.readFileSync(path.join(mvpDir, "subsurface-three.js"), "utf8");
    assert.ok(code.includes("localClippingEnabled = true"));
    assert.ok(code.includes("setCrossSection("));
    assert.ok(code.includes("setSatelliteEnabled("));
    assert.ok(code.includes("uncertainty:"));
    assert.ok(code.includes("World_Imagery/MapServer/tile"));
    assert.ok(code.includes("captureImage()"));
  });

  await test("index.html contem controles de Cross-Section, Satelite 3D, Incerteza, Aviso e Modo Apresentacao", () => {
    const html = fs.readFileSync(path.join(mvpDir, "index.html"), "utf8");
    for (const token of [
      'data-layer="uncertainty"',
      'id="subsurfaceControlsBar"',
      'id="toggle3dSatelliteBtn"',
      'id="toggleCrossSectionBtn"',
      'id="crossSectionSlider"',
      'id="subsurfaceDisclaimer"',
      'id="pitchModeButton"',
      'id="pitchHud"',
      'id="exitPitchModeButton"',
    ]) {
      assert.ok(html.includes(token), `Elemento obrigatorio ausente em index.html: ${token}`);
    }
  });

  console.log(`\nALL ${passed} FRONTEND TASK-R3 TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
