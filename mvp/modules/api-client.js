(function initOrenAIApiClient(globalScope) {
  "use strict";

  const DEFAULT_BASE_URL = "http://localhost:8000";
  const DEFAULT_API_KEY = "orenai-dev-crixas-key";
  const DEFAULT_INTENT = "Exploração de ouro orogênico em Crixás";
  const STORAGE_BASE_URL_KEY = "orenai.apiBaseUrl";
  const STORAGE_API_KEY = "orenai.apiKey";

  function safeStorageGet(key) {
    try {
      return globalScope.localStorage ? globalScope.localStorage.getItem(key) : null;
    } catch (_) {
      return null;
    }
  }

  function safeStorageSet(key, value) {
    try {
      if (!globalScope.localStorage) return;
      if (value === null || value === undefined || value === "") {
        globalScope.localStorage.removeItem(key);
      } else {
        globalScope.localStorage.setItem(key, String(value));
      }
    } catch (_) {
      // Ignore storage errors in restricted contexts.
    }
  }

  function readQueryParam(name) {
    try {
      const search = globalScope.location && globalScope.location.search;
      if (!search) return null;
      const params = new URLSearchParams(search);
      const val = params.get(name);
      return val && val.trim() ? val.trim() : null;
    } catch (_) {
      return null;
    }
  }

  function normalizeBaseUrl(rawUrl) {
    const clean = String(rawUrl || DEFAULT_BASE_URL).trim().replace(/\/+$/, "");
    return clean || DEFAULT_BASE_URL;
  }

  function getConfig() {
    const baseUrl = normalizeBaseUrl(
      readQueryParam("api") || safeStorageGet(STORAGE_BASE_URL_KEY) || DEFAULT_BASE_URL,
    );
    const apiKey =
      readQueryParam("apiKey") || safeStorageGet(STORAGE_API_KEY) || DEFAULT_API_KEY;
    return { baseUrl, apiKey };
  }

  function setConfig({ baseUrl, apiKey } = {}) {
    if (baseUrl !== undefined) {
      safeStorageSet(STORAGE_BASE_URL_KEY, baseUrl ? normalizeBaseUrl(baseUrl) : "");
    }
    if (apiKey !== undefined) {
      safeStorageSet(STORAGE_API_KEY, apiKey ? String(apiKey).trim() : "");
    }
    return getConfig();
  }

  async function requestJson(path, options = {}, timeoutMs = 15000) {
    const fetchFn = globalScope.fetch;
    if (typeof fetchFn !== "function") {
      return {
        ok: false,
        isNetworkError: true,
        status: 0,
        detail: "Fetch API indisponível neste ambiente.",
      };
    }

    const { baseUrl, apiKey } = getConfig();
    const url = `${baseUrl}${path}`;
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller
      ? globalScope.setTimeout(() => controller.abort(), timeoutMs)
      : null;

    const headers = Object.assign({}, options.headers || {});
    if (options.requireAuth !== false && apiKey) {
      headers["X-API-Key"] = apiKey;
    }

    try {
      const response = await fetchFn(url, {
        method: options.method || "GET",
        headers,
        body: options.body,
        signal: controller ? controller.signal : undefined,
      });

      const contentType = (response.headers && response.headers.get("content-type")) || "";
      let payload = null;
      if (contentType.includes("application/json")) {
        try {
          payload = await response.json();
        } catch (_) {
          payload = null;
        }
      } else {
        try {
          const text = await response.text();
          payload = text ? { detail: text } : null;
        } catch (_) {
          payload = null;
        }
      }

      if (!response.ok) {
        const detail =
          (payload && (payload.detail || payload.message)) ||
          `Erro HTTP ${response.status} ao comunicar com a API OrenAI.`;
        return {
          ok: false,
          isNetworkError: response.status >= 502 && response.status <= 504,
          status: response.status,
          detail: typeof detail === "string" ? detail : JSON.stringify(detail),
          data: payload,
        };
      }

      return {
        ok: true,
        isNetworkError: false,
        status: response.status,
        data: payload,
      };
    } catch (error) {
      const isAbort = error && error.name === "AbortError";
      return {
        ok: false,
        isNetworkError: true,
        status: 0,
        detail: isAbort
          ? `Tempo esgotado ao conectar em ${baseUrl}.`
          : `API local indisponível em ${baseUrl}.`,
      };
    } finally {
      if (timer !== null) {
        globalScope.clearTimeout(timer);
      }
    }
  }

  async function checkHealth(timeoutMs = 1800) {
    const { baseUrl } = getConfig();
    const res = await requestJson("/health", { method: "GET", requireAuth: false }, timeoutMs);
    if (!res.ok || !res.data || res.data.status !== "ok") {
      return {
        ok: false,
        online: false,
        baseUrl,
        modelLoaded: false,
        mapdaPackageAvailable: false,
        authRequired: true,
        version: null,
        detail: res.detail || "API indisponível.",
      };
    }

    return {
      ok: true,
      online: true,
      baseUrl,
      service: res.data.service || "orenai-api",
      version: res.data.version || "1.0.0",
      modelLoaded: Boolean(res.data.model_loaded),
      mapdaPackageAvailable: Boolean(res.data.mapda_package_available),
      authRequired: Boolean(res.data.auth_required),
      detail: null,
    };
  }

  async function predictCsv(fileOrBlob, fileName, options = {}) {
    if (typeof FormData !== "function") {
      return {
        ok: false,
        isNetworkError: true,
        status: 0,
        detail: "FormData indisponível neste navegador.",
      };
    }

    const formData = new FormData();
    const resolvedName = String(fileName || (fileOrBlob && fileOrBlob.name) || "amostras.csv");
    formData.append("file", fileOrBlob, resolvedName);
    formData.append("dataset_name", resolvedName);
    if (options.projectName && String(options.projectName).trim()) {
      formData.append("project_name", String(options.projectName).trim().slice(0, 120));
    }
    formData.append("intent", options.intent || DEFAULT_INTENT);

    return requestJson(
      "/api/v1/predict",
      {
        method: "POST",
        body: formData,
        requireAuth: true,
      },
      options.timeoutMs || 25000,
    );
  }

  async function predictJson(datasetName, samples, options = {}) {
    const payload = {
      dataset_name: String(datasetName || "amostras.json"),
      intent: options.intent || DEFAULT_INTENT,
      samples: Array.isArray(samples) ? samples : [],
    };
    if (options.projectName && String(options.projectName).trim()) {
      payload.project_name = String(options.projectName).trim().slice(0, 120);
    }
    return requestJson(
      "/api/v1/predict",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        requireAuth: true,
      },
      options.timeoutMs || 25000,
    );
  }

  async function submitFeedback({
    predictionId,
    sampleId,
    status,
    notes = "",
    geologistId = "geo_rafael",
  }) {
    return requestJson(
      "/api/v1/feedback",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prediction_id: String(predictionId || ""),
          sample_id: String(sampleId || ""),
          status,
          notes: String(notes || ""),
          geologist_id: String(geologistId || "geo_rafael"),
        }),
        requireAuth: true,
      },
      8000,
    );
  }

  async function listFeedback(predictionId) {
    const query = predictionId ? `?prediction_id=${encodeURIComponent(predictionId)}` : "";
    return requestJson(`/api/v1/feedback${query}`, { method: "GET", requireAuth: true }, 8000);
  }

  async function createImmutableReport(predictionId) {
    if (!predictionId) {
      return { ok: false, isNetworkError: false, status: 400, detail: "prediction_id ausente." };
    }
    return requestJson(
      `/api/v1/reports/${encodeURIComponent(String(predictionId))}`,
      { method: "POST", requireAuth: true },
      15000,
    );
  }

  async function getImmutableReport(reportId) {
    if (!reportId) {
      return { ok: false, isNetworkError: false, status: 400, detail: "report_id ausente." };
    }
    return requestJson(
      `/api/v1/reports/${encodeURIComponent(String(reportId))}`,
      { method: "GET", requireAuth: true },
      10000,
    );
  }

  async function verifyImmutableReport(reportId) {
    if (!reportId) {
      return { ok: false, isNetworkError: false, status: 400, detail: "report_id ausente." };
    }
    return requestJson(
      `/api/v1/reports/${encodeURIComponent(String(reportId))}/verify`,
      { method: "GET", requireAuth: true },
      10000,
    );
  }

  async function retrain({ commodity = "ouro", projectName = null, topK = 20 } = {}) {
    const body = {
      commodity: String(commodity || "ouro").trim().toLowerCase(),
      top_k: Number.isFinite(Number(topK)) ? Math.max(1, Math.min(200, Math.round(Number(topK)))) : 20,
    };
    if (projectName && String(projectName).trim()) {
      body.project_name = String(projectName).trim().slice(0, 120);
    }
    return requestJson(
      "/api/v1/retrain",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        requireAuth: true,
      },
      25000,
    );
  }

  async function getRetrainHistory() {
    return requestJson("/api/v1/retrain/history", { method: "GET", requireAuth: true }, 8000);
  }

  async function exportGis({ format = "geojson", crs = "epsg4326", predictionId = null, status = null } = {}) {
    const fetchFn = globalScope.fetch;
    if (typeof fetchFn !== "function") {
      return {
        ok: false,
        isNetworkError: true,
        status: 0,
        detail: "Fetch API indisponível neste ambiente.",
      };
    }

    const { baseUrl, apiKey } = getConfig();
    const params = new URLSearchParams();
    params.set("format", format);
    params.set("crs", crs);
    if (predictionId) params.set("prediction_id", predictionId);
    if (status) params.set("status", status);

    const url = `${baseUrl}/api/v1/export?${params.toString()}`;
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer = controller ? globalScope.setTimeout(() => controller.abort(), 15000) : null;
    const headers = {};
    if (apiKey) headers["X-API-Key"] = apiKey;

    try {
      const response = await fetchFn(url, {
        method: "GET",
        headers,
        signal: controller ? controller.signal : undefined,
      });

      if (!response.ok) {
        let detail = `Erro HTTP ${response.status} ao exportar GIS.`;
        try {
          const payload = await response.json();
          if (payload && payload.detail) detail = String(payload.detail);
        } catch (_) {
          // Ignore non-JSON error body.
        }
        return {
          ok: false,
          isNetworkError: response.status >= 502 && response.status <= 504,
          status: response.status,
          detail,
        };
      }

      const blob = await response.blob();
      const disposition = (response.headers && response.headers.get("content-disposition")) || "";
      const match = disposition.match(/filename="?([^";]+)"?/i);
      const fileName = match ? match[1] : null;
      return {
        ok: true,
        isNetworkError: false,
        status: response.status,
        blob,
        fileName,
        contentType: (response.headers && response.headers.get("content-type")) || "",
      };
    } catch (error) {
      const isAbort = error && error.name === "AbortError";
      return {
        ok: false,
        isNetworkError: true,
        status: 0,
        detail: isAbort
          ? `Tempo esgotado ao exportar GIS em ${baseUrl}.`
          : `API local indisponível em ${baseUrl}.`,
      };
    } finally {
      if (timer !== null) globalScope.clearTimeout(timer);
    }
  }

  globalScope.OrenAIApiClient = {
    DEFAULT_BASE_URL,
    DEFAULT_API_KEY,
    DEFAULT_INTENT,
    getConfig,
    setConfig,
    checkHealth,
    predictCsv,
    predictJson,
    submitFeedback,
    listFeedback,
    createImmutableReport,
    getImmutableReport,
    verifyImmutableReport,
    retrain,
    getRetrainHistory,
    exportGis,
  };
})(typeof window !== "undefined" ? window : globalThis);
