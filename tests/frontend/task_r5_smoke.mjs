import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, "..", "..");
const mvpDir = path.join(repoRoot, "mvp");

function createSandbox(fetchImpl) {
  const storage = new Map();
  const sandbox = {
    console,
    setTimeout,
    clearTimeout,
    URL,
    URLSearchParams,
    AbortController,
    FormData,
    Blob,
    Headers,
    localStorage: {
      getItem: (k) => (storage.has(String(k)) ? storage.get(String(k)) : null),
      setItem: (k, v) => storage.set(String(k), String(v)),
      removeItem: (k) => storage.delete(String(k)),
    },
    location: { search: "" },
    fetch: fetchImpl,
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);

  for (const rel of [
    "modules/ui-helpers.js",
    "modules/data-parser.js",
    "modules/api-client.js",
  ]) {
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

  await test("presets SGB Ipora Oeste e Pontalina/Bambui estao em mvp/demo-data com coordenadas de Goias", () => {
    const sb = createSandbox();
    const expected = [
      { file: "ipora_oeste_ready.csv", rows: 112 },
      { file: "pontalina_bateia_ready.csv", rows: 282 },
    ];

    for (const spec of expected) {
      const csvPath = path.join(mvpDir, "demo-data", spec.file);
      assert.ok(fs.existsSync(csvPath), `Preset ausente em mvp/demo-data: ${spec.file}`);
      const profile = sb.OrenAIDataParser.parseCsvProfile(fs.readFileSync(csvPath, "utf8"));
      assert.equal(profile.ok, true);
      assert.equal(profile.samples, spec.rows);

      const mapped = sb.OrenAIDataParser.buildRealTargetsFromRows(profile.rows, profile.headers);
      assert.equal(mapped.ok, true);
      assert.equal(mapped.coordinateMode, "geographic");
      assert.ok(mapped.geoBounds.minLat >= -19.6 && mapped.geoBounds.maxLat <= -12.3);
      assert.ok(mapped.geoBounds.minLon >= -53.3 && mapped.geoBounds.maxLon <= -45.8);
      assert.ok(
        mapped.rankedTargets.every((t) => ["ALTA", "MEDIA", "BAIXA"].includes(t.uncertaintyLevel)),
        `uncertaintyLevel invalido em ${spec.file}`,
      );
    }
  });

  await test("data-parser normaliza e filtra alvos por faixa de incerteza", () => {
    const sb = createSandbox();
    assert.equal(sb.OrenAIDataParser.normalizeUncertaintyLevel("média"), "MEDIA");
    assert.equal(sb.OrenAIDataParser.normalizeUncertaintyLevel("alta"), "ALTA");
    assert.equal(sb.OrenAIDataParser.normalizeUncertaintyLevel("baixa"), "BAIXA");

    const sampleList = [
      { id: "A-1", score: 90, lithology: "Xisto", status: "confirmado", uncertaintyLevel: "BAIXA" },
      { id: "A-2", score: 82, lithology: "Xisto", status: "pendente", uncertaintyLevel: "MÉDIA" },
      { id: "A-3", score: 78, lithology: "BIF", status: "rejeitado", uncertaintyLevel: "ALTA" },
    ];

    const onlyHigh = sb.OrenAIDataParser.filterTargets(sampleList, { uncertainty: "ALTA" });
    assert.deepEqual(onlyHigh.map((t) => t.id), ["A-3"]);

    const onlyMedium = sb.OrenAIDataParser.filterTargets(sampleList, { uncertainty: "MEDIA" });
    assert.deepEqual(onlyMedium.map((t) => t.id), ["A-2"]);

    const combined = sb.OrenAIDataParser.filterTargets(sampleList, {
      minScore: 80,
      lithology: "Xisto",
      uncertainty: "BAIXA",
      status: "confirmado",
    });
    assert.deepEqual(combined.map((t) => t.id), ["A-1"]);
  });

  await test("api-client envia POST /api/v1/retrain, GET /api/v1/retrain/history e trata erros/offline", async () => {
    const calls = [];
    const mockFetch = async (url, init = {}) => {
      calls.push({ url, init });
      if (url.endsWith("/api/v1/retrain")) {
        const body = JSON.parse(init.body);
        assert.equal(init.headers["X-API-Key"], "orenai-dev-crixas-key");
        assert.equal(body.commodity, "ouro");
        assert.equal(body.project_name, "sgb_ipora_oeste");
        assert.equal(body.top_k, 20);
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            calibration_id: "cal_123456",
            tenant_id: "crixas-pilot",
            project_name: "sgb_ipora_oeste",
            commodity: "ouro",
            weights: [0.45, 0.35, 0.2],
            recall_at_top20_before: 0.75,
            recall_at_top20_after: 0.85,
            n_feedback_samples: 4,
            weights_checksum: "abcdef1234567890",
            triggered_by: "geo_rafael",
            created_at: "2026-12-11T16:10:00Z",
          }),
        };
      }
      if (url.endsWith("/api/v1/retrain/history")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => [{ calibration_id: "cal_123456" }],
        };
      }
      throw new TypeError("offline");
    };

    const sb = createSandbox(mockFetch);
    const retrainRes = await sb.OrenAIApiClient.retrain({
      commodity: "ouro",
      projectName: "sgb_ipora_oeste",
      topK: 20,
    });
    assert.equal(retrainRes.ok, true);
    assert.equal(retrainRes.data.calibration_id, "cal_123456");
    assert.equal(retrainRes.data.n_feedback_samples, 4);

    const histRes = await sb.OrenAIApiClient.getRetrainHistory();
    assert.equal(histRes.ok, true);
    assert.equal(histRes.data.length, 1);

    const rn003Sb = createSandbox(async () => ({
      ok: false,
      status: 422,
      headers: new Headers({ "content-type": "application/json" }),
      json: async () => ({ detail: "Violação RN-003: commodity isolada." }),
    }));
    const rn003Res = await rn003Sb.OrenAIApiClient.retrain({ commodity: "cobre" });
    assert.equal(rn003Res.ok, false);
    assert.equal(rn003Res.status, 422);
    assert.equal(rn003Res.isNetworkError, false);

    const offlineSb = createSandbox(async () => {
      throw new TypeError("ECONNREFUSED");
    });
    const offRes = await offlineSb.OrenAIApiClient.retrain({ commodity: "ouro" });
    assert.equal(offRes.ok, false);
    assert.equal(offRes.isNetworkError, true);
  });

  await test("index.html e app.js expoem coluna Incerteza, filtros, presets SGB e botao Recalibrar", () => {
    const html = fs.readFileSync(path.join(mvpDir, "index.html"), "utf8");
    const appJs = fs.readFileSync(path.join(mvpDir, "app.js"), "utf8");

    assert.ok(html.includes("<th>Incerteza</th>"));
    assert.ok(html.includes('id="sgbRegionSelect"'));
    assert.ok(html.includes('value="ipora-oeste"'));
    assert.ok(html.includes('value="pontalina-bateia"'));
    assert.ok(html.includes('id="retrainHitlButton"'));
    assert.ok(html.includes('id="retrainStatusBanner"'));
    assert.ok(html.includes('data-filter-uncertainty="ALTA"'));
    assert.ok(html.includes('data-filter-uncertainty="MEDIA"'));
    assert.ok(html.includes('data-filter-uncertainty="BAIXA"'));

    assert.ok(appJs.includes('colspan="8"'));
    assert.ok(appJs.includes("uncertainty-badge"));
    assert.ok(appJs.includes("handleRetrainWithHitl"));
  });

  console.log(`\nALL ${passed} FRONTEND TASK-R5 TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
