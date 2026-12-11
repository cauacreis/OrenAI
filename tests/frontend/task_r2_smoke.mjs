import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const repoRoot = path.resolve(__dirname, "..", "..");
const mvpDir = path.join(repoRoot, "mvp");

function createMemoryStorage() {
  const map = new Map();
  return {
    getItem: (k) => (map.has(String(k)) ? map.get(String(k)) : null),
    setItem: (k, v) => map.set(String(k), String(v)),
    removeItem: (k) => map.delete(String(k)),
    clear: () => map.clear(),
  };
}

function createSandbox(fetchImpl) {
  const sandbox = {
    console,
    setTimeout,
    clearTimeout,
    URL,
    URLSearchParams,
    AbortController,
    FormData,
    Blob,
    localStorage: createMemoryStorage(),
    location: { search: "" },
    fetch: fetchImpl,
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);

  const moduleFiles = [
    "modules/ui-helpers.js",
    "modules/data-parser.js",
    "modules/api-client.js",
    "modules/hitl-store.js",
    "modules/report-exporter.js",
  ];
  for (const rel of moduleFiles) {
    const code = fs.readFileSync(path.join(mvpDir, rel), "utf8");
    vm.runInContext(code, sandbox, { filename: rel });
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

  await test("data-parser extrai litologia, Top 50 e filtros no CSV real de Crixas", () => {
    const sb = createSandbox();
    const csvPath = path.join(mvpDir, "demo-data", "orenai-crixas-modelo-predicoes-real.csv");
    const csvText = fs.readFileSync(csvPath, "utf8");
    const profile = sb.OrenAIDataParser.parseCsvProfile(csvText);
    assert.equal(profile.ok, true);
    assert.equal(profile.samples, 250);

    const mapped = sb.OrenAIDataParser.buildRealTargetsFromRows(profile.rows, profile.headers);
    assert.equal(mapped.ok, true);
    assert.equal(mapped.coordinateMode, "geographic");
    assert.equal(mapped.rankedTargets.length, 50);
    assert.equal(mapped.topTargets.length, 10);

    const lithologies = sb.OrenAIDataParser.extractUniqueLithologies(mapped.rankedTargets);
    assert.ok(lithologies.length >= 5, `Esperava >=5 litologias no Top 50, veio ${lithologies.length}`);
    assert.ok(lithologies.includes("Rio Vermelho"));

    mapped.rankedTargets[0].status = "confirmado";
    mapped.rankedTargets[1].status = "rejeitado";

    const onlyConfirmed = sb.OrenAIDataParser.filterTargets(mapped.rankedTargets, {
      minScore: 0,
      lithology: "all",
      status: "confirmado",
    });
    assert.equal(onlyConfirmed.length, 1);

    const highScoreRioVermelho = sb.OrenAIDataParser.filterTargets(mapped.rankedTargets, {
      minScore: 85,
      lithology: "Rio Vermelho",
      status: "all",
    });
    assert.ok(highScoreRioVermelho.length >= 1);
    assert.ok(highScoreRioVermelho.every((t) => t.score >= 85 && t.lithology === "Rio Vermelho"));
  });

  await test("data-parser converte PredictResponse da API preservando TreeSHAP e alertas", () => {
    const sb = createSandbox();
    const fixture = {
      prediction_id: "pred_abc123456789",
      tenant_id: "crixas-pilot",
      dataset_name: "amostras_crixas.csv",
      model_version: "orenai_mapda_goias_gold_v1",
      engine: "mapda_package_ensemble",
      intent: {
        commodity: "ouro",
        specialist_active: "subagent_ouro_orogenico",
        silo_isolated: true,
        warning: null,
      },
      sample_count: 2,
      cluster_summary: {
        top_score: 91.2,
        strong_count: 1,
        bbox: { min_lat: -14.6, max_lat: -14.5, min_lon: -50.0, max_lon: -49.9 },
      },
      targets: [
        {
          sample_id: "AM-001",
          region: "Rio Vermelho",
          latitude: -14.59179,
          longitude: -49.96068,
          score: 91.2,
          confidence: "alta",
          risk: 19,
          risk_level: "baixo",
          shap_factors: ["has_bif_ferro", "Arqueano", "Cu(lito)"],
          shap_breakdown: [
            { feature: "has_bif_ferro", contribution: 0.41 },
            { feature: "Arqueano", contribution: 0.27 },
            { feature: "dist_fault_km", contribution: -0.08 },
          ],
          data_warnings: [],
          geologist_rationale: "Alvo AM-001 ranqueado com 91.2% em domínio BIF/Greenstone.",
          status: "pendente",
        },
        {
          sample_id: "AM-002",
          region: "Serra do Cotovelo",
          latitude: -14.52,
          longitude: -49.91,
          score: 74.5,
          confidence: "media",
          risk: 52,
          risk_level: "medio",
          shap_factors: ["Greenstone", "Arqueano"],
          shap_breakdown: [{ feature: "Greenstone", contribution: 0.19 }],
          data_warnings: ["Fe e Mn zerados na amostra (possível dado ausente de laboratório)."],
          geologist_rationale: "Conferir laboratório antes de sondar.",
          status: "pendente",
        },
      ],
    };

    const mapped = sb.OrenAIDataParser.buildDatasetFromApiResponse(fixture, [
      { sample_id: "AM-001", unidade_litologica: "Formação Rio Vermelho" },
    ]);
    assert.equal(mapped.ok, true);
    assert.equal(mapped.apiMeta.predictionId, "pred_abc123456789");
    assert.equal(mapped.rankedTargets[0].lithology, "Formação Rio Vermelho");
    assert.equal(mapped.rankedTargets[0].shapBreakdown.length, 3);
    assert.equal(mapped.rankedTargets[1].missingChemWarning, true);
  });

  await test("api-client envia X-API-Key, trata /health, /predict e fallback offline", async () => {
    const calls = [];
    const mockFetch = async (url, init = {}) => {
      calls.push({ url, init });
      if (url.endsWith("/health")) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            status: "ok",
            service: "orenai-api",
            version: "1.0.0",
            model_loaded: true,
            mapda_package_available: true,
            auth_required: true,
          }),
        };
      }
      if (url.endsWith("/api/v1/predict")) {
        assert.equal(init.headers["X-API-Key"], "orenai-dev-crixas-key");
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({ prediction_id: "pred_mock01", targets: [] }),
        };
      }
      throw new TypeError("fetch failed");
    };

    const sb = createSandbox(mockFetch);
    const health = await sb.OrenAIApiClient.checkHealth();
    assert.equal(health.online, true);
    assert.equal(health.modelLoaded, true);
    assert.equal(health.mapdaPackageAvailable, true);

    const pred = await sb.OrenAIApiClient.predictJson("teste.json", [
      { sample_id: "AM-1", latitude: -14.59, longitude: -49.96 },
    ]);
    assert.equal(pred.ok, true);
    assert.equal(pred.data.prediction_id, "pred_mock01");

    const offlineSb = createSandbox(async () => {
      throw new TypeError("ECONNREFUSED");
    });
    const down = await offlineSb.OrenAIApiClient.checkHealth(300);
    assert.equal(down.online, false);

    const predDown = await offlineSb.OrenAIApiClient.predictJson("teste.json", []);
    assert.equal(predDown.ok, false);
    assert.equal(predDown.isNetworkError, true);
  });

  await test("hitl-store persiste offline em localStorage e sincroniza com API online", async () => {
    const feedbackPosts = [];
    const mockFetch = async (url, init = {}) => {
      if (url.includes("/api/v1/feedback") && init.method === "POST") {
        feedbackPosts.push(JSON.parse(init.body));
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({ id: 1, status: "confirmado" }),
        };
      }
      if (url.includes("/api/v1/feedback") && init.method === "GET") {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => [
            { id: 2, sample_id: "AM-002", status: "rejeitado", notes: "Falso positivo", created_at: "2026-12-10T15:00:00Z" },
            { id: 1, sample_id: "AM-002", status: "confirmado", notes: "Antigo", created_at: "2026-12-10T14:00:00Z" },
          ],
        };
      }
      throw new TypeError("offline");
    };

    const sb = createSandbox(mockFetch);
    const key = sb.OrenAIHitlStore.makeDatasetKey("crixas-model", "crixas.csv");

    // Offline save
    const offRes = await sb.OrenAIHitlStore.persistDecision({
      apiClient: sb.OrenAIApiClient,
      isOnline: false,
      predictionId: null,
      datasetKey: key,
      sampleId: "AM-001",
      status: "confirmado",
    });
    assert.equal(offRes.persistedTo, "local");

    // Online save
    const onRes = await sb.OrenAIHitlStore.persistDecision({
      apiClient: sb.OrenAIApiClient,
      isOnline: true,
      predictionId: "pred_123",
      datasetKey: key,
      sampleId: "AM-001",
      status: "confirmado",
    });
    assert.equal(onRes.persistedTo, "api");
    assert.equal(feedbackPosts.length, 1);
    assert.equal(feedbackPosts[0].prediction_id, "pred_123");

    // Hydrate from server picks newest (id 2 = rejeitado)
    const hyd = await sb.OrenAIHitlStore.hydrateFromServer({
      apiClient: sb.OrenAIApiClient,
      predictionId: "pred_123",
      datasetKey: key,
    });
    assert.equal(hyd.ok, true);
    assert.equal(hyd.decisions["AM-002"].status, "rejeitado");

    const list = [
      { id: "AM-001", status: "pendente" },
      { id: "AM-002", status: "pendente" },
    ];
    const applied = sb.OrenAIHitlStore.applyDecisionsToTargets(list, key);
    assert.equal(applied, 2);
    assert.equal(list[0].status, "confirmado");
    assert.equal(list[1].status, "rejeitado");
  });

  await test("report-exporter gera HTML autocontido com mapa, TreeSHAP e protecao XSS", () => {
    const sb = createSandbox();
    const payload = sb.OrenAIReportExporter.buildReportPayload({
      allTargets: [
        {
          id: "AM-001",
          region: "Rio Vermelho",
          lithology: "<script>alert(1)</script>Rio Vermelho",
          score: 91.2,
          risk: 18,
          lat: -14.59179,
          lon: -49.96068,
          status: "confirmado",
          factors: ["has_bif_ferro", "Arqueano"],
          shapBreakdown: [
            { feature: "has_bif_ferro", contribution: 0.41 },
            { feature: "dist_fault_km", contribution: -0.12 },
          ],
          geologistRationale: "Alvo validado em campo.",
        },
      ],
      datasetState: {
        name: "crixas.csv",
        title: "Modelo Crixás (MAPDA)",
        samples: 250,
        variables: 18,
        integrity: 96,
      },
      apiState: {
        online: true,
        predictionId: "pred_999",
        engine: "mapda_package_ensemble",
        modelVersion: "orenai_mapda_goias_gold_v1",
      },
      mapImageDataUrl: "data:image/png;base64,iVBORw0KGgo=",
      mapCaption: "Superfície 2D · Crixás",
    });

    const html = sb.OrenAIReportExporter.buildStandaloneHtmlDocument(payload);
    assert.ok(html.includes("@page { size: A4;"));
    assert.ok(html.includes("data:image/png;base64,iVBORw0KGgo="));
    assert.ok(html.includes("+0.410"));
    assert.ok(html.includes("-0.120"));
    assert.ok(!html.includes("<script>alert(1)</script>"), "XSS deve ser escapado!");
    assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));

    const modalHtml = sb.OrenAIReportExporter.renderModalPreviewHtml(payload);
    assert.ok(modalHtml.includes("Motor Conectado"));
    assert.ok(modalHtml.includes("pred_999"));
  });

  console.log(`\nALL ${passed} FRONTEND TASK-R2 TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
