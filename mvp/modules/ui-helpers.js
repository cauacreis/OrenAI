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

  globalScope.OrenAIHelpers = {
    escapeHtml,
    haversineKm,
    computeScaleBar,
    formatCoord,
  };
})(window);
