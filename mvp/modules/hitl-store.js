(function initOrenAIHitlStore(globalScope) {
  "use strict";

  const STORAGE_KEY = "orenai.hitl.v1";
  const VALID_STATUSES = new Set(["confirmado", "rejeitado", "pendente"]);

  function readStore() {
    try {
      if (!globalScope.localStorage) return {};
      const raw = globalScope.localStorage.getItem(STORAGE_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw);
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function writeStore(store) {
    try {
      if (!globalScope.localStorage) return;
      globalScope.localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    } catch (_) {
      // Ignore quota/privacy-mode errors gracefully.
    }
  }

  function makeDatasetKey(presetKey, datasetName) {
    if (presetKey && presetKey !== "custom") {
      return `preset:${String(presetKey).trim().toLowerCase()}`;
    }
    return `file:${String(datasetName || "default").trim().toLowerCase()}`;
  }

  function loadLocalDecisions(datasetKey) {
    const store = readStore();
    const bucket = store[datasetKey];
    return bucket && typeof bucket === "object" ? Object.assign({}, bucket) : {};
  }

  function saveLocalDecision(datasetKey, sampleId, decision) {
    if (!datasetKey || !sampleId) return null;
    const status = VALID_STATUSES.has(decision.status) ? decision.status : "pendente";
    const store = readStore();
    if (!store[datasetKey] || typeof store[datasetKey] !== "object") {
      store[datasetKey] = {};
    }
    const entry = {
      status,
      notes: String(decision.notes || ""),
      synced: Boolean(decision.synced),
      predictionId: decision.predictionId || null,
      updatedAt: decision.updatedAt || new Date().toISOString(),
    };
    store[datasetKey][String(sampleId)] = entry;
    writeStore(store);
    return entry;
  }

  function clearLocalDecisions(datasetKey) {
    if (!datasetKey) return;
    const store = readStore();
    if (store[datasetKey]) {
      delete store[datasetKey];
      writeStore(store);
    }
  }

  function applyDecisionsToTargets(targetList, datasetKey) {
    if (!Array.isArray(targetList) || !datasetKey) return 0;
    const decisions = loadLocalDecisions(datasetKey);
    let applied = 0;
    targetList.forEach((target) => {
      const saved = decisions[String(target.id)];
      if (saved && VALID_STATUSES.has(saved.status)) {
        target.status = saved.status;
        if (saved.notes) target.hitlNotes = saved.notes;
        applied += 1;
      }
    });
    return applied;
  }

  async function persistDecision({
    apiClient,
    isOnline,
    predictionId,
    datasetKey,
    sampleId,
    status,
    notes = "",
    geologistId = "geo_rafael",
  }) {
    const safeStatus = VALID_STATUSES.has(status) ? status : "pendente";
    saveLocalDecision(datasetKey, sampleId, {
      status: safeStatus,
      notes,
      synced: false,
      predictionId: predictionId || null,
    });

    if (isOnline && predictionId && apiClient && typeof apiClient.submitFeedback === "function") {
      const res = await apiClient.submitFeedback({
        predictionId,
        sampleId,
        status: safeStatus,
        notes,
        geologistId,
      });

      if (res.ok) {
        saveLocalDecision(datasetKey, sampleId, {
          status: safeStatus,
          notes,
          synced: true,
          predictionId,
        });
        return {
          ok: true,
          persistedTo: "api",
          networkFallback: false,
          feedback: res.data,
        };
      }

      return {
        ok: Boolean(res.isNetworkError),
        persistedTo: "local",
        networkFallback: Boolean(res.isNetworkError),
        status: res.status,
        detail: res.detail,
      };
    }

    return {
      ok: true,
      persistedTo: "local",
      networkFallback: false,
    };
  }

  async function hydrateFromServer({ apiClient, predictionId, datasetKey }) {
    if (!apiClient || !predictionId || typeof apiClient.listFeedback !== "function") {
      return { ok: false, decisions: {} };
    }

    const res = await apiClient.listFeedback(predictionId);
    if (!res.ok || !Array.isArray(res.data)) {
      return { ok: false, decisions: {}, detail: res.detail };
    }

    // Backend returns entries ordered by id DESC (newest first).
    const latestBySample = {};
    res.data.forEach((item) => {
      const sid = String(item.sample_id || "");
      if (!sid || latestBySample[sid]) return;
      if (!VALID_STATUSES.has(item.status)) return;
      latestBySample[sid] = {
        status: item.status,
        notes: item.notes || "",
        synced: true,
        predictionId,
        updatedAt: item.created_at || new Date().toISOString(),
      };
      if (datasetKey) {
        saveLocalDecision(datasetKey, sid, latestBySample[sid]);
      }
    });

    return { ok: true, decisions: latestBySample };
  }

  globalScope.OrenAIHitlStore = {
    STORAGE_KEY,
    makeDatasetKey,
    loadLocalDecisions,
    saveLocalDecision,
    clearLocalDecisions,
    applyDecisionsToTargets,
    persistDecision,
    hydrateFromServer,
  };
})(typeof window !== "undefined" ? window : globalThis);
