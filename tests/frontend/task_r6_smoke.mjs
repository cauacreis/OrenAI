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
    "modules/api-client.js",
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

  const fakeHash = "a".repeat(64);

  await test("api-client cria laudo SHA-256 (POST /api/v1/reports/{id}) e verifica integridade", async () => {
    const calls = [];
    const mockFetch = async (url, init = {}) => {
      calls.push({ url, init });
      if (url.endsWith("/api/v1/reports/pred_999") && init.method === "POST") {
        assert.equal(init.headers["X-API-Key"], "orenai-dev-crixas-key");
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            report_id: "rep_abc123",
            prediction_id: "pred_999",
            tenant_id: "crixas-pilot",
            project_name: "crixas_2026",
            sha256_hash: fakeHash,
            generated_by: "geo_rafael",
            created_at: "2026-12-11T16:20:00Z",
          }),
        };
      }
      if (url.endsWith("/api/v1/reports/rep_abc123/verify") && init.method === "GET") {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({
            report_id: "rep_abc123",
            prediction_id: "pred_999",
            tenant_id: "crixas-pilot",
            valid: true,
            sha256_hash: fakeHash,
            expected_hash: fakeHash,
          }),
        };
      }
      throw new TypeError("offline");
    };

    const sb = createSandbox(mockFetch);
    const created = await sb.OrenAIApiClient.createImmutableReport("pred_999");
    assert.equal(created.ok, true);
    assert.equal(created.data.report_id, "rep_abc123");
    assert.equal(created.data.sha256_hash, fakeHash);

    const verified = await sb.OrenAIApiClient.verifyImmutableReport("rep_abc123");
    assert.equal(verified.ok, true);
    assert.equal(verified.data.valid, true);

    const offlineSb = createSandbox(async () => {
      throw new TypeError("ECONNREFUSED");
    });
    const offRes = await offlineSb.OrenAIApiClient.createImmutableReport("pred_999");
    assert.equal(offRes.ok, false);
    assert.equal(offRes.isNetworkError, true);
  });

  await test("report-exporter inclui selo SHA-256 verificado no modal, HTML/PDF e TXT com protecao XSS", () => {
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
      apiState: { online: true, predictionId: "pred_999", engine: "mapda_joblib_ensemble", modelVersion: "v1" },
      auditReport: {
        report_id: "rep_abc123",
        prediction_id: "pred_999",
        project_name: "<script>alert(1)</script>crixas",
        sha256_hash: fakeHash,
        generated_by: "geo_rafael",
        created_at: "2026-12-11T16:20:00Z",
      },
      auditVerified: true,
    });

    const modal = sb.OrenAIReportExporter.renderModalPreviewHtml(payload);
    assert.ok(modal.includes("Selo de Integridade SHA-256"));
    assert.ok(modal.includes("rep_abc123"));
    assert.ok(modal.includes(fakeHash));
    assert.ok(modal.includes("Integridade verificada"));
    assert.ok(modal.includes('commandfor="reportSha256Code"'));
    assert.ok(modal.includes('id="verifyReportHashButton"'));

    const html = sb.OrenAIReportExporter.buildStandaloneHtmlDocument(payload);
    assert.ok(html.includes(fakeHash));
    assert.ok(html.includes("rep_abc123"));
    assert.ok(!html.includes("<script>alert(1)</script>"), "XSS deve ser escapado");
    assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));

    const txt = sb.OrenAIReportExporter.buildPlainTextReport(payload);
    assert.ok(txt.includes("Laudo Imutável ID: rep_abc123"));
    assert.ok(txt.includes(`SHA-256: ${fakeHash}`));
  });

  await test("report-exporter exibe fallback explicativo quando gerado em Modo Offline", () => {
    const sb = createSandbox();
    const payload = sb.OrenAIReportExporter.buildReportPayload({
      allTargets: [{ id: "AM-001", region: "Crixás", score: 85, status: "pendente", factors: ["Au"] }],
      datasetState: { name: "crixas.csv", title: "Crixás", samples: 50, variables: 10, integrity: 92 },
      apiState: { online: false },
    });

    assert.equal(payload.audit.mode, "offline");
    const modal = sb.OrenAIReportExporter.renderModalPreviewHtml(payload);
    assert.ok(modal.includes("Modo Offline — Sem Selo SHA-256 do Servidor"));
    assert.ok(!modal.includes("undefined"));

    const html = sb.OrenAIReportExporter.buildStandaloneHtmlDocument(payload);
    assert.ok(html.includes("Modo Offline — Sem Selo SHA-256 do Servidor"));

    const txt = sb.OrenAIReportExporter.buildPlainTextReport(payload);
    assert.ok(txt.includes("Modo Offline"));
  });

  await test("styles.css inclui regras mobile <= 720px para legenda, filtros, Pitch HUD e selo SHA-256", () => {
    const css = fs.readFileSync(path.join(mvpDir, "styles.css"), "utf8");
    assert.ok(css.includes("@media (max-width: 720px)"));
    assert.ok(css.includes(".map-legend-widget"));
    assert.ok(css.includes(".table-filters"));
    assert.ok(css.includes(".pitch-hud"));
    assert.ok(css.includes(".report-audit-seal"));
    assert.ok(css.includes(".audit-hash-code"));
    assert.ok(css.includes("100dvh"));
  });

  console.log(`\nALL ${passed} FRONTEND TASK-R6 TESTS PASSED.`);
}

runTests().catch((error) => {
  console.error("TEST FAILED:", error);
  process.exit(1);
});
