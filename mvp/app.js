const prospectivityCanvas = document.querySelector("#prospectivityChart");
const prospectivityContext = prospectivityCanvas.getContext("2d");
const terrainCanvas = document.querySelector("#terrainHeatmap");
const terrainContext = terrainCanvas.getContext("2d");
const heatmapWrap = document.querySelector(".heatmap-wrap");
const geoMapViewport = document.querySelector("#geoMapViewport");
const geoMapNotice = document.querySelector("#geoMapNotice");
const mapEmptyState = document.querySelector("#mapEmptyState");
const subsurfaceViewport = document.querySelector("#subsurfaceViewport");
const surfaceModeControls = document.querySelector("#surfaceModeControls");
const basemapDivider = document.querySelector("#basemapDivider");
const activeDatasetBadge = document.querySelector("#activeDatasetBadge");
const activeDatasetExtent = document.querySelector("#activeDatasetExtent");
const targetRows = document.querySelector("#targetRows");
const toast = document.querySelector("#toast");
const datasetName = document.querySelector("#datasetName");
const datasetSummary = document.querySelector("#datasetSummary");
const reviewedCount = document.querySelector("#reviewedCount");
const reportCard = document.querySelector("#reportCard p");
const fileInput = document.querySelector("#fileInput");
const runAnalysisButton = document.querySelector("#runAnalysisButton");
const reportDialog = document.querySelector("#reportDialog");
const reportSummary = document.querySelector("#reportSummary");
const downloadReportButton = document.querySelector("#downloadReportButton");
const mapLegendWidget = document.querySelector("#mapLegendWidget");
const toggleMapLegendBtn = document.querySelector("#toggleMapLegendBtn");
const toggleMapLegendLabel = document.querySelector("#toggleMapLegendLabel");
const mapLegendBody = document.querySelector("#mapLegendBody");
const legendHeatHint = document.querySelector("#legendHeatHint");
const insightList = document.querySelector("#insightList");

const { escapeHtml, computeScaleBar } = window.OrenAIHelpers || {
  escapeHtml: (value) => String(value ?? ""),
  computeScaleBar: () => null,
};
const dataParser = window.OrenAIDataParser;
const leafletMap = window.OrenAILeafletMap;

const scenarios = {
  base: {
    targets: 24,
    strong: 7,
    confidence: "68% - 91%",
    trend: [34, 38, 42, 48, 52, 59, 63, 69, 74, 82, 86],
    baseline: [32, 35, 38, 41, 45, 49, 54, 58, 63, 67, 72],
  },
  upside: {
    targets: 31,
    strong: 11,
    confidence: "61% - 88%",
    trend: [36, 43, 49, 57, 62, 70, 74, 79, 83, 89, 92],
    baseline: [32, 36, 40, 44, 49, 53, 58, 62, 67, 71, 75],
  },
  conservative: {
    targets: 16,
    strong: 4,
    confidence: "74% - 93%",
    trend: [31, 34, 39, 43, 47, 52, 57, 61, 66, 72, 77],
    baseline: [30, 32, 35, 38, 42, 46, 51, 55, 59, 63, 67],
  },
};

const targets = [
  {
    id: "AM-024",
    region: "Crixás Norte",
    score: 91,
    factors: ["Au", "As", "Cu"],
    status: "pendente",
    x: 0.72,
    y: 0.28,
    risk: 18,
  },
  {
    id: "AM-018",
    region: "Serra Verde",
    score: 84,
    factors: ["Zn", "Pb", "Mn"],
    status: "confirmado",
    x: 0.62,
    y: 0.42,
    risk: 22,
  },
  {
    id: "AM-041",
    region: "Porongos",
    score: 79,
    factors: ["Cu", "Fe", "As"],
    status: "pendente",
    x: 0.48,
    y: 0.56,
    risk: 35,
  },
  {
    id: "AM-007",
    region: "Jales Oeste",
    score: 73,
    factors: ["Ag", "Pb", "Zn"],
    status: "rejeitado",
    x: 0.24,
    y: 0.68,
    risk: 64,
  },
  {
    id: "AM-033",
    region: "Lateritinga",
    score: 68,
    factors: ["Au", "Fe", "Mn"],
    status: "pendente",
    x: 0.36,
    y: 0.32,
    risk: 42,
  },
  {
    id: "AM-052",
    region: "Cristalina Sul",
    score: 64,
    factors: ["Cu", "Mo", "Fe"],
    status: "pendente",
    x: 0.82,
    y: 0.62,
    risk: 29,
  },
];

const terrainHotspots = [
  { x: 0.72, y: 0.28, score: 92, geochem: 88, risk: 21, label: "Zona A" },
  { x: 0.58, y: 0.44, score: 82, geochem: 75, risk: 28, label: "Zona B" },
  { x: 0.34, y: 0.34, score: 69, geochem: 72, risk: 44, label: "Zona C" },
  { x: 0.22, y: 0.70, score: 58, geochem: 81, risk: 68, label: "Ruído SW" },
  { x: 0.84, y: 0.62, score: 66, geochem: 59, risk: 31, label: "Cu-Mo" },
];

const samplePoints = [];

const mapMeta = {
  datasetTitle: "Demo Sintética",
  presetKey: "demo",
  coordinateMode: "synthetic",
  geoBounds: null,
};

window.OrenAIMapData = {
  targets,
  terrainHotspots,
  samplePoints,
  meta: mapMeta,
};

let activeScenario = "base";
let activeLayer = "prospectivity";
let activeMapView = "surface";
let activeSurfaceMode = "tactical";
let activeBasemap = "osm";
let selectedTargetId = null;
let isLegendExpanded = true;
let analysisRuns = 1;
let datasetState = {
  name: "geoquimica_demo.csv",
  title: "Demo Sintética",
  samples: 128,
  variables: 11,
  integrity: 96,
  outliers: 14,
  coordinateMode: "synthetic",
};

function colorToken(name, fallback) {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  window.clearTimeout(showToast.timeout);
  showToast.timeout = window.setTimeout(() => {
    toast.classList.remove("visible");
  }, 2600);
}

function refreshIcons() {
  if (window.lucide) {
    window.lucide.createIcons();
  }
}

function updateLegendControl() {
  if (legendHeatHint) {
    const hints = {
      prospectivity: "Concentração de Score MAPDA",
      geochemistry: "Intensidade geoquímica da malha",
      risk: "Zonas com maior risco / ruído",
    };
    legendHeatHint.textContent = hints[activeLayer] || hints.prospectivity;
  }
  if (mapLegendWidget && toggleMapLegendBtn && mapLegendBody && toggleMapLegendLabel) {
    mapLegendWidget.classList.toggle("is-collapsed", !isLegendExpanded);
    mapLegendBody.hidden = !isLegendExpanded;
    toggleMapLegendBtn.setAttribute("aria-expanded", String(isLegendExpanded));
    toggleMapLegendLabel.textContent = isLegendExpanded ? "Esconder" : "Mostrar";
  }
}

function formatTargetCoords(target) {
  if (target && Number.isFinite(target.lat) && Number.isFinite(target.lon)) {
    return `${target.lat.toFixed(5)}, ${target.lon.toFixed(5)}`;
  }
  if (target && Number.isFinite(target.utmX) && Number.isFinite(target.utmY)) {
    return `UTM ${Math.round(target.utmX)}, ${Math.round(target.utmY)}`;
  }
  return "Projeção relativa";
}

function describeMapQuadrant(x, y) {
  if (!Number.isFinite(x) || !Number.isFinite(y)) return "Centro da área";
  const ns = y < 0.38 ? "Norte" : y > 0.62 ? "Sul" : "Centro";
  const ew = x < 0.38 ? "oeste" : x > 0.62 ? "leste" : "central";
  if (ns === "Centro" && ew === "central") return "Centro da área";
  if (ns === "Centro") return ew === "oeste" ? "Oeste" : "Leste";
  if (ew === "central") return ns;
  return `${ns}-${ew}`;
}

function focusTargetOnMap(targetId) {
  const target = targets.find((item) => item.id === targetId);
  if (!target) return;

  selectedTargetId = target.id;
  renderTargets();

  const mapSection = document.querySelector("#heatmap");
  if (mapSection) {
    mapSection.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  if (activeMapView === "subsurface") {
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.focusTarget === "function") {
      window.OrenAISubsurfaceScene.focusTarget(target.id);
    }
    showToast(`${target.id} focado no Subsolo 3D (${formatTargetCoords(target)}).`);
    return;
  }

  if (activeSurfaceMode === "geo" && leafletMap && typeof leafletMap.focusTarget === "function") {
    const focused = leafletMap.focusTarget(target.id);
    if (focused) {
      showToast(`${target.id} focado no mapa (${formatTargetCoords(target)}).`);
      return;
    }
  }

  drawTerrainHeatmap();
  showToast(`${target.id} destacado no mapa (${formatTargetCoords(target)}).`);
}

function prepareCanvas(canvas, context) {
  const ratio = window.devicePixelRatio || 1;
  const bounds = canvas.getBoundingClientRect();
  canvas.width = Math.max(1, Math.round(bounds.width * ratio));
  canvas.height = Math.max(1, Math.round(bounds.height * ratio));
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { width: bounds.width, height: bounds.height };
}

function updateMapVisibility() {
  if (!heatmapWrap || !subsurfaceViewport) return;
  heatmapWrap.dataset.view = activeMapView;
  heatmapWrap.dataset.surfaceMode = activeSurfaceMode;

  const isSurface = activeMapView === "surface";
  const isGeo = isSurface && activeSurfaceMode === "geo";

  terrainCanvas.hidden = !isSurface || isGeo;
  if (geoMapViewport) geoMapViewport.hidden = !isGeo;
  if (geoMapNotice && !isGeo) geoMapNotice.hidden = true;
  subsurfaceViewport.hidden = isSurface;

  if (surfaceModeControls) {
    surfaceModeControls.hidden = !isSurface;
  }
  if (basemapDivider) {
    basemapDivider.hidden = !isGeo;
  }
  document.querySelectorAll("[data-basemap]").forEach((button) => {
    button.hidden = !isGeo;
  });
}

function hideMapEmptyState() {
  if (!mapEmptyState) return;
  mapEmptyState.hidden = true;
  mapEmptyState.innerHTML = "";
}

function showMapEmptyState({ title, reason, missingColumns = [], detectedHeaders = [] }) {
  if (!mapEmptyState) return;
  const missingHtml =
    missingColumns.length > 0
      ? `<div><strong>Colunas esperadas:</strong> ${missingColumns.map(escapeHtml).join(", ")}</div>`
      : "";
  const headersHtml =
    detectedHeaders.length > 0
      ? `<div><strong>Colunas encontradas:</strong> ${detectedHeaders.slice(0, 10).map(escapeHtml).join(", ")}${detectedHeaders.length > 10 ? "..." : ""}</div>`
      : "";

  mapEmptyState.innerHTML = `
    <div class="map-state-card">
      <h3>${escapeHtml(title || "Não foi possível projetar o arquivo no mapa")}</h3>
      <p>${escapeHtml(reason || "Verifique se o CSV/JSON possui cabeçalho válido e coordenadas espaciais.")}</p>
      ${
        missingHtml || headersHtml
          ? `<div class="map-state-meta">${missingHtml}${headersHtml}</div>`
          : ""
      }
      <div class="map-state-actions">
        <button class="primary-button small" type="button" data-empty-action="load-crixas">
          Carregar Modelo Crixás (MAPDA)
        </button>
        <button class="ghost-button small" type="button" data-empty-action="retry-upload">
          Escolher outro CSV
        </button>
        <button class="ghost-button small" type="button" data-empty-action="dismiss-empty">
          Voltar ao dataset atual
        </button>
      </div>
    </div>
  `;
  mapEmptyState.hidden = false;
}

function showGeoMapNotice(title, reason) {
  if (!geoMapNotice) return;
  geoMapNotice.innerHTML = `
    <div class="map-state-card">
      <h3>${escapeHtml(title)}</h3>
      <p>${escapeHtml(reason)}</p>
      <div class="map-state-actions">
        <button class="primary-button small" type="button" data-geo-notice="load-crixas">
          Carregar Modelo Crixás (MAPDA)
        </button>
        <button class="ghost-button small" type="button" data-geo-notice="use-tactical">
          Ver no Tático 2D
        </button>
      </div>
    </div>
  `;
  geoMapNotice.hidden = false;
}

function hideGeoMapNotice() {
  if (!geoMapNotice) return;
  geoMapNotice.hidden = true;
  geoMapNotice.innerHTML = "";
}

function syncSubsurfaceScene() {
  updateMapVisibility();
  if (window.OrenAISubsurfaceScene) {
    window.OrenAISubsurfaceScene.setLayer(activeLayer);
    window.OrenAISubsurfaceScene.setView(activeMapView);
    window.OrenAISubsurfaceScene.resize();
  }
}

function resizeCanvases() {
  drawProspectivityChart();
  drawTerrainHeatmap();
  syncSubsurfaceScene();
}

function drawProspectivityChart() {
  const { width, height } = prepareCanvas(prospectivityCanvas, prospectivityContext);
  const context = prospectivityContext;
  const data = scenarios[activeScenario];
  const padding = { top: 28, right: 42, bottom: 44, left: 56 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;
  const labels = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11"];
  const minValue = 20;
  const maxValue = 100;
  const chartBackground = colorToken("--chart-bg", "#0F1516");
  const chartGrid = colorToken("--chart-grid", "#273234");
  const chartLabel = colorToken("--chart-label", "#73817F");
  const chartRange = colorToken("--chart-range", "rgba(72, 209, 206, 0.14)");
  const chartAnnotation = colorToken("--chart-annotation", "#f1f6f4");
  const chartAnnotationLine = colorToken("--chart-annotation-line", "#6f7d79");
  const chartLine = colorToken("--chart-line", "#48D1CE");
  const chartBaseline = colorToken("--chart-baseline", "#8BB8B5");

  context.clearRect(0, 0, width, height);
  context.fillStyle = chartBackground;
  context.fillRect(0, 0, width, height);

  function xAt(index) {
    return padding.left + (chartWidth / (data.trend.length - 1)) * index;
  }

  function yAt(value) {
    const normalized = (value - minValue) / (maxValue - minValue);
    return padding.top + chartHeight - normalized * chartHeight;
  }

  context.strokeStyle = chartGrid;
  context.lineWidth = 1;
  context.setLineDash([4, 5]);
  context.fillStyle = chartLabel;
  context.font = "12px Segoe UI, sans-serif";

  for (let value = 20; value <= 100; value += 20) {
    const y = yAt(value);
    context.beginPath();
    context.moveTo(padding.left, y);
    context.lineTo(width - padding.right, y);
    context.stroke();
    context.fillText(String(value), 14, y + 4);
  }
  context.setLineDash([]);

  context.fillStyle = chartRange;
  context.beginPath();
  data.trend.forEach((value, index) => {
    const x = xAt(index);
    const y = yAt(Math.min(100, value + 10));
    index === 0 ? context.moveTo(x, y) : context.lineTo(x, y);
  });
  [...data.trend].reverse().forEach((value, reverseIndex) => {
    const index = data.trend.length - 1 - reverseIndex;
    context.lineTo(xAt(index), yAt(Math.max(20, value - 11)));
  });
  context.closePath();
  context.fill();

  context.strokeStyle = chartLine;
  context.lineWidth = 3;
  context.beginPath();
  data.trend.forEach((value, index) => {
    const x = xAt(index);
    const y = yAt(value);
    index === 0 ? context.moveTo(x, y) : context.lineTo(x, y);
  });
  context.stroke();

  context.strokeStyle = chartBaseline;
  context.lineWidth = 2;
  context.setLineDash([10, 10]);
  context.beginPath();
  data.baseline.forEach((value, index) => {
    const x = xAt(index);
    const y = yAt(value);
    index === 0 ? context.moveTo(x, y) : context.lineTo(x, y);
  });
  context.stroke();
  context.setLineDash([]);

  data.trend.forEach((value, index) => {
    const x = xAt(index);
    const y = yAt(value);
    context.fillStyle = chartLine;
    context.beginPath();
    context.arc(x, y, index === 5 ? 7 : 5, 0, Math.PI * 2);
    context.fill();
  });

  [
    { index: 3, label: "Au + As\ncrescem juntos", offset: -48 },
    { index: 6, label: "limiar MAPDA\natingido", offset: -58 },
    { index: 9, label: "revisão HITL\nconfirmada", offset: -64 },
  ].forEach((item) => {
    const x = xAt(item.index);
    const y = yAt(data.trend[item.index]);
    context.strokeStyle = chartAnnotationLine;
    context.lineWidth = 1;
    context.beginPath();
    context.moveTo(x, y - 8);
    context.lineTo(x, y + item.offset + 22);
    context.stroke();
    context.fillStyle = chartAnnotation;
    context.beginPath();
    context.arc(x, y + item.offset + 18, 4, 0, Math.PI * 2);
    context.fill();
    context.font = "12px Segoe UI, sans-serif";
    item.label.split("\n").forEach((line, lineIndex) => {
      context.fillText(line, x - 42, y + item.offset + lineIndex * 14);
    });
  });

  context.fillStyle = chartLabel;
  labels.forEach((label, index) => {
    context.fillText(label, xAt(index) - 8, height - 18);
  });

  context.fillStyle = chartLine;
  context.font = "700 12px Segoe UI, sans-serif";
  context.fillText(`Score final ${data.trend.at(-1)}%`, width - 138, yAt(data.trend.at(-1)) + 5);
}

function heatColor(value, layer) {
  if (layer === "risk") {
    return value > 60 ? "rgba(240, 107, 95, 0.48)" : "rgba(214, 168, 79, 0.26)";
  }

  if (layer === "geochemistry") {
    return value > 80 ? "rgba(214, 168, 79, 0.48)" : "rgba(98, 211, 148, 0.24)";
  }

  return value > 85 ? "rgba(72, 209, 206, 0.50)" : "rgba(40, 175, 174, 0.26)";
}

function drawTerrainHeatmap() {
  updateMapVisibility();
  updateLegendControl();
  if (activeMapView === "subsurface") {
    syncSubsurfaceScene();
    return;
  }

  if (activeSurfaceMode === "geo") {
    if (leafletMap && geoMapViewport) {
      const result = leafletMap.render(geoMapViewport, window.OrenAIMapData, activeLayer, {
        selectedTargetId,
        onTileWarning: (msg) => showToast(msg),
      });
      if (!result.rendered && result.reason === "no_geographic_coords") {
        showGeoMapNotice(
          "Dataset sem coordenadas geográficas (WGS84)",
          `O dataset ativo (${datasetState.title}) usa projeção local/UTM sem latitude e longitude. Use o Tático 2D ou carregue um dos recortes reais de Crixás/Goiás.`,
        );
      } else {
        hideGeoMapNotice();
      }
    }
    return;
  }

  hideGeoMapNotice();

  const { width, height } = prepareCanvas(terrainCanvas, terrainContext);
  const context = terrainContext;
  const surface = colorToken("--chart-bg", "#fbfaf6");
  const grid = colorToken("--chart-grid", "#e5ded2");
  const teal = colorToken("--teal", "#117e7f");
  const text = colorToken("--ink", "#17191b");
  const muted = colorToken("--muted", "#777975");
  const heatOrange = colorToken("--heat-orange", "#f07a32");
  const heatRed = colorToken("--heat-red", "#bf241f");

  context.clearRect(0, 0, width, height);
  context.fillStyle = surface;
  context.fillRect(0, 0, width, height);

  const metricKey = activeLayer === "prospectivity" ? "score" : activeLayer === "geochemistry" ? "geochem" : "risk";
  const activeHotspots = terrainHotspots.map((hotspot) => ({
    ...hotspot,
    metric: hotspot[metricKey],
  }));

  function hotspotIntensity(metric) {
    if (activeLayer === "risk") return Math.min(1, Math.max(0.22, metric / 72));
    return Math.min(1, Math.max(0.22, metric / 92));
  }

  function layerLabel() {
    if (activeLayer === "risk") return "Camada: risco";
    if (activeLayer === "geochemistry") return "Camada: geoquímica";
    return "Camada: score MAPDA";
  }

  function drawInfoBox(title, subtitle) {
    const boxWidth = Math.min(310, Math.max(238, width * 0.3));
    context.fillStyle = "rgba(255, 255, 255, 0.86)";
    context.fillRect(18, 18, boxWidth, 68);
    context.strokeStyle = "rgba(17, 126, 127, 0.28)";
    context.lineWidth = 1;
    context.strokeRect(18, 18, boxWidth, 68);
    context.fillStyle = teal;
    context.font = "700 12px Segoe UI, sans-serif";
    context.fillText(title, 32, 42);
    context.fillStyle = muted;
    context.font = "12px Segoe UI, sans-serif";
    context.fillText(subtitle, 32, 64);
  }

  function drawScaleAndLegend(map, label) {
    const legendY = height - 28;
    const scaleInfo =
      mapMeta.geoBounds && mapMeta.geoBounds.widthKm > 0
        ? computeScaleBar(mapMeta.geoBounds.widthKm, map.w)
        : null;

    const scaleX = map.x;
    if (scaleInfo) {
      context.strokeStyle = text;
      context.lineWidth = 2;
      context.beginPath();
      context.moveTo(scaleX, legendY - 5);
      context.lineTo(scaleX, legendY + 1);
      context.lineTo(scaleX + scaleInfo.barPx, legendY + 1);
      context.lineTo(scaleX + scaleInfo.barPx, legendY - 5);
      context.stroke();
      context.fillStyle = text;
      context.font = "600 12px Segoe UI, sans-serif";
      context.fillText(scaleInfo.label, scaleX + scaleInfo.barPx + 10, legendY + 2);
    } else {
      context.fillStyle = muted;
      context.font = "600 12px Segoe UI, sans-serif";
      context.fillText("Escala relativa (sem lat/lon WGS84)", scaleX, legendY + 2);
    }

    const legendX = Math.max(scaleX + 190, width - 196);
    context.fillStyle = heatOrange;
    context.beginPath();
    context.arc(legendX, legendY - 2, 5, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = heatRed;
    context.beginPath();
    context.arc(legendX + 42, legendY - 2, 5, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = teal;
    context.beginPath();
    context.arc(legendX + 84, legendY - 2, 5, 0, Math.PI * 2);
    context.fill();
    context.fillStyle = text;
    context.font = "600 12px Segoe UI, sans-serif";
    context.fillText(label, legendX + 100, legendY + 2);
  }

  function drawSurfaceView() {
    const map = {
      x: width * 0.07,
      y: height * 0.14,
      w: width * 0.84,
      h: height * 0.68,
    };

    function point(x, y) {
      return { x: map.x + x * map.w, y: map.y + y * map.h };
    }

    const terrainGradient = context.createLinearGradient(map.x, map.y, map.x + map.w, map.y + map.h);
    terrainGradient.addColorStop(0, "rgba(255, 255, 255, 0.96)");
    terrainGradient.addColorStop(0.62, "rgba(244, 241, 233, 0.95)");
    terrainGradient.addColorStop(1, "rgba(232, 226, 215, 0.88)");
    context.fillStyle = terrainGradient;
    context.fillRect(map.x, map.y, map.w, map.h);
    context.strokeStyle = "rgba(137, 130, 116, 0.28)";
    context.strokeRect(map.x, map.y, map.w, map.h);

    context.save();
    context.beginPath();
    context.rect(map.x, map.y, map.w, map.h);
    context.clip();

    context.strokeStyle = grid;
    context.lineWidth = 1;
    for (let col = 0; col <= 12; col += 1) {
      const x = map.x + (map.w / 12) * col;
      context.beginPath();
      context.moveTo(x, map.y);
      context.lineTo(x, map.y + map.h);
      context.stroke();
    }
    for (let row = 0; row <= 7; row += 1) {
      const y = map.y + (map.h / 7) * row;
      context.beginPath();
      context.moveTo(map.x, y);
      context.lineTo(map.x + map.w, y);
      context.stroke();
    }

    context.strokeStyle = "rgba(127, 118, 98, 0.16)";
    for (let band = 0; band < 7; band += 1) {
      context.beginPath();
      for (let x = map.x - 20; x <= map.x + map.w + 20; x += 14) {
        const y = map.y + 24 + band * 34 + Math.sin(x / 62 + band * 0.75) * 9 + Math.cos(x / 43 + band) * 4;
        x === map.x - 20 ? context.moveTo(x, y) : context.lineTo(x, y);
      }
      context.stroke();
    }

    activeHotspots.forEach((hotspot) => {
      const center = point(hotspot.x, hotspot.y);
      const intensity = hotspotIntensity(hotspot.metric);
      const radius = Math.min(map.w, map.h) * (0.22 + intensity * 0.12);
      const gradient = context.createRadialGradient(center.x, center.y, 0, center.x, center.y, radius);
      gradient.addColorStop(0, `rgba(191, 36, 31, ${0.16 + intensity * 0.28})`);
      gradient.addColorStop(0.34, `rgba(240, 122, 50, ${0.14 + intensity * 0.22})`);
      gradient.addColorStop(0.72, `rgba(255, 211, 122, ${0.08 + intensity * 0.12})`);
      gradient.addColorStop(1, "rgba(255, 211, 122, 0)");
      context.fillStyle = gradient;
      context.beginPath();
      context.ellipse(center.x, center.y, radius * 1.2, radius * 0.72, -0.14, 0, Math.PI * 2);
      context.fill();
    });
    context.restore();

    if (samplePoints.length > 0) {
      samplePoints.forEach((sp) => {
        const pt = point(sp.x, sp.y);
        context.fillStyle =
          sp.score >= 80
            ? "rgba(191, 36, 31, 0.42)"
            : sp.score >= 65
              ? "rgba(240, 122, 50, 0.34)"
              : "rgba(17, 126, 127, 0.22)";
        context.beginPath();
        context.arc(pt.x, pt.y, sp.score >= 80 ? 3 : 2.1, 0, Math.PI * 2);
        context.fill();
      });
    }

    const placedLabelBoxes = targets.map((t) => {
      const c = point(t.x, t.y);
      return { x: c.x - 10, y: c.y - 10, w: 20, h: 20 };
    });
    targets.forEach((target) => {
      const center = point(target.x, target.y);
      const isConfirmed = target.status === "confirmado";
      const isRejected = target.status === "rejeitado";
      context.fillStyle = isRejected
        ? colorToken("--red", "#d94b37")
        : isConfirmed
          ? colorToken("--green", "#2b9b60")
          : teal;
      context.strokeStyle = "rgba(255, 255, 255, 0.94)";
      context.lineWidth = 3;
      context.beginPath();
      context.arc(center.x, center.y, isConfirmed ? 7 : 6, 0, Math.PI * 2);
      context.fill();
      context.stroke();

      const labelText = target.id.replace("AM-", "A");
      context.font = "700 11px Segoe UI, sans-serif";
      const tw = context.measureText(labelText).width;
      const boxW = tw + 12;
      const boxH = 18;
      let lx = center.x + 10;
      let ly = center.y - 9;

      const candidates = [
        [10, -9],
        [10, 12],
        [-boxW - 10, -9],
        [-boxW - 10, 12],
        [10, -30],
        [10, 32],
        [-boxW - 10, -30],
        [-boxW - 10, 32],
        [-boxW / 2, -34],
        [-boxW / 2, 18],
        [boxW + 18, -9],
        [-boxW * 2 - 18, -9],
        [10, -52],
        [10, 52],
        [-boxW - 10, -52],
        [-boxW - 10, 52],
      ];
      for (const [dx, dy] of candidates) {
        const cx = Math.max(map.x + 4, Math.min(map.x + map.w - boxW - 4, center.x + dx));
        const cy = Math.max(map.y + 4, Math.min(map.y + map.h - boxH - 4, center.y + dy));
        const collides = placedLabelBoxes.some(
          (b) => cx < b.x + b.w + 4 && cx + boxW + 4 > b.x && cy < b.y + b.h + 3 && cy + boxH + 3 > b.y,
        );
        if (!collides) {
          lx = cx;
          ly = cy;
          break;
        }
      }
      placedLabelBoxes.push({ x: lx, y: ly, w: boxW, h: boxH });

      if (Math.hypot(lx + boxW / 2 - center.x, ly + boxH / 2 - center.y) > boxW / 2 + 14) {
        context.strokeStyle = "rgba(17, 126, 127, 0.45)";
        context.lineWidth = 1;
        context.beginPath();
        context.moveTo(center.x, center.y);
        context.lineTo(lx + boxW / 2, ly + boxH / 2);
        context.stroke();
      }

      context.fillStyle = "rgba(255, 255, 255, 0.88)";
      context.strokeStyle = "rgba(17, 126, 127, 0.35)";
      context.lineWidth = 1;
      context.beginPath();
      context.roundRect(lx, ly, boxW, boxH, 6);
      context.fill();
      context.stroke();
      context.fillStyle = text;
      context.fillText(labelText, lx + 6, ly + 12.5);

      if (selectedTargetId && target.id === selectedTargetId) {
        context.save();
        context.strokeStyle = "#f59e0b";
        context.lineWidth = 2.5;
        context.beginPath();
        context.arc(center.x, center.y, 13, 0, Math.PI * 2);
        context.stroke();
        context.setLineDash([3, 3]);
        context.strokeStyle = teal;
        context.lineWidth = 1.5;
        context.beginPath();
        context.arc(center.x, center.y, 18, 0, Math.PI * 2);
        context.stroke();
        context.restore();
      }
    });

    drawInfoBox(layerLabel(), `Dataset: ${datasetState.title}`);
    drawScaleAndLegend(map, "calor / alvo");
  }

  drawSurfaceView();
}

function formatStatus(status) {
  const labels = {
    confirmado: "confirmado",
    rejeitado: "rejeitado",
    pendente: "pendente",
  };
  return labels[status] || status;
}

function renderExecutiveInsights() {
  if (!insightList || targets.length === 0) return;

  const sortedByScore = [...targets].sort((a, b) => b.score - a.score);
  const leadTarget = sortedByScore[0];

  const warningTarget =
    sortedByScore.find((item) => item.missingChemWarning) ||
    [...targets]
      .filter((item) => item.id !== leadTarget?.id)
      .sort((a, b) => (b.risk || 0) - (a.risk || 0))[0] ||
    leadTarget;

  const pendingTargets = sortedByScore.filter((item) => item.status === "pendente");
  const nextActionTarget = pendingTargets[0] || leadTarget;

  const leadLocation = `${describeMapQuadrant(leadTarget.x, leadTarget.y)} · ${formatTargetCoords(leadTarget)}`;
  const warningLocation = `${describeMapQuadrant(warningTarget.x, warningTarget.y)} · ${formatTargetCoords(warningTarget)}`;
  const actionLocation = `${describeMapQuadrant(nextActionTarget.x, nextActionTarget.y)} · ${formatTargetCoords(nextActionTarget)}`;

  const warningHeadline = warningTarget.missingChemWarning
    ? `${warningTarget.id} · dado incompleto`
    : `${warningTarget.id} · risco ${warningTarget.risk || 0}%`;

  const warningBody = warningTarget.missingChemWarning
    ? `${warningTarget.region} pontuou ${warningTarget.score}%, mas tem Fe e Mn zerados${Number.isFinite(warningTarget.distGoldKm) ? ` e fica a ${warningTarget.distGoldKm.toFixed(1)} km de ouro catalogado` : ""}. Validar ensaio antes de priorizar.`
    : `${warningTarget.region} merece conferência por maior risco relativo (${warningTarget.risk || 0}%) frente às amostras vizinhas.`;

  const actionTitle =
    pendingTargets.length > 0
      ? `Revisar ${pendingTargets.length} ${pendingTargets.length === 1 ? "amostra" : "amostras"}`
      : `Revisão HITL concluída (${targets.length}/${targets.length})`;

  const actionBody =
    pendingTargets.length > 0
      ? `Próxima prioridade pendente: ${nextActionTarget.id} (${nextActionTarget.region}, ${nextActionTarget.score}%). Confirme ou rejeite antes do relatório.`
      : `Todos os alvos prioritários já passaram por revisão humana. Gere o relatório para exportação.`;

  const cards = [
    {
      kicker: "Líder do ranking",
      kickerClass: "",
      title: `${leadTarget.id} · ${leadTarget.region} (${leadTarget.score}%)`,
      body: `Fatores principais: ${(leadTarget.factors || []).join(" / ") || "Assinatura geoquímica"}.`,
      location: leadLocation,
      targetId: leadTarget.id,
    },
    {
      kicker: "Atenção",
      kickerClass: "warning",
      title: warningHeadline,
      body: warningBody,
      location: warningLocation,
      targetId: warningTarget.id,
    },
    {
      kicker: "Próxima ação",
      kickerClass: "success",
      title: actionTitle,
      body: actionBody,
      location: actionLocation,
      targetId: nextActionTarget.id,
    },
  ];

  insightList.innerHTML = cards
    .map(
      (card) => `
      <article class="insight-card-interactive${selectedTargetId === card.targetId ? " is-active" : ""}" data-focus-target="${escapeHtml(card.targetId)}" tabindex="0" role="button" aria-label="Localizar ${escapeHtml(card.targetId)} no mapa">
        <div>
          <span class="insight-kicker${card.kickerClass ? ` ${card.kickerClass}` : ""}">${escapeHtml(card.kicker)}</span>
          <strong>${escapeHtml(card.title)}</strong>
          <p>${escapeHtml(card.body)}</p>
        </div>
        <div class="insight-location-bar">
          <span class="insight-location-coords">${escapeHtml(card.location)}</span>
          <span class="insight-location-cta"><i data-lucide="map-pin"></i> Ver no mapa</span>
        </div>
      </article>
    `,
    )
    .join("");
}

function renderTargets() {
  targetRows.innerHTML = "";
  [...targets]
    .sort((left, right) => right.score - left.score)
    .forEach((target) => {
      const safeId = escapeHtml(target.id);
      const safeRegion = escapeHtml(target.region);
      const safeScore = escapeHtml(target.score);
      const safeStatus = escapeHtml(target.status);
      const coordsLabel = escapeHtml(formatTargetCoords(target));
      const factorsHtml = (target.factors || []).map((factor) => `<span>${escapeHtml(factor)}</span>`).join("");
      const warningHtml = target.missingChemWarning
        ? `<span class="target-warning-note">Fe/Mn zerados — checar dado</span>`
        : "";

      const row = document.createElement("tr");
      row.className = `target-row${selectedTargetId === target.id ? " is-selected" : ""}`;
      row.dataset.targetId = target.id;
      row.tabIndex = 0;
      row.title = `Clique para localizar ${target.id} no mapa`;
      row.innerHTML = `
        <td>
          <strong>${safeId}</strong>
          <span class="target-map-hint">Ver no mapa</span>
        </td>
        <td>
          <span class="target-region-main">${safeRegion}</span>
          <span class="target-coords-meta">${coordsLabel}</span>
          ${warningHtml}
        </td>
        <td><strong>${safeScore}%</strong></td>
        <td><div class="factor-list">${factorsHtml}</div></td>
        <td><span class="status-badge ${safeStatus}">${escapeHtml(formatStatus(target.status))}</span></td>
        <td>
          <div class="row-actions">
            <button class="icon-action" type="button" aria-label="Confirmar ${safeId}" data-action="confirmar" data-target-id="${safeId}">
              <i data-lucide="check"></i>
            </button>
            <button class="icon-action" type="button" aria-label="Rejeitar ${safeId}" data-action="rejeitar" data-target-id="${safeId}">
              <i data-lucide="x"></i>
            </button>
            <button class="icon-action" type="button" aria-label="Marcar ${safeId} como pendente" data-action="pendente" data-target-id="${safeId}">
              <i data-lucide="clock-3"></i>
            </button>
          </div>
        </td>
      `;
      targetRows.appendChild(row);
    });
  renderExecutiveInsights();
  updateReviewedCount();
  drawTerrainHeatmap();
  refreshIcons();
}

function updateReviewedCount() {
  const reviewed = targets.filter((target) => target.status !== "pendente").length;
  reviewedCount.textContent = `${reviewed} / ${targets.length}`;
}

function updateDatasetUI() {
  datasetName.textContent = `Dataset: ${datasetState.name}`;
  const coordHint =
    datasetState.coordinateMode === "geographic"
      ? "WGS84 (lat/lon)"
      : datasetState.coordinateMode === "local_utm"
        ? "projeção local/UTM"
        : "coordenadas demo";
  datasetSummary.textContent = `${datasetState.samples} amostras · ${datasetState.variables} variáveis · ${coordHint}`;
  document.querySelector("#integrityScore").textContent = `${datasetState.integrity}%`;
  document.querySelector("#outlierCount").textContent = String(datasetState.outliers);

  if (activeDatasetBadge) {
    activeDatasetBadge.textContent = datasetState.title || datasetState.name;
  }
  if (activeDatasetExtent) {
    if (mapMeta.geoBounds && mapMeta.geoBounds.widthKm > 0) {
      const w = Math.max(0.1, mapMeta.geoBounds.widthKm).toFixed(1);
      const h = Math.max(0.1, mapMeta.geoBounds.heightKm).toFixed(1);
      activeDatasetExtent.textContent = `${w} × ${h} km`;
    } else {
      activeDatasetExtent.textContent = coordHint;
    }
  }
}

function updatePipelineState(state) {
  document.querySelectorAll(".pipeline-step").forEach((step) => {
    step.classList.remove("active", "done");
  });

  const upload = document.querySelector('[data-step="upload"]');
  const analysis = document.querySelector('[data-step="analysis"]');
  const report = document.querySelector('[data-step="report"]');

  if (state === "uploaded") {
    upload.classList.add("done");
    analysis.classList.add("active");
    return;
  }

  if (state === "report") {
    upload.classList.add("done");
    analysis.classList.add("done");
    report.classList.add("active");
    return;
  }

  upload.classList.add("done");
  analysis.classList.add("active");
}

function updateScenario(nextScenario) {
  activeScenario = nextScenario;
  const data = scenarios[nextScenario];
  document.querySelector("#targetCount").textContent = String(data.targets);
  document.querySelector("#strongCount").textContent = String(data.strong);
  document.querySelector("#confidenceRange").textContent = data.confidence;
  drawProspectivityChart();
}

function setActivePresetButton(presetKey) {
  const mapButtons = {
    "crixas-model": loadCrixasModelButton,
    "crixas-anm": loadCrixasAnmButton,
    "goias-belt": loadGoiasBeltButton,
  };
  Object.entries(mapButtons).forEach(([key, button]) => {
    if (button) button.classList.toggle("active", key === presetKey);
  });
}

async function applyParsedDataset(name, profile, options = {}) {
  if (!profile || profile.ok === false) {
    showMapEmptyState({
      title: `Arquivo "${name}" incompatível`,
      reason: profile?.reason || "Arquivo sem linhas suficientes para a demo.",
      missingColumns: profile?.missingColumns || [],
      detectedHeaders: profile?.detectedHeaders || [],
    });
    showToast(profile?.reason || "Arquivo sem linhas suficientes para a demo.");
    return;
  }

  const mapped = dataParser.buildRealTargetsFromRows(profile.rows, profile.headers);
  if (!mapped || mapped.ok === false) {
    showMapEmptyState({
      title: `Colunas ausentes em "${name}"`,
      reason: mapped?.reason || "Não foi possível projetar as amostras deste arquivo.",
      missingColumns: mapped?.missingColumns || [],
      detectedHeaders: mapped?.detectedHeaders || profile.headers,
    });
    showToast("CSV sem colunas de coordenadas válidas (lat/lon ou x/y).");
    return;
  }

  hideMapEmptyState();
  const quality = dataParser.deriveDatasetQuality(profile);
  const title = options.title || name;
  const presetKey = options.presetKey || "custom";

  datasetState = {
    name,
    title,
    samples: profile.samples,
    variables: profile.variables,
    integrity: quality.integrity,
    outliers: Math.max(3, mapped.strongCount),
    coordinateMode: mapped.coordinateMode,
  };

  mapMeta.datasetTitle = title;
  mapMeta.presetKey = presetKey;
  mapMeta.coordinateMode = mapped.coordinateMode;
  mapMeta.geoBounds = mapped.geoBounds;
  selectedTargetId = mapped.topTargets[0]?.id || null;

  targets.splice(0, targets.length, ...mapped.topTargets);
  terrainHotspots.splice(0, terrainHotspots.length, ...mapped.topHotspots);
  samplePoints.splice(0, samplePoints.length, ...(mapped.meshPoints || []));
  scenarios.base.targets = Math.min(profile.samples, Math.max(mapped.topTargets.length, mapped.strongCount + 8));
  scenarios.base.strong = Math.max(1, mapped.strongCount);
  const scoresAsc = [...mapped.topTargets].map((t) => t.score).sort((a, b) => a - b);
  scenarios.base.confidence = `${scoresAsc[0]}% - ${scoresAsc.at(-1)}%`;

  setActivePresetButton(presetKey);
  updateDatasetUI();
  updateScenario(activeScenario);
  renderTargets();
  updatePipelineState("uploaded");
  if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.refreshData === "function") {
    window.OrenAISubsurfaceScene.refreshData();
  }
  reportCard.textContent = `${title} processado com coordenadas e variáveis reais: ${targets[0]?.id} lidera com score ${targets[0]?.score}% (${targets[0]?.factors.join(" / ")}).`;
  if (!options.silentToast) {
    showToast(`${title} importado e projetado nos mapas 2D/3D.`);
  }
}

async function handleFileUpload(file) {
  const text = await file.text();
  const profile = file.name.toLowerCase().endsWith(".json")
    ? dataParser.parseJsonProfile(text)
    : dataParser.parseCsvProfile(text);
  await applyParsedDataset(file.name, profile, { title: file.name, presetKey: "custom" });
}

async function loadPresetDataset(path, fileName, options = {}) {
  const res = await fetch(path);
  if (!res.ok) throw new Error("Falha ao carregar dataset");
  const text = await res.text();
  const profile = dataParser.parseCsvProfile(text);
  await applyParsedDataset(fileName, profile, options);
}

function runAnalysis() {
  analysisRuns += 1;
  runAnalysisButton.disabled = true;
  runAnalysisButton.innerHTML = '<i data-lucide="loader-circle"></i> Analisando';
  refreshIcons();
  showToast("MAPDA cruzando geoquímica, relevo e consistência espacial.");

  window.setTimeout(() => {
    const data = scenarios[activeScenario];
    data.trend = data.trend.map((value, index) => Math.min(96, value + (index > 4 ? 1 : 0)));
    targets.forEach((target, index) => {
      target.score = Math.min(96, target.score + (index < 3 ? 1 : 0));
    });
    updateScenario(activeScenario);
    renderTargets();
    updatePipelineState("report");
    reportCard.textContent = `Rodada ${analysisRuns} concluída: ${data.targets} alvos priorizados, ${data.strong} anomalias fortes e ${data.confidence} de confiança estimada.`;
    runAnalysisButton.disabled = false;
    runAnalysisButton.innerHTML = '<i data-lucide="sparkles"></i> Rodar análise';
    refreshIcons();
    showToast("Análise simulada concluída. Relatório pronto para revisão.");
  }, 900);
}

function buildReportText() {
  const data = scenarios[activeScenario];
  const confirmed = targets.filter((target) => target.status === "confirmado").length;
  const rejected = targets.filter((target) => target.status === "rejeitado").length;
  const pending = targets.filter((target) => target.status === "pendente").length;
  const topTarget = [...targets].sort((left, right) => right.score - left.score)[0];

  return [
    "OrenAI MAPDA Brief",
    "",
    `Dataset: ${datasetState.name}`,
    `Amostras: ${datasetState.samples}`,
    `Variáveis: ${datasetState.variables}`,
    `Integridade estimada: ${datasetState.integrity}%`,
    "",
    `Alvos priorizados: ${data.targets}`,
    `Anomalias fortes: ${data.strong}`,
    `Confiança MAPDA: ${data.confidence}`,
    `Principal alvo: ${topTarget.id} (${topTarget.region}) com score ${topTarget.score}%`,
    "",
    `Revisão humana: ${confirmed} confirmados, ${rejected} rejeitados, ${pending} pendentes.`,
    "Conclusão: demo simulada para apresentar como a OrenAI transforma dados geológicos dispersos em priorização de alvos com score, confiança e revisão técnica.",
  ].join("\n");
}

function populateReportDialog() {
  const data = scenarios[activeScenario];
  const topTargets = [...targets].sort((left, right) => right.score - left.score).slice(0, 3);
  const confirmed = targets.filter((target) => target.status === "confirmado").length;

  const topSummary = topTargets
    .map((target) => `${escapeHtml(target.id)} (${escapeHtml(target.region)}, ${escapeHtml(target.score)}%)`)
    .join(" · ");

  reportSummary.innerHTML = `
    <article>
      <span>Resumo</span>
      <p>${escapeHtml(data.targets)} alvos priorizados, ${escapeHtml(data.strong)} anomalias fortes e confiança estimada em ${escapeHtml(data.confidence)}. A tela usa dados do dataset ${escapeHtml(datasetState.title)}.</p>
    </article>
    <article>
      <span>Top 3 alvos</span>
      <p>${topSummary}</p>
    </article>
    <article>
      <span>Revisão HITL</span>
      <p>${escapeHtml(confirmed)} amostras confirmadas até agora. A decisão final continua com o geólogo, usando o modelo como apoio e não como verdade absoluta.</p>
    </article>
  `;
}

function openReport() {
  populateReportDialog();
  updatePipelineState("report");
  reportCard.textContent = "Relatório simulado aberto. Use o botão de download para mandar um resumo em texto junto com a demo.";
  if (typeof reportDialog.showModal === "function") {
    reportDialog.showModal();
  } else {
    showToast(buildReportText());
  }
  refreshIcons();
}

function downloadReport() {
  const blob = new Blob([buildReportText()], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "orenai-mapda-brief.txt";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

document.querySelectorAll(".scenario-option").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".scenario-option").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    updateScenario(button.dataset.scenario);
    showToast(`Cenário "${button.querySelector("span").textContent}" aplicado.`);
  });
});

document.querySelectorAll("[data-map-view]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-map-view]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    activeMapView = button.dataset.mapView;
    drawTerrainHeatmap();
    if (activeMapView === "surface" && activeSurfaceMode === "geo" && leafletMap) {
      window.setTimeout(() => leafletMap.resize(), 0);
    }
    showToast(activeMapView === "subsurface" ? "Subsolo 3D aberto." : "Superfície 2D aplicada.");
  });
});

document.querySelectorAll("[data-surface-mode]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-surface-mode]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    activeSurfaceMode = button.dataset.surfaceMode;
    drawTerrainHeatmap();
    if (activeSurfaceMode === "geo" && leafletMap) {
      window.setTimeout(() => leafletMap.resize(), 0);
    }
    showToast(activeSurfaceMode === "geo" ? "Mapa geográfico (OSM/Satélite) ativo." : "Canvas tático 2D ativo.");
  });
});

document.querySelectorAll("[data-basemap]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-basemap]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    activeBasemap = button.dataset.basemap;
    if (leafletMap) {
      leafletMap.setBasemap(activeBasemap, geoMapViewport, (msg) => showToast(msg));
    }
    showToast(activeBasemap === "satellite" ? "Camada Satélite aplicada." : "Camada OpenStreetMap aplicada.");
  });
});

if (mapEmptyState) {
  mapEmptyState.addEventListener("click", (event) => {
    const actionBtn = event.target.closest("button[data-empty-action]");
    if (!actionBtn) return;
    const action = actionBtn.dataset.emptyAction;
    if (action === "load-crixas") {
      loadPresetDataset("./demo-data/orenai-crixas-modelo-predicoes-real.csv", "orenai-crixas-modelo-predicoes-real.csv", {
        title: "Modelo Crixás (MAPDA)",
        presetKey: "crixas-model",
      }).catch(() => showToast("Não consegui carregar o Modelo Crixás."));
    } else if (action === "retry-upload") {
      fileInput.click();
    } else {
      hideMapEmptyState();
    }
  });
}

if (geoMapNotice) {
  geoMapNotice.addEventListener("click", (event) => {
    const actionBtn = event.target.closest("button[data-geo-notice]");
    if (!actionBtn) return;
    const action = actionBtn.dataset.geoNotice;
    if (action === "load-crixas") {
      loadPresetDataset("./demo-data/orenai-crixas-modelo-predicoes-real.csv", "orenai-crixas-modelo-predicoes-real.csv", {
        title: "Modelo Crixás (MAPDA)",
        presetKey: "crixas-model",
      }).catch(() => showToast("Não consegui carregar o Modelo Crixás."));
    } else if (action === "use-tactical") {
      activeSurfaceMode = "tactical";
      document.querySelectorAll("[data-surface-mode]").forEach((item) => {
        item.classList.toggle("active", item.dataset.surfaceMode === "tactical");
      });
      drawTerrainHeatmap();
    }
  });
}

document.querySelectorAll("[data-layer]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-layer]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    activeLayer = button.dataset.layer;
    drawTerrainHeatmap();
  });
});

document.querySelectorAll(".nav-item").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");

    if (button.dataset.view === "upload") {
      fileInput.click();
    } else if (button.dataset.view === "review") {
      document.querySelector("#review").scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (button.dataset.view === "report") {
      openReport();
    } else {
      document.querySelector(".page-header").scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
});

targetRows.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (button) {
    const target = targets.find((item) => item.id === button.dataset.targetId);
    if (!target) return;
    const statusByAction = {
      confirmar: "confirmado",
      rejeitar: "rejeitado",
      pendente: "pendente",
    };
    target.status = statusByAction[button.dataset.action];
    renderTargets();
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.refreshData === "function") {
      window.OrenAISubsurfaceScene.refreshData();
    }
    showToast(`${target.id} marcado como ${target.status}.`);
    return;
  }

  const row = event.target.closest("tr.target-row[data-target-id]");
  if (row) {
    focusTargetOnMap(row.dataset.targetId);
  }
});

targetRows.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" && event.key !== " ") return;
  if (event.target.closest("button")) return;
  const row = event.target.closest("tr.target-row[data-target-id]");
  if (row) {
    event.preventDefault();
    focusTargetOnMap(row.dataset.targetId);
  }
});

if (insightList) {
  insightList.addEventListener("click", (event) => {
    const card = event.target.closest("[data-focus-target]");
    if (card) {
      focusTargetOnMap(card.dataset.focusTarget);
    }
  });
  insightList.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const card = event.target.closest("[data-focus-target]");
    if (card) {
      event.preventDefault();
      focusTargetOnMap(card.dataset.focusTarget);
    }
  });
}

if (toggleMapLegendBtn) {
  toggleMapLegendBtn.addEventListener("click", () => {
    isLegendExpanded = !isLegendExpanded;
    updateLegendControl();
  });
}

document.querySelector("#uploadButton").addEventListener("click", () => {
  fileInput.click();
});

const loadCrixasModelButton = document.querySelector("#loadCrixasModelButton");
if (loadCrixasModelButton) {
  loadCrixasModelButton.addEventListener("click", () => {
    loadPresetDataset("./demo-data/orenai-crixas-modelo-predicoes-real.csv", "orenai-crixas-modelo-predicoes-real.csv", {
      title: "Modelo Crixás (MAPDA)",
      presetKey: "crixas-model",
    }).catch(() => {
      showToast("Não consegui carregar as predições do modelo MAPDA em Crixás.");
    });
  });
}

const loadCrixasAnmButton = document.querySelector("#loadCrixasAnmButton");
if (loadCrixasAnmButton) {
  loadCrixasAnmButton.addEventListener("click", () => {
    loadPresetDataset("./demo-data/orenai-crixas-anm-sgb-real.csv", "orenai-crixas-anm-sgb-real.csv", {
      title: "Crixás ANM/SGB",
      presetKey: "crixas-anm",
    }).catch(() => {
      showToast("Não consegui carregar o recorte ANM/SGB de Crixás.");
    });
  });
}

const loadGoiasBeltButton = document.querySelector("#loadGoiasBeltButton");
if (loadGoiasBeltButton) {
  loadGoiasBeltButton.addEventListener("click", () => {
    loadPresetDataset("./demo-data/orenai-goias-crixas-belt-real.csv", "orenai-goias-crixas-belt-real.csv", {
      title: "Faixa Goiás (SGB)",
      presetKey: "goias-belt",
    }).catch(() => {
      showToast("Não consegui carregar a geoquímica da Faixa Goiás/Crixás.");
    });
  });
}

fileInput.addEventListener("change", (event) => {
  const file = event.target.files[0];
  if (!file) return;
  handleFileUpload(file).catch(() => {
    showToast("Não consegui ler esse arquivo. Use CSV ou JSON simples.");
  });
});

document.querySelector("#dropZone").addEventListener("click", () => {
  fileInput.click();
});

runAnalysisButton.addEventListener("click", runAnalysis);
document.querySelector("#reportButton").addEventListener("click", openReport);
downloadReportButton.addEventListener("click", downloadReport);

document.querySelector("#resetButton").addEventListener("click", () => {
  targets.forEach((target) => {
    target.status = target.id === "AM-018" ? "confirmado" : target.id === "AM-007" ? "rejeitado" : "pendente";
  });
  renderTargets();
  updatePipelineState("uploaded");
  showToast("Revisão voltou ao estado inicial.");
});

window.addEventListener("resize", () => {
  resizeCanvases();
  if (leafletMap && activeMapView === "surface" && activeSurfaceMode === "geo") {
    leafletMap.resize();
  }
});
window.addEventListener("orenai:subsurface-ready", syncSubsurfaceScene);

updateDatasetUI();
updateScenario(activeScenario);
renderTargets();
refreshIcons();
resizeCanvases();

loadPresetDataset("./demo-data/orenai-crixas-modelo-predicoes-real.csv", "orenai-crixas-modelo-predicoes-real.csv", {
  title: "Modelo Crixás (MAPDA)",
  presetKey: "crixas-model",
  silentToast: true,
}).catch(() => {
  // Keep in-memory fallback demo when opened without an HTTP server.
});

if (window.location.hash === "#report") {
  window.setTimeout(openReport, 0);
} else if (window.location.hash === "#subsurface") {
  activeMapView = "subsurface";
  document.querySelectorAll("[data-map-view]").forEach((button) => {
    button.classList.toggle("active", button.dataset.mapView === activeMapView);
  });
  document.querySelector("#heatmap").scrollIntoView({ block: "start" });
  drawTerrainHeatmap();
} else if (window.location.hash === "#heatmap") {
  document.querySelector("#heatmap").scrollIntoView({ block: "start" });
}
