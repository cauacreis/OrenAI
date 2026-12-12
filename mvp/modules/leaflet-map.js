(function initOrenAILeafletMap(globalScope) {
  "use strict";

  const helpers = globalScope.OrenAIHelpers || {};
  const escapeHtml =
    typeof helpers.escapeHtml === "function"
      ? helpers.escapeHtml
      : function fallbackEscape(value) {
          return String(value ?? "");
        };
  const formatCoord =
    typeof helpers.formatCoord === "function"
      ? helpers.formatCoord
      : function fallbackCoord(val) {
          return Number.isFinite(val) ? val.toFixed(4) : "—";
        };
  const formatGeologicalFactor =
    typeof helpers.formatGeologicalFactor === "function"
      ? helpers.formatGeologicalFactor
      : function fallbackFactor(val) {
          return String(val ?? "");
        };
  const formatValidationStatus =
    typeof helpers.formatValidationStatus === "function"
      ? helpers.formatValidationStatus
      : function fallbackStatus(val) {
          return String(val ?? "Aguardando");
        };

  const BASEMAPS = {
    osm: {
      url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
      options: {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      },
    },
    satellite: {
      url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      options: {
        maxZoom: 18,
        attribution: "&copy; Esri, Maxar, Earthstar Geographics",
      },
    },
  };

  let mapInstance = null;
  let canvasRenderer = null;
  let activeBasemapKey = "osm";
  let tileLayers = {};
  let heatLayerGroup = null;
  let sampleLayerGroup = null;
  let targetLayerGroup = null;
  let targetMarkersById = new Map();
  let lastMapData = null;
  let selectedTargetId = null;
  let lastDatasetSignature = "";
  let tileErrorNotified = false;

  function isAvailable() {
    return typeof globalScope.L !== "undefined";
  }

  function ensureMap(container, onTileWarning) {
    if (!isAvailable() || !container) return null;
    if (mapInstance) return mapInstance;

    const L = globalScope.L;
    mapInstance = L.map(container, {
      center: [-14.54, -49.96],
      zoom: 10,
      zoomControl: true,
      preferCanvas: true,
    });

    canvasRenderer = L.canvas({ padding: 0.5 });

    Object.keys(BASEMAPS).forEach((key) => {
      const cfg = BASEMAPS[key];
      const layer = L.tileLayer(cfg.url, cfg.options);
      layer.on("tileerror", () => {
        if (!tileErrorNotified) {
          tileErrorNotified = true;
          if (typeof onTileWarning === "function") {
            onTileWarning("Tiles externos indisponíveis offline; exibindo pontos e escala em coordenadas reais.");
          }
        }
      });
      tileLayers[key] = layer;
    });

    tileLayers[activeBasemapKey].addTo(mapInstance);
    L.control.scale({ metric: true, imperial: false, position: "bottomleft" }).addTo(mapInstance);

    heatLayerGroup = L.layerGroup().addTo(mapInstance);
    sampleLayerGroup = L.layerGroup().addTo(mapInstance);
    targetLayerGroup = L.layerGroup().addTo(mapInstance);

    return mapInstance;
  }

  function setBasemap(mode, container, onTileWarning) {
    if (!BASEMAPS[mode]) return;
    activeBasemapKey = mode;
    tileErrorNotified = false;
    if (!mapInstance) {
      if (container) ensureMap(container, onTileWarning);
      return;
    }
    Object.entries(tileLayers).forEach(([key, layer]) => {
      if (key === mode) {
        if (!mapInstance.hasLayer(layer)) layer.addTo(mapInstance);
      } else if (mapInstance.hasLayer(layer)) {
        mapInstance.removeLayer(layer);
      }
    });
  }

  function statusColor(status) {
    if (status === "confirmado") return "#2b9b60";
    if (status === "rejeitado") return "#d94b37";
    return "#117e7f";
  }

  function metricKeyForLayer(activeLayer) {
    if (activeLayer === "geochemistry") return "geochem";
    if (activeLayer === "risk") return "risk";
    if (activeLayer === "uncertainty") return "uncertaintyPct";
    return "score";
  }

  function samplePointColor(value, activeLayer) {
    if (activeLayer === "uncertainty") {
      if (value >= 65) return "#d97706";
      if (value >= 40) return "#0284c7";
      return "#64748b";
    }
    if (activeLayer === "risk") {
      if (value >= 55) return "#bf241f";
      if (value >= 35) return "#f07a32";
      return "#c9872b";
    }
    if (value >= 80) return "#bf241f";
    if (value >= 65) return "#f07a32";
    return "#117e7f";
  }

  function buildTargetPopupHtml(target) {
    const factorsHtml = (target.factors || [])
      .map((f) => `<span class="geo-popup-chip">${escapeHtml(formatGeologicalFactor(f))}</span>`)
      .join("");
    const statusLabel = escapeHtml(formatValidationStatus(target.status || "pendente"));
    const pctBadge = Number.isFinite(Number(target.percentile))
      ? ` · P${Number(target.percentile).toFixed(1)}`
      : "";
    const warningHtml = target.missingChemWarning
      ? `<div class="geo-popup-warning">⚠ Dado zerado (Fe/Mn = 0) — validar ensaio</div>`
      : "";
    return `
      <div class="geo-popup">
        <div class="geo-popup-head">
          <strong>${escapeHtml(target.id)}</strong>
          <span class="geo-popup-score">${escapeHtml(target.score)}%${escapeHtml(pctBadge)}</span>
        </div>
        <div class="geo-popup-region">${escapeHtml(target.lithology || target.region)}</div>
        <div class="geo-popup-coords">${formatCoord(target.lat, 5)}, ${formatCoord(target.lon, 5)}</div>
        ${warningHtml}
        <div class="geo-popup-factors">${factorsHtml}</div>
        <div class="geo-popup-status">Validação: <strong>${statusLabel}</strong></div>
      </div>
    `;
  }

  function render(container, mapData, activeLayer, options = {}) {
    if (!container || !mapData) return { rendered: false, reason: "no_container" };
    if (!isAvailable()) return { rendered: false, reason: "leaflet_unavailable" };

    const targets = Array.isArray(mapData.targets) ? mapData.targets : [];
    const hotspots = Array.isArray(mapData.terrainHotspots) ? mapData.terrainHotspots : [];
    const samples = Array.isArray(mapData.samplePoints) ? mapData.samplePoints : [];
    const meta = mapData.meta || {};

    const geoTargets = targets.filter((t) => Number.isFinite(t.lat) && Number.isFinite(t.lon));
    const geoSamples = samples.filter((s) => Number.isFinite(s.lat) && Number.isFinite(s.lon));
    const geoHotspots = hotspots.filter((h) => Number.isFinite(h.lat) && Number.isFinite(h.lon));

    if (meta.coordinateMode !== "geographic" || (geoTargets.length === 0 && geoSamples.length === 0)) {
      return { rendered: false, reason: "no_geographic_coords" };
    }

    const L = globalScope.L;
    const map = ensureMap(container, options.onTileWarning);
    if (!map) return { rendered: false, reason: "map_init_failed" };

    lastMapData = mapData;
    selectedTargetId = options.selectedTargetId || selectedTargetId;
    heatLayerGroup.clearLayers();
    sampleLayerGroup.clearLayers();
    targetLayerGroup.clearLayers();
    targetMarkersById.clear();

    const metricKey = metricKeyForLayer(activeLayer);
    const bounds = meta.geoBounds;
    const spanKm = bounds ? Math.max(bounds.widthKm || 0, bounds.heightKm || 0, 4) : 25;
    const baseRadiusMeters = Math.max(650, Math.min(8500, spanKm * 95));

    geoHotspots.forEach((hotspot) => {
      const value = hotspot[metricKey] ?? hotspot.score ?? 60;
      const intensity = Math.min(1, Math.max(0.24, value / (activeLayer === "risk" ? 72 : 92)));
      const radiusM = baseRadiusMeters * (0.7 + intensity * 0.65);

      const heatColors =
        activeLayer === "uncertainty"
          ? ["#93c5fd", "#0284c7", "#d97706"]
          : ["#ffd37a", "#f07a32", "#bf241f"];

      L.circle([hotspot.lat, hotspot.lon], {
        radius: radiusM,
        stroke: false,
        fillColor: heatColors[0],
        fillOpacity: 0.16 + intensity * 0.12,
        interactive: false,
      }).addTo(heatLayerGroup);

      L.circle([hotspot.lat, hotspot.lon], {
        radius: radiusM * 0.56,
        stroke: false,
        fillColor: heatColors[1],
        fillOpacity: 0.2 + intensity * 0.16,
        interactive: false,
      }).addTo(heatLayerGroup);

      L.circle([hotspot.lat, hotspot.lon], {
        radius: radiusM * 0.28,
        stroke: false,
        fillColor: heatColors[2],
        fillOpacity: 0.24 + intensity * 0.2,
        interactive: false,
      }).addTo(heatLayerGroup);
    });

    geoSamples.forEach((sp) => {
      const val = sp[metricKey] ?? sp.score ?? 50;
      L.circleMarker([sp.lat, sp.lon], {
        renderer: canvasRenderer,
        radius: val >= 80 ? 4.2 : 3,
        color: "rgba(255,255,255,0.65)",
        weight: 0.8,
        fillColor: samplePointColor(val, activeLayer),
        fillOpacity: 0.72,
      })
        .bindTooltip(`${escapeHtml(sp.id || "Amostra")} · ${escapeHtml(val)}%`, {
          direction: "top",
          offset: [0, -4],
        })
        .addTo(sampleLayerGroup);
    });

    geoTargets.forEach((target) => {
      const isSelected = Boolean(selectedTargetId && target.id === selectedTargetId);
      const marker = L.circleMarker([target.lat, target.lon], {
        radius: isSelected ? 10 : target.status === "confirmado" ? 8 : 7,
        color: isSelected ? "#f59e0b" : "#ffffff",
        weight: isSelected ? 3.5 : 2.5,
        fillColor: statusColor(target.status),
        fillOpacity: 0.96,
      });

      marker.bindTooltip(escapeHtml(String(target.id || "").replace("AM-", "A")), {
        permanent: true,
        direction: "right",
        offset: [8, 0],
        className: "geo-target-label",
      });

      marker.bindPopup(buildTargetPopupHtml(target), { maxWidth: 260 });
      marker.addTo(targetLayerGroup);
      targetMarkersById.set(target.id, { marker, target });
    });

    const signature = `${meta.datasetTitle || ""}|${geoTargets.length}|${geoSamples.length}`;
    if (options.forceFit || signature !== lastDatasetSignature) {
      lastDatasetSignature = signature;
      fitToData(mapData);
    }

    map.invalidateSize();
    return { rendered: true, targetCount: geoTargets.length, sampleCount: geoSamples.length };
  }

  function fitToData(mapData) {
    if (!mapInstance || !isAvailable() || !mapData) return;
    const L = globalScope.L;
    const coords = [];
    (mapData.samplePoints || []).forEach((s) => {
      if (Number.isFinite(s.lat) && Number.isFinite(s.lon)) coords.push([s.lat, s.lon]);
    });
    (mapData.targets || []).forEach((t) => {
      if (Number.isFinite(t.lat) && Number.isFinite(t.lon)) coords.push([t.lat, t.lon]);
    });
    if (coords.length > 1) {
      mapInstance.fitBounds(L.latLngBounds(coords), { padding: [28, 28], maxZoom: 13 });
    } else if (coords.length === 1) {
      mapInstance.setView(coords[0], 12);
    }
  }

  function focusTarget(targetId) {
    selectedTargetId = targetId || null;
    if (!mapInstance || !targetId) return false;
    const entry = targetMarkersById.get(targetId);
    if (!entry) return false;

    targetMarkersById.forEach(({ marker, target }, id) => {
      const isSelected = id === targetId;
      marker.setStyle({
        radius: isSelected ? 10 : target.status === "confirmado" ? 8 : 7,
        color: isSelected ? "#f59e0b" : "#ffffff",
        weight: isSelected ? 3.5 : 2.5,
      });
    });

    const { marker, target } = entry;
    const nextZoom = Math.max(mapInstance.getZoom() || 10, 13);
    mapInstance.flyTo([target.lat, target.lon], nextZoom, { duration: 0.55 });
    marker.openPopup();
    return true;
  }

  function resize() {
    if (mapInstance) {
      mapInstance.invalidateSize();
    }
  }

  globalScope.OrenAILeafletMap = {
    isAvailable,
    setBasemap,
    render,
    fitToData,
    focusTarget,
    resize,
  };
})(window);
