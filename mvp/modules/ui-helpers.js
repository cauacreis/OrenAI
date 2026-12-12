(function initOrenAIHelpers(globalScope) {
  "use strict";

  const HTML_ESCAPE_MAP = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value).replace(/[&<>"']/g, (char) => HTML_ESCAPE_MAP[char]);
  }

  function toRadians(degrees) {
    return (degrees * Math.PI) / 180;
  }

  function haversineKm(lat1, lon1, lat2, lon2) {
    if (
      !Number.isFinite(lat1) ||
      !Number.isFinite(lon1) ||
      !Number.isFinite(lat2) ||
      !Number.isFinite(lon2)
    ) {
      return 0;
    }
    const earthRadiusKm = 6371;
    const dLat = toRadians(lat2 - lat1);
    const dLon = toRadians(lon2 - lon1);
    const a =
      Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(toRadians(lat1)) *
        Math.cos(toRadians(lat2)) *
        Math.sin(dLon / 2) *
        Math.sin(dLon / 2);
    const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    return earthRadiusKm * c;
  }

  function computeScaleBar(totalWidthKm, mapWidthPx) {
    if (!Number.isFinite(totalWidthKm) || totalWidthKm <= 0 || !Number.isFinite(mapWidthPx) || mapWidthPx <= 0) {
      return null;
    }
    const kmPerPx = totalWidthKm / mapWidthPx;
    const targetPx = Math.min(132, Math.max(68, mapWidthPx * 0.16));
    const rawKm = kmPerPx * targetPx;
    const steps = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 500];
    let chosenKm = steps[steps.length - 1];
    for (const step of steps) {
      if (step >= rawKm * 0.72) {
        chosenKm = step;
        break;
      }
    }
    const barPx = Math.max(44, Math.min(168, Math.round(chosenKm / kmPerPx)));
    const label = chosenKm < 1 ? `${Math.round(chosenKm * 1000)} m` : `${chosenKm} km`;
    return { km: chosenKm, barPx, label };
  }

  function formatCoord(value, decimals = 4) {
    if (!Number.isFinite(value)) return "—";
    return value.toFixed(decimals);
  }

  const GEOLOGICAL_FACTOR_LABELS = {
    has_bif_ferro: "BIF / Formação Ferrífera",
    has_metavulc_greenstone: "Metavulcânica (Greenstone)",
    has_xisto: "Xisto / Metassedimento",
    has_maf_ultramaf: "Máfica / Ultramáfica",
    has_granito_gnaisse: "Granito-Gnaisse",
    dist_fault_km: "Proximidade de Falha",
    dist_falha_km: "Proximidade de Falha",
    dist_shear_km: "Zona de Cisalhamento",
    dist_greenstone_km: "Contato Greenstone",
    fault_density_3km: "Densidade Estrutural (3 km)",
    fault_density_5km: "Densidade Estrutural (5 km)",
    fault_density_10km: "Densidade Estrutural (10 km)",
    chalcophile_idx: "Índice Calcófilo",
    mafic_idx: "Assinatura Máfica",
    is_arqueano: "Embasamento Arqueano",
    is_paleoproterozoico: "Paleoproterozoico",
    is_proterozoico: "Proterozoico",
    is_fanerozoico: "Fanerozoico",
    is_metamorfica: "Rocha Metamórfica",
    is_ignea: "Rocha Ígnea",
    is_sedimentar: "Rocha Sedimentar",
    cu_zn_ratio: "Razão Cu/Zn",
    ni_cr_ratio: "Razão Ni/Cr",
    fe_mn_ratio: "Razão Fe/Mn",
    ag_cu_ratio: "Razão Ag/Cu",
    "cisalh.": "Cisalhamento",
    "geoq.": "Geoquímica",
    esp: "Controle Estrutural",
    mapda: "Assinatura Regional",
    treeshaP: "Critério Geoquímico",
    treeshap: "Critério Geoquímico",
  };

  function formatGeologicalFactor(rawName) {
    if (rawName === null || rawName === undefined) return "";
    const trimmed = String(rawName).trim();
    if (!trimmed) return "";
    const lower = trimmed.toLowerCase();
    if (Object.prototype.hasOwnProperty.call(GEOLOGICAL_FACTOR_LABELS, lower)) {
      return GEOLOGICAL_FACTOR_LABELS[lower];
    }
    const pctLitoMatch = lower.match(/^([a-z]{1,2})_pct_lito$/);
    if (pctLitoMatch) {
      const elem = pctLitoMatch[1].charAt(0).toUpperCase() + pctLitoMatch[1].slice(1);
      return `${elem} (anomalia na litologia)`;
    }
    const pctFonteMatch = lower.match(/^([a-z]{1,2})_pct_fonte$/);
    if (pctFonteMatch) {
      const elem = pctFonteMatch[1].charAt(0).toUpperCase() + pctFonteMatch[1].slice(1);
      return `${elem} (normalizado na campanha)`;
    }
    if (trimmed.includes("_") && /^[a-z0-9_]+$/i.test(trimmed)) {
      return trimmed
        .replace(/^has_/, "")
        .replace(/^is_/, "")
        .split("_")
        .map((part) => (part ? part.charAt(0).toUpperCase() + part.slice(1) : ""))
        .join(" ");
    }
    return trimmed;
  }

  function formatValidationStatus(status, options = {}) {
    const compact = Boolean(options && options.compact);
    const key = String(status || "pendente").toLowerCase();
    if (key === "confirmado" || key === "confirmed") {
      return compact ? "Validado" : "Validado pelo geólogo";
    }
    if (key === "rejeitado" || key === "rejected") {
      return "Descartado";
    }
    return compact ? "Aguardando" : "Aguardando validação";
  }

  globalScope.OrenAIHelpers = {
    escapeHtml,
    haversineKm,
    computeScaleBar,
    formatCoord,
    formatGeologicalFactor,
    formatValidationStatus,
  };
})(window);
