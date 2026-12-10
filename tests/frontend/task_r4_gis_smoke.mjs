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
    "modules/gis-exporter.js",
    "modules/report-exporter.js",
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

  await test("computeEmpiricalPercentiles bate com rank average (mapda/metrics.py)", () => {
    const sb = createSandbox();
    // [10, 20, 20, 40] -> ranks [1, 2.5, 2.5, 4] / 4 * 100 = [25.0, 62.5, 62.5, 100.0]
    const pcts = sb.OrenAIDataParser.computeEmpiricalPercentiles([10, 20, 20, 40]);
    assert.deepEqual(Array.from(pcts), [25.0, 62.5, 62.5, 100.0]);
    assert.equal(sb.OrenAIDataParser.quartileForPercentile(99.6), "Q4");
    assert.equal(sb.OrenAIDataParser.quartileForPercentile(62.5), "Q3");
    assert.equal(sb.OrenAIDataParser.quartileForPercentile(25.0), "Q2");
    assert.equal(sb.OrenAIDataParser.quartileForPercentile(10.0), "Q1");
  });

  await test("CSV real de Crixas gera percentis Q4 e alerta para Fe/Mn zerados", () => {
    const sb = createSandbox();
    const csvText = fs.readFileSync(
      path.join(mvpDir, "demo-data", "orenai-crixas-modelo-predicoes-real.csv"),
      "utf8",
    );
    const profile = sb.OrenAIDataParser.parseCsvProfile(csvText);
    const mapped = sb.OrenAIDataParser.buildRealTargetsFromRows(profile.rows, profile.headers);
    assert.equal(mapped.ok, true);
    assert.ok(mapped.rankedTargets[0].percentile >= 98.0);
    assert.equal(mapped.rankedTargets[0].quartile, "Q4");

    const zeroedSample = mapped.rankedTargets.find((t) => t.missingChemWarning);
    assert.ok(zeroedSample, "Esperava detectar amostra com Fe/Mn zerados em Crixas");
    assert.ok(zeroedSample.dataWarnings.length >= 1);
  });

  await test("gis-exporter gera KML 2.2 valido (lon,lat,0) com escaping XML", () => {
    const sb = createSandbox();
    const kml = sb.OrenAIGisExporter.buildKmlDocument(
      [
        {
          id: "AM-001",
          region: "Rio Vermelho",
          lithology: "BIF & Xisto <Ouro>",
          score: 91.0,
          percentile: 99.6,
          quartile: "Q4",
          risk: 18,
          status: "confirmado",
          lat: -14.59179,
          lon: -49.96068,
          factors: ["has_bif_ferro", "Arqueano"],
          dataWarnings: [],
        },
      ],
      { datasetTitle: "Modelo Crixás & Teste" },
    );
    assert.ok(kml.includes('<kml xmlns="http://www.opengis.net/kml/2.2">'));
    assert.ok(kml.includes("<coordinates>-49.960680,-14.591790,0</coordinates>"));
    assert.ok(kml.includes("#hitl-confirmado"));
    assert.ok(kml.includes("BIF &amp; Xisto &lt;Ouro&gt;"));
    assert.ok(kml.includes("P99.6 (Q4)"));
  });

  await test("gis-exporter gera GeoJSON RFC 7946 offline e usa API GET /api/v1/export online", async () => {
    const requests = [];
    const mockFetch = async (url, init) => {
      requests.push({ url, init });
      return {
        ok: true,
        status: 200,
        headers: new Headers({
          "content-type": "application/geopackage+sqlite3",
          "content-disposition": 'attachment; filename="orenai_pred_xyz.gpkg"',
        }),
        blob: async () => new Blob(["SQLite format 3"], { type: "application/geopackage+sqlite3" }),
      };
    };

    const sb = createSandbox(mockFetch);
    const sampleTargets = [
      {
        id: "AM-001",
        region: "Rio Vermelho",
        lithology: "Rio Vermelho",
        score: 91.0,
        percentile: 99.6,
        quartile: "Q4",
        risk: 18,
        status: "confirmado",
        lat: -14.59179,
        lon: -49.96068,
        factors: ["has_bif_ferro"],
        dataWarnings: [],
      },
    ];

    // Online GPKG export via API
    const onlineRes = await sb.OrenAIGisExporter.exportGis({
      format: "gpkg",
      crs: "epsg4326",
      apiClient: sb.OrenAIApiClient,
      isOnline: true,
      predictionId: "pred_xyz",
      statusFilter: "confirmado",
      targets: sampleTargets,
      meta: { datasetTitle: "Crixás" },
    });
    assert.equal(onlineRes.ok, true);
    assert.equal(onlineRes.source, "api");
    assert.equal(onlineRes.fileName, "orenai_pred_xyz.gpkg");
    assert.equal(requests.length, 1);
    assert.ok(requests[0].url.includes("/api/v1/export?format=gpkg&crs=epsg4326&prediction_id=pred_xyz&status=confirmado"));
    assert.equal(requests[0].init.headers["X-API-Key"], "orenai-dev-crixas-key");

    // Offline fallback to GeoJSON
    const offlineRes = await sb.OrenAIGisExporter.exportGis({
      format: "gpkg",
      crs: "epsg4326",
      apiClient: sb.OrenAIApiClient,
      isOnline: false,
      predictionId: null,
      targets: sampleTargets,
      meta: { datasetTitle: "Crixás" },
    });
    assert.equal(offlineRes.ok, true);
    assert.equal(offlineRes.source, "local_fallback");
    assert.equal(offlineRes.actualFormat, "geojson");

    const fc = sb.OrenAIGisExporter.buildGeoJsonFeatureCollection(sampleTargets, { datasetTitle: "Crixás" });
    assert.equal(fc.type, "FeatureCollection");
    assert.deepEqual(Array.from(fc.features[0].geometry.coordinates), [-49.96068, -14.59179]);
    assert.equal(fc.features[0].properties.percentile, 99.6);
    assert.equal(fc.features[0].properties.quartile, "Q4");
  });

  await test("report-exporter inclui percentil e botao de copia rapida no preview", () => {
    const sb = createSandbox();
    const payload = sb.OrenAIReportExporter.buildReportPayload({
      allTargets: [
        {
          id: "AM-001",
          region: "Rio Vermelho",
          lithology: "Rio Vermelho",
          score: 91.0,
          percentile: 99.6,
          quartile: "Q4",
          risk: 18,
          lat: -14.59179,
          lon: -49.96068,
          status: "confirmado",
          factors: ["has_bif_ferro"],
        },
      ],
      datasetState: { name: "crixas.csv", title: "Crixás", samples: 250, variables: 18, integrity: 96 },
      apiState: { online: false },
    });

    const preview = sb.OrenAIReportExporter.renderModalPreviewHtml(payload);
    assert.ok(preview.includes("P99.6 · Q4"));
    assert.ok(preview.includes('command="--copy"'));

    const standalone = sb.OrenAIReportExporter.buildStandaloneHtmlDocument(payload);
    assert.ok(standalone.includes("<th>Percentil</th>"));
    assert.ok(standalone.includes("P99.6 · Q4"));
  });

  console.log(`\nALL ${passed} FRONTEND TASK-R4 TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
