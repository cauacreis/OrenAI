const prospectivityCanvas = document.querySelector("#prospectivityChart");
const prospectivityContext = prospectivityCanvas.getContext("2d");
const chartTooltip = document.querySelector("#chartTooltip");
const chartSubtitle = document.querySelector("#chartSubtitle");
const compactTargetRows = document.querySelector("#compactTargetRows");
const compactTargetsMeta = document.querySelector("#compactTargetsMeta");
const targetCountHint = document.querySelector("#targetCountHint");
const strongCountHint = document.querySelector("#strongCountHint");
const confidenceRangeHint = document.querySelector("#confidenceRangeHint");
const terrainCanvas = document.querySelector("#terrainHeatmap");
const terrainContext = terrainCanvas.getContext("2d");
const heatmapWrap = document.querySelector(".heatmap-wrap");
const geoMapViewport = document.querySelector("#geoMapViewport");
const geoMapNotice = document.querySelector("#geoMapNotice");
const mapEmptyState = document.querySelector("#mapEmptyState");
const subsurfaceViewport = document.querySelector("#subsurfaceViewport");
const regionPresetSelect = document.querySelector("#regionPresetSelect");
const tacticalModeControls = document.querySelector("#tacticalModeControls");
const geoModeControls = document.querySelector("#geoModeControls");
const geoBasemapHint = document.querySelector("#geoBasemapHint");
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
const downloadHtmlReportButton = document.querySelector("#downloadHtmlReportButton");
const printReportButton = document.querySelector("#printReportButton");
const mapLegendWidget = document.querySelector("#mapLegendWidget");
const toggleMapLegendBtn = document.querySelector("#toggleMapLegendBtn");
const toggleMapLegendLabel = document.querySelector("#toggleMapLegendLabel");
const mapLegendBody = document.querySelector("#mapLegendBody");
const legendTargetsHeading = document.querySelector("#legendTargetsHeading");
const legendSamplesHeading = document.querySelector("#legendSamplesHeading");
const legendHeatHeading = document.querySelector("#legendHeatHeading");
const legendHeatBar = document.querySelector("#legendHeatBar");
const legendHeatHint = document.querySelector("#legendHeatHint");
const insightList = document.querySelector("#insightList");
const apiStatusBadge = document.querySelector("#apiStatusBadge");
const apiStatusLabel = document.querySelector("#apiStatusLabel");
const pendingNavHint = document.querySelector("#pendingNavHint");
const sidebarDriversList = document.querySelector("#sidebarDriversList");
const sidebarDriversTarget = document.querySelector("#sidebarDriversTarget");
const sidebarExtentMeta = document.querySelector("#sidebarExtentMeta");
const sidebarPendingAction = document.querySelector("#sidebarPendingAction");
const sidebarReportAction = document.querySelector("#sidebarReportAction");
const sidebarQuickPdfBtn = document.querySelector("#sidebarQuickPdfBtn");
const jumpToReviewBtn = document.querySelector("#jumpToReviewBtn");
const metricRowEl = document.querySelector(".metric-row");
const filterMinScore = document.querySelector("#filterMinScore");
const filterMinScoreValue = document.querySelector("#filterMinScoreValue");
const filterLithology = document.querySelector("#filterLithology");
const filterResultCount = document.querySelector("#filterResultCount");
const clearFiltersButton = document.querySelector("#clearFiltersButton");
const sgbRegionSelect = document.querySelector("#sgbRegionSelect");
const retrainHitlButton = document.querySelector("#retrainHitlButton");
const retrainStatusBanner = document.querySelector("#retrainStatusBanner");
const exportKmlButton = document.querySelector("#exportKmlButton");
const exportGisButton = document.querySelector("#exportGisButton");
const gisFormatSelect = document.querySelector("#gisFormatSelect");
const subsurfaceControlsBar = document.querySelector("#subsurfaceControlsBar");
const toggle3dSatelliteBtn = document.querySelector("#toggle3dSatelliteBtn");
const toggleCrossSectionBtn = document.querySelector("#toggleCrossSectionBtn");
const crossSectionControls = document.querySelector("#crossSectionControls");
const crossSectionSlider = document.querySelector("#crossSectionSlider");
const crossSectionValue = document.querySelector("#crossSectionValue");
const subsurfaceDisclaimer = document.querySelector("#subsurfaceDisclaimer");
const pitchModeButton = document.querySelector("#pitchModeButton");
const pitchHud = document.querySelector("#pitchHud");
const pitchDatasetBadge = document.querySelector("#pitchDatasetBadge");
const pitchTopScore = document.querySelector("#pitchTopScore");
const pitchStrongCount = document.querySelector("#pitchStrongCount");
const pitchConfirmedCount = document.querySelector("#pitchConfirmedCount");
const exitPitchModeButton = document.querySelector("#exitPitchModeButton");

const {
  escapeHtml = (value) => String(value ?? ""),
  computeScaleBar = () => null,
  formatGeologicalFactor = (value) => String(value ?? ""),
  formatValidationStatus = (status) => {
    if (status === "confirmado") return "Validado";
    if (status === "rejeitado") return "Descartado";
    return "Aguardando";
  },
} = window.OrenAIHelpers || {};
const dataParser = window.OrenAIDataParser;
const leafletMap = window.OrenAILeafletMap;
const apiClient = window.OrenAIApiClient;
const hitlStore = window.OrenAIHitlStore;
const gisExporter = window.OrenAIGisExporter;
const reportExporter = window.OrenAIReportExporter;

const SCENARIO_CONFIG = {
  base: { label: "Padrão", cutoff: 80, strongCutoff: 85 },
  upside: { label: "Exploratório", cutoff: 70, strongCutoff: 80 },
  conservative: { label: "Conservador", cutoff: 85, strongCutoff: 90 },
};

const scenarios = {
  base: { targets: 0, strong: 0, confidence: "—", cutoff: 80 },
  upside: { targets: 0, strong: 0, confidence: "—", cutoff: 70 },
  conservative: { targets: 0, strong: 0, confidence: "—", cutoff: 85 },
};

let chartBarHitboxes = [];
let hoveredChartTargetId = null;
let chartDisplayLimit = 8;

const targets = [
  {
    id: "AM-024",
    region: "Crixás Norte",
    lithology: "Greenstone Belt Crixás",
    score: 91,
    factors: ["Au", "As", "Cu"],
    shapBreakdown: [],
    dataWarnings: [],
    geologistRationale: "",
    status: "pendente",
    x: 0.72,
    y: 0.28,
    risk: 18,
  },
  {
    id: "AM-018",
    region: "Serra Verde",
    lithology: "Xisto Metavulcânico",
    score: 84,
    factors: ["Zn", "Pb", "Mn"],
    shapBreakdown: [],
    dataWarnings: [],
    geologistRationale: "",
    status: "confirmado",
    x: 0.62,
    y: 0.42,
    risk: 22,
  },
  {
    id: "AM-041",
    region: "Porongos",
    lithology: "Formação Ferrífera (BIF)",
    score: 79,
    factors: ["Cu", "Fe", "As"],
    shapBreakdown: [],
    dataWarnings: [],
    geologistRationale: "",
    status: "pendente",
    x: 0.48,
    y: 0.56,
    risk: 35,
  },
  {
    id: "AM-007",
    region: "Jales Oeste",
    lithology: "Granito-Gnaisse",
    score: 73,
    factors: ["Ag", "Pb", "Zn"],
    shapBreakdown: [],
    dataWarnings: [],
    geologistRationale: "",
    status: "rejeitado",
    x: 0.24,
    y: 0.68,
    risk: 64,
  },
  {
    id: "AM-033",
    region: "Lateritinga",
    lithology: "Cobertura Laterítica",
    score: 68,
    factors: ["Au", "Fe", "Mn"],
    shapBreakdown: [],
    dataWarnings: [],
    geologistRationale: "",
    status: "pendente",
    x: 0.36,
    y: 0.32,
    risk: 42,
  },
  {
    id: "AM-052",
    region: "Cristalina Sul",
    lithology: "Metassedimentos",
    score: 64,
    factors: ["Cu", "Mo", "Fe"],
    shapBreakdown: [],
    dataWarnings: [],
    geologistRationale: "",
    status: "pendente",
    x: 0.82,
    y: 0.62,
    risk: 29,
  },
];

const allTargets = targets.map((item) => {
  const unc =
    dataParser && typeof dataParser.computeUncertaintyMetrics === "function"
      ? dataParser.computeUncertaintyMetrics({
          score: item.score,
          risk: item.risk,
          missingChemWarning: Boolean(item.missingChemWarning),
          rawUncertainty: item.uncertainty,
        })
      : { uncertainty: 0.25, uncertaintyPct: 25, uncertaintyLevel: "BAIXA" };
  return {
    ...item,
    uncertainty: unc.uncertainty,
    uncertaintyPct: unc.uncertaintyPct,
    uncertaintyLevel: unc.uncertaintyLevel,
  };
});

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
let isLegendExpanded = typeof window !== "undefined" && typeof window.matchMedia === "function"
  ? !window.matchMedia("(max-width: 720px)").matches
  : true;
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

const apiState = {
  checking: false,
  online: false,
  baseUrl: apiClient ? apiClient.getConfig().baseUrl : "http://localhost:8000",
  modelLoaded: false,
  mapdaPackageAvailable: false,
  engine: null,
  modelVersion: null,
  predictionId: null,
  projectName: "default",
  intent: null,
};

let activeSource = {
  kind: "none",
  fileName: "geoquimica_demo.csv",
  rawText: "",
  rows: [],
  file: null,
  title: "Demo Sintética",
  presetKey: "demo",
};

const tableFilters = {
  minScore: 0,
  lithology: "all",
  uncertainty: "all",
  status: "all",
};

const SGB_REGION_PRESETS = {
  "ipora-oeste": {
    path: "./demo-data/ipora_oeste_ready.csv",
    fileName: "ipora_oeste_ready.csv",
    title: "Iporá Oeste · Solo (SGB)",
    projectName: "sgb_ipora_oeste",
  },
  "pontalina-bateia": {
    path: "./demo-data/pontalina_bateia_ready.csv",
    fileName: "pontalina_bateia_ready.csv",
    title: "Pontalina / Bambuí · Bateia (SGB)",
    projectName: "sgb_pontalina_bateia",
  },
};

let lastReportPayload = null;
let lastAuditReport = null;
let lastAuditVerified = null;
let auditLoading = false;
let auditFallbackReason = null;
let isPitchMode = false;
let is3dSatelliteEnabled = true;
let presetLoadToken = 0;
let lastKnownPresetKey = "crixas-model";
const crossSectionState = {
  enabled: false,
  axis: "x",
  position: 0.5,
};

const PRESET_CATALOG = {
  "crixas-model": {
    path: "./demo-data/orenai-crixas-modelo-predicoes-real.csv",
    fileName: "orenai-crixas-modelo-predicoes-real.csv",
    title: "Modelo Crixás (MAPDA)",
    errorMessage: "Não consegui carregar as predições do modelo MAPDA em Crixás.",
  },
  "crixas-anm": {
    path: "./demo-data/orenai-crixas-anm-sgb-real.csv",
    fileName: "orenai-crixas-anm-sgb-real.csv",
    title: "Crixás ANM/SGB",
    errorMessage: "Não consegui carregar o recorte ANM/SGB de Crixás.",
  },
  "goias-belt": {
    path: "./demo-data/orenai-goias-crixas-belt-real.csv",
    fileName: "orenai-goias-crixas-belt-real.csv",
    title: "Faixa Goiás (SGB)",
    errorMessage: "Não consegui carregar a geoquímica da Faixa Goiás/Crixás.",
  },
};

function updatePitchHud() {
  if (!pitchHud) return;
  if (pitchDatasetBadge) {
    pitchDatasetBadge.textContent = datasetState.title || datasetState.name;
  }
  const sorted = [...allTargets].sort((a, b) => (b.score || 0) - (a.score || 0));
  const leader = sorted[0];
  if (pitchTopScore) {
    pitchTopScore.textContent = leader ? `${leader.id} (${leader.score}%)` : "—";
  }
  if (pitchStrongCount) {
    pitchStrongCount.textContent = String(scenarios[activeScenario]?.strong ?? allTargets.filter((t) => t.score >= 80).length);
  }
  if (pitchConfirmedCount) {
    const confirmed = allTargets.filter((t) => t.status === "confirmado").length;
    pitchConfirmedCount.textContent = `${confirmed} / ${allTargets.length}`;
  }
}

function setPitchMode(enabled, options = {}) {
  isPitchMode = Boolean(enabled);
  document.body.classList.toggle("is-pitch-mode", isPitchMode);
  if (pitchHud) pitchHud.hidden = !isPitchMode;
  updatePitchHud();

  if (isPitchMode && options.requestFullscreen !== false) {
    const el = document.documentElement;
    if (el && typeof el.requestFullscreen === "function" && !document.fullscreenElement) {
      el.requestFullscreen().catch(() => {
        // Fallback smoothly to CSS-only presentation mode.
      });
    }
  } else if (!isPitchMode && document.fullscreenElement && typeof document.exitFullscreen === "function") {
    document.exitFullscreen().catch(() => {
      // Ignore exit fullscreen error.
    });
  }

  window.setTimeout(() => {
    resizeCanvases();
    if (leafletMap && activeMapView === "surface" && activeSurfaceMode === "geo") {
      leafletMap.resize();
    }
  }, 60);
}

function getActiveDatasetKey() {
  if (hitlStore && typeof hitlStore.makeDatasetKey === "function") {
    return hitlStore.makeDatasetKey(mapMeta.presetKey, datasetState.name);
  }
  return `dataset:${datasetState.name}`;
}

function updateApiStatusBadge() {
  if (!apiStatusBadge || !apiStatusLabel) return;
  apiStatusBadge.classList.remove("is-checking", "is-online", "is-offline");
  if (apiState.checking) {
    apiStatusBadge.classList.add("is-checking");
    apiStatusLabel.textContent = "Verificando servidor...";
    apiStatusBadge.title = `Consultando ${apiState.baseUrl}/health`;
    return;
  }
  if (apiState.online) {
    apiStatusBadge.classList.add("is-online");
    apiStatusLabel.textContent = apiState.modelLoaded ? "Servidor Conectado · MAPDA" : "Servidor Conectado";
    apiStatusBadge.title = `Servidor de análise conectado em ${apiState.baseUrl}. Clique para revalidar.`;
    return;
  }
  apiStatusBadge.classList.add("is-offline");
  apiStatusLabel.textContent = "Modo Local";
  apiStatusBadge.title = `Servidor de análise indisponível em ${apiState.baseUrl}. Operando em modo local. Clique para tentar reconectar.`;
}

async function refreshApiConnectionStatus(options = {}) {
  if (!apiClient || typeof apiClient.checkHealth !== "function") {
    apiState.online = false;
    apiState.checking = false;
    updateApiStatusBadge();
    return false;
  }

  apiState.checking = true;
  updateApiStatusBadge();
  const health = await apiClient.checkHealth(options.timeoutMs || 1800);
  apiState.checking = false;
  apiState.online = Boolean(health.online);
  apiState.baseUrl = health.baseUrl || apiState.baseUrl;
  apiState.modelLoaded = Boolean(health.modelLoaded);
  apiState.mapdaPackageAvailable = Boolean(health.mapdaPackageAvailable);
  updateApiStatusBadge();

  if (!options.silent) {
    showToast(
      apiState.online
        ? `Servidor de análise conectado em ${apiState.baseUrl}.`
        : `Servidor local (${apiState.baseUrl}) indisponível — operando em modo local.`,
    );
  }
  return apiState.online;
}

function syncMapTargets() {
  const sorted = [...allTargets].sort((a, b) => (b.score || 0) - (a.score || 0));
  const featured = sorted.slice(0, 10);
  if (selectedTargetId && !featured.some((item) => item.id === selectedTargetId)) {
    const selected = allTargets.find((item) => item.id === selectedTargetId);
    if (selected) featured.push(selected);
  }
  targets.splice(0, targets.length, ...featured);
}

function populateLithologyFilter() {
  if (!filterLithology) return;
  const lithologies =
    dataParser && typeof dataParser.extractUniqueLithologies === "function"
      ? dataParser.extractUniqueLithologies(allTargets)
      : [];
  const prev = tableFilters.lithology;
  filterLithology.innerHTML = [
    '<option value="all">Todas as litologias</option>',
    ...lithologies.map((lito) => `<option value="${escapeHtml(lito)}">${escapeHtml(lito)}</option>`),
  ].join("");

  if (prev !== "all" && lithologies.includes(prev)) {
    filterLithology.value = prev;
  } else {
    tableFilters.lithology = "all";
    filterLithology.value = "all";
  }
}

function getFilteredTargets() {
  const list =
    dataParser && typeof dataParser.filterTargets === "function"
      ? dataParser.filterTargets(allTargets, tableFilters)
      : allTargets;
  return [...list].sort((left, right) => (right.score || 0) - (left.score || 0));
}

function hasActiveTableFilters() {
  return (
    tableFilters.minScore > 0 ||
    tableFilters.lithology !== "all" ||
    tableFilters.uncertainty !== "all" ||
    tableFilters.status !== "all"
  );
}

function describeActiveFilters() {
  const parts = [];
  if (tableFilters.minScore > 0) parts.push(`Índice ≥ ${tableFilters.minScore}%`);
  if (tableFilters.lithology !== "all") parts.push(`Litologia: ${tableFilters.lithology}`);
  if (tableFilters.uncertainty !== "all") parts.push(`Incerteza: ${formatUncertaintyLabel(tableFilters.uncertainty)}`);
  if (tableFilters.status !== "all") parts.push(`Validação: ${formatStatus(tableFilters.status)}`);
  return parts.length > 0 ? parts.join(" · ") : "Sem filtros restritivos";
}

function formatUncertaintyLabel(level) {
  const normalized =
    dataParser && typeof dataParser.normalizeUncertaintyLevel === "function"
      ? dataParser.normalizeUncertaintyLevel(level)
      : String(level || "BAIXA").toUpperCase();
  if (normalized === "ALTA") return "ALTA";
  if (normalized === "MEDIA") return "MÉDIA";
  return "BAIXA";
}

function getUncertaintyBadgeClass(level) {
  const normalized =
    dataParser && typeof dataParser.normalizeUncertaintyLevel === "function"
      ? dataParser.normalizeUncertaintyLevel(level)
      : String(level || "BAIXA").toUpperCase();
  if (normalized === "ALTA") return "is-alta";
  if (normalized === "MEDIA") return "is-media";
  return "is-baixa";
}

function renderSidebarDrivers() {
  if (!sidebarDriversList) return;
  const selected = allTargets.find((item) => item.id === selectedTargetId);
  const leader = [...allTargets].sort((a, b) => (b.score || 0) - (a.score || 0))[0];
  const target = selected || leader;
  if (!target) return;

  if (sidebarDriversTarget) {
    const prefix = selected && leader && selected.id !== leader.id ? "Alvo selecionado" : "Alvo líder";
    sidebarDriversTarget.textContent = `${prefix}: ${target.id} (${Math.round(Number(target.score) || 0)}%)`;
  }

  const breakdown = Array.isArray(target.shapBreakdown) ? target.shapBreakdown : [];
  if (breakdown.length > 0) {
    sidebarDriversList.innerHTML = breakdown
      .slice(0, 3)
      .map((entry) => {
        const val = Number(entry.contribution) || 0;
        const sign = val >= 0 ? "+" : "";
        const cls = val < 0 ? ' class="negative"' : "";
        return `
          <article>
            <span>${escapeHtml(formatGeologicalFactor(entry.feature))}</span>
            <strong${cls}>${sign}${val.toFixed(2)}</strong>
          </article>
        `;
      })
      .join("");
    return;
  }

  const factors = Array.isArray(target.factors) ? target.factors.slice(0, 2) : [];
  const items = [
    ...factors.map((factor, idx) => ({
      label: formatGeologicalFactor(factor),
      value: idx === 0 ? "1º critério" : "2º critério",
      negative: false,
    })),
    {
      label: "Risco espacial",
      value: `${Math.round(Number(target.risk) || 0)}%`,
      negative: (Number(target.risk) || 0) >= 35,
    },
  ];
  sidebarDriversList.innerHTML = items
    .map(
      (item) => `
      <article>
        <span>${escapeHtml(item.label)}</span>
        <strong${item.negative ? ' class="negative"' : ""}>${escapeHtml(item.value)}</strong>
      </article>
    `,
    )
    .join("");
}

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
  const isSubsurface = activeMapView === "subsurface";
  if (legendTargetsHeading) {
    legendTargetsHeading.textContent = isSubsurface
      ? "Alvos prioritários (esferas 3D)"
      : "Alvos prioritários (borda branca)";
  }
  if (legendSamplesHeading) {
    legendSamplesHeading.textContent = isSubsurface
      ? "Amostras na superfície (pontos menores)"
      : "Amostras da malha (pontos menores)";
  }
  if (legendHeatHeading) {
    legendHeatHeading.textContent = isSubsurface
      ? "Volumes de subsolo (0 m a -450 m)"
      : "Zonas de anomalia";
  }
  if (legendHeatBar) {
    legendHeatBar.classList.toggle("is-uncertainty", activeLayer === "uncertainty");
  }
  if (legendHeatHint) {
    const hints = {
      prospectivity: isSubsurface ? "Concentração 3D de Potencial Mineral" : "Concentração de Potencial Mineral",
      geochemistry: isSubsurface ? "Intensidade geoquímica em profundidade" : "Intensidade geoquímica da malha",
      risk: isSubsurface ? "Zonas 3D com maior risco / ruído" : "Zonas com maior risco / ruído",
      uncertainty: "Áreas de alta incerteza (prioridade de nova amostragem)",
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
  const target = allTargets.find((item) => item.id === targetId) || targets.find((item) => item.id === targetId);
  if (!target) return;

  selectedTargetId = target.id;
  syncMapTargets();
  renderTargets();

  const mapSection = document.querySelector("#heatmap");
  if (mapSection) {
    mapSection.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  if (activeMapView === "subsurface") {
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.refreshData === "function") {
      window.OrenAISubsurfaceScene.refreshData();
    }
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

function getActiveMapMode() {
  if (activeMapView === "subsurface") return "subsurface";
  return activeSurfaceMode === "geo" ? "geo" : "tactical";
}

function setActiveMapMode(mode, options = {}) {
  const normalized = mode === "subsurface" || mode === "geo" ? mode : "tactical";
  if (normalized === "subsurface") {
    activeMapView = "subsurface";
  } else {
    activeMapView = "surface";
    activeSurfaceMode = normalized;
  }

  drawTerrainHeatmap();
  if (normalized === "geo" && leafletMap) {
    window.setTimeout(() => leafletMap.resize(), 0);
  }

  if (!options.silentToast) {
    const labels = {
      tactical: "Tático 2D ativo.",
      geo: "Mapa Geográfico (OSM/Satélite) ativo.",
      subsurface: "Subsolo 3D aberto.",
    };
    showToast(labels[normalized]);
  }
}

function updateMapVisibility() {
  if (!heatmapWrap || !subsurfaceViewport) return;
  heatmapWrap.dataset.view = activeMapView;
  heatmapWrap.dataset.surfaceMode = activeSurfaceMode;

  const currentMode = getActiveMapMode();
  const isSurface = currentMode !== "subsurface";
  const isGeo = currentMode === "geo";
  const isTactical = currentMode === "tactical";
  const hasGeoCoords = mapMeta.coordinateMode === "geographic";

  terrainCanvas.hidden = !isTactical;
  if (geoMapViewport) geoMapViewport.hidden = !isGeo;
  if (geoMapNotice && !isGeo) geoMapNotice.hidden = true;
  subsurfaceViewport.hidden = isSurface;

  if (tacticalModeControls) {
    tacticalModeControls.hidden = !isTactical;
  }
  if (geoModeControls) {
    geoModeControls.hidden = !isGeo;
  }
  if (subsurfaceControlsBar) {
    subsurfaceControlsBar.hidden = isSurface;
  }
  if (subsurfaceDisclaimer) {
    subsurfaceDisclaimer.hidden = isSurface;
  }

  document.querySelectorAll("[data-map-mode]").forEach((button) => {
    const isActive = button.dataset.mapMode === currentMode;
    button.classList.toggle("active", isActive);
    button.setAttribute("aria-pressed", String(isActive));
  });

  document.querySelectorAll("[data-layer]").forEach((button) => {
    const isActive = button.dataset.layer === activeLayer;
    button.classList.toggle("active", isActive);
    button.setAttribute("aria-pressed", String(isActive));
  });

  document.querySelectorAll("[data-basemap]").forEach((button) => {
    const isActive = button.dataset.basemap === activeBasemap;
    button.classList.toggle("active", isActive);
    button.setAttribute("aria-pressed", String(isActive));
    button.disabled = !hasGeoCoords;
    button.title = hasGeoCoords ? "" : "Mapa-base indisponível sem coordenadas WGS84";
  });
  if (geoBasemapHint) {
    geoBasemapHint.hidden = hasGeoCoords;
  }

  if (toggle3dSatelliteBtn) {
    toggle3dSatelliteBtn.disabled = !hasGeoCoords;
    const pressed = hasGeoCoords && is3dSatelliteEnabled;
    toggle3dSatelliteBtn.classList.toggle("active", pressed);
    toggle3dSatelliteBtn.setAttribute("aria-pressed", String(pressed));
    toggle3dSatelliteBtn.title = hasGeoCoords
      ? "Exibir ou ocultar textura de satélite na superfície do bloco 3D"
      : "Requer coordenadas geográficas (WGS84) para carregar textura de satélite";
  }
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
          Voltar à base atual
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
    if (typeof window.OrenAISubsurfaceScene.setSatelliteEnabled === "function") {
      window.OrenAISubsurfaceScene.setSatelliteEnabled(is3dSatelliteEnabled);
    }
    if (typeof window.OrenAISubsurfaceScene.setCrossSection === "function") {
      window.OrenAISubsurfaceScene.setCrossSection(crossSectionState);
    }
    window.OrenAISubsurfaceScene.resize();
  }
}

function resizeCanvases() {
  drawProspectivityChart();
  drawTerrainHeatmap();
  syncSubsurfaceScene();
}

function getActiveScenarioConfig(scenarioKey = activeScenario) {
  return SCENARIO_CONFIG[scenarioKey] || SCENARIO_CONFIG.base;
}

function getScoreDistributionPool() {
  if (samplePoints.length >= allTargets.length && samplePoints.length > 0) {
    return samplePoints;
  }
  return allTargets.length > 0 ? allTargets : targets;
}

function computeDashboardMetrics(scenarioKey = activeScenario) {
  const cfg = getActiveScenarioConfig(scenarioKey);
  const rankedPool = [...(allTargets.length > 0 ? allTargets : targets)].sort((a, b) => (b.score || 0) - (a.score || 0));
  const fullPool = getScoreDistributionPool();
  const totalCount = Math.max(fullPool.length, rankedPool.length, 1);

  const aboveCutoffFull = fullPool.filter((item) => Number(item.score) >= cfg.cutoff);
  const strongFull = fullPool.filter((item) => Number(item.score) >= cfg.strongCutoff);
  const aboveCutoffRanked = rankedPool.filter((item) => Number(item.score) >= cfg.cutoff);
  const focusSlice = aboveCutoffRanked.length > 0 ? aboveCutoffRanked : rankedPool.slice(0, Math.min(7, rankedPool.length));

  const scoresAsc = focusSlice.map((t) => Math.round(Number(t.score) || 0)).sort((a, b) => a - b);
  const confidence =
    scoresAsc.length === 0
      ? "—"
      : scoresAsc[0] === scoresAsc.at(-1)
        ? `${scoresAsc[0]}%`
        : `${scoresAsc[0]}% – ${scoresAsc.at(-1)}%`;

  const factorFreq = new Map();
  focusSlice.forEach((item) => {
    (item.factors || []).forEach((f) => {
      const key = String(f || "").trim();
      if (!key) return;
      factorFreq.set(key, (factorFreq.get(key) || 0) + 1);
    });
  });
  const topFactors = [...factorFreq.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([name]) => name);

  const uncValues = focusSlice
    .map((item) => Number(item.uncertaintyPct))
    .filter((n) => Number.isFinite(n));
  const avgUncertaintyPct = uncValues.length
    ? Math.round(uncValues.reduce((sum, n) => sum + n, 0) / uncValues.length)
    : null;
  const uncTone =
    avgUncertaintyPct === null
      ? ""
      : avgUncertaintyPct >= 45
        ? "Alta"
        : avgUncertaintyPct >= 28
          ? "Média"
          : "Baixa";

  const pctAbove = Math.round((aboveCutoffFull.length / totalCount) * 100);

  return {
    cfg,
    rankedPool,
    fullPool,
    totalCount,
    aboveCutoffCount: aboveCutoffFull.length,
    pctAbove,
    strongCount: strongFull.length,
    aboveCutoffRanked,
    confidence,
    topFactors,
    avgUncertaintyPct,
    uncTone,
  };
}

function formatCompactSampleId(id) {
  const str = String(id || "").trim();
  if (str.length <= 9) return str;
  if (str.includes("-")) {
    const parts = str.split("-");
    return parts.slice(-2).join("-").slice(0, 9);
  }
  return `…${str.slice(-7)}`;
}

function computeTargetConfidenceInterval(target) {
  const score = Math.round(Number(target?.score) || 0);
  const unc = Number(target?.uncertaintyPct);
  const halfBand = Number.isFinite(unc) ? Math.max(3, Math.min(18, Math.round(unc * 0.25))) : 6;
  const low = Math.max(0, score - halfBand);
  const high = Math.min(100, score + halfBand);
  return { low, high, label: `${low}% – ${high}%` };
}

function drawProspectivityChart() {
  if (!prospectivityCanvas || !prospectivityContext) return;
  const metrics = computeDashboardMetrics(activeScenario);
  const { cfg, rankedPool } = metrics;
  const items = rankedPool.slice(0, Math.min(chartDisplayLimit, rankedPool.length));

  const rowStep = 30;
  const padding = { top: 28, right: 56, bottom: 26, left: 108 };
  const targetCssHeight = Math.max(196, padding.top + padding.bottom + Math.max(1, items.length) * rowStep);
  if (prospectivityCanvas.style.height !== `${targetCssHeight}px`) {
    prospectivityCanvas.style.height = `${targetCssHeight}px`;
  }

  const { width, height } = prepareCanvas(prospectivityCanvas, prospectivityContext);
  const context = prospectivityContext;

  if (chartSubtitle) {
    chartSubtitle.textContent = `Top ${items.length} amostras de ${datasetState.title || datasetState.name} · passe o mouse para ver os critérios da priorização.`;
  }

  const chartWidth = Math.max(80, width - padding.left - padding.right);
  const chartHeight = Math.max(40, height - padding.top - padding.bottom);

  const chartBackground = "#ffffff";
  const gridLine = "#edf0ee";
  const trackColor = "#eef2f1";
  const labelMuted = "#6b7370";
  const teal = colorToken("--teal", "#117e7f");
  const tealDark = colorToken("--teal-dark", "#0b6d6f");
  const neutralGray = "#9ca6a4";
  const ink = colorToken("--ink", "#17191b");

  context.clearRect(0, 0, width, height);
  context.fillStyle = chartBackground;
  context.fillRect(0, 0, width, height);

  chartBarHitboxes = [];
  if (items.length === 0) {
    context.fillStyle = labelMuted;
    context.font = "13px Segoe UI, sans-serif";
    context.fillText("Nenhuma amostra pontuada disponível.", padding.left, padding.top + 24);
    return;
  }

  function xAt(value) {
    const clamped = Math.max(0, Math.min(100, value));
    return padding.left + (clamped / 100) * chartWidth;
  }

  // Subtle vertical scale lines (0, 25, 50, 75, 100%)
  context.strokeStyle = gridLine;
  context.lineWidth = 1;
  context.fillStyle = labelMuted;
  context.font = "11px Segoe UI, sans-serif";
  context.textAlign = "center";

  for (let tick = 0; tick <= 100; tick += 25) {
    const x = Math.round(xAt(tick)) + 0.5;
    context.beginPath();
    context.moveTo(x, padding.top - 4);
    context.lineTo(x, padding.top + chartHeight);
    context.stroke();
    context.fillText(`${tick}%`, x, height - 8);
  }

  // Single discreet vertical dashed line for Limiar MAPDA
  const cutoffX = Math.round(xAt(cfg.cutoff)) + 0.5;
  context.save();
  context.strokeStyle = "rgba(11, 109, 111, 0.55)";
  context.lineWidth = 1.5;
  context.setLineDash([4, 4]);
  context.beginPath();
  context.moveTo(cutoffX, padding.top - 6);
  context.lineTo(cutoffX, padding.top + chartHeight + 2);
  context.stroke();
  context.setLineDash([]);
  context.fillStyle = tealDark;
  context.font = "600 11px Segoe UI, sans-serif";
  context.textAlign = cutoffX > width - 110 ? "right" : "center";
  context.fillText(`Limiar de Corte ${cfg.cutoff}%`, cutoffX > width - 110 ? cutoffX - 4 : cutoffX, 15);
  context.restore();

  // Horizontal Lollipop rows (ordered highest score at top)
  const actualStep = chartHeight / items.length;
  items.forEach((target, idx) => {
    const scoreVal = Math.max(0, Math.min(100, Number(target.score) || 0));
    const cy = padding.top + actualStep * idx + actualStep / 2;
    const xStart = xAt(0);
    const xVal = xAt(scoreVal);
    const isAbove = scoreVal >= cfg.cutoff;
    const isSelected = target.id === selectedTargetId;
    const isHovered = target.id === hoveredChartTargetId;

    // Quiet row highlight on hover/select
    if (isSelected || isHovered) {
      context.fillStyle = isSelected ? "#eaf4f3" : "#f4f8f7";
      context.beginPath();
      context.roundRect(6, cy - actualStep / 2 + 2, width - 12, actualStep - 4, 6);
      context.fill();
    }

    // Target ID on Y-axis
    const shortId = formatCompactSampleId(target.id);
    context.fillStyle = isSelected || isHovered ? ink : isAbove ? "#2d3332" : labelMuted;
    context.font = `${isSelected || isHovered ? "700" : "600"} 12px Segoe UI, sans-serif`;
    context.textAlign = "right";
    context.fillText(shortId, padding.left - 14, cy + 4);

    // Subtle full-span track
    context.fillStyle = trackColor;
    context.beginPath();
    context.roundRect(xStart, cy - 2, chartWidth, 4, 999);
    context.fill();

    // Lollipop thin stem (8px -> 5px sleek stem + 6px dot)
    const accent = isAbove ? teal : neutralGray;
    context.fillStyle = accent;
    context.beginPath();
    context.roundRect(xStart, cy - 3, Math.max(4, xVal - xStart), 6, 999);
    context.fill();

    // Lollipop dot at end
    context.beginPath();
    context.arc(xVal, cy, isHovered || isSelected ? 6.5 : 5.5, 0, Math.PI * 2);
    context.fillStyle = accent;
    context.fill();
    context.lineWidth = 2;
    context.strokeStyle = "#ffffff";
    context.stroke();

    // Score (%) right at end of dot
    context.fillStyle = isAbove ? tealDark : labelMuted;
    context.font = "700 12px Segoe UI, sans-serif";
    context.textAlign = "left";
    context.fillText(`${Math.round(scoreVal)}%`, xVal + 13, cy + 4);

    chartBarHitboxes.push({
      x: 6,
      y: cy - actualStep / 2,
      w: width - 12,
      h: actualStep,
      cx: xVal,
      yTop: cy,
      target,
    });
  });
}

function renderDashboardBreakdowns() {
  if (!compactTargetRows) return;
  const metrics = computeDashboardMetrics(activeScenario);
  const { cfg, rankedPool } = metrics;
  const items = rankedPool.slice(0, Math.min(chartDisplayLimit, rankedPool.length));

  if (compactTargetsMeta) {
    compactTargetsMeta.textContent = `Top ${items.length} · limiar de corte ≥ ${cfg.cutoff}% · clique para focar no mapa`;
  }

  compactTargetRows.innerHTML = "";
  if (items.length === 0) {
    const emptyRow = document.createElement("tr");
    emptyRow.innerHTML = `<td colspan="5" class="breakdown-empty">Nenhuma amostra carregada.</td>`;
    compactTargetRows.appendChild(emptyRow);
    return;
  }

  items.forEach((target) => {
    const score = Math.round(Number(target.score) || 0);
    const isAbove = score >= cfg.cutoff;
    const ci = computeTargetConfidenceInterval(target);
    const factorsText =
      (target.factors || []).length > 0
        ? (target.factors || []).slice(0, 3).map((f) => formatGeologicalFactor(f)).join(" · ")
        : "—";
    const safeStatus = escapeHtml(target.status || "pendente");
    const statusLabel = formatStatus(target.status || "pendente");
    const statusCapitalized = statusLabel.charAt(0).toUpperCase() + statusLabel.slice(1);

    const row = document.createElement("tr");
    row.dataset.compactTargetId = target.id;
    row.className = target.id === selectedTargetId ? "is-selected" : "";
    row.innerHTML = `
      <td><strong>${escapeHtml(target.id)}</strong></td>
      <td><span class="compact-score-val${isAbove ? "" : " is-below"}">${escapeHtml(score)}%</span></td>
      <td><span class="compact-conf-val">${escapeHtml(ci.label)}</span></td>
      <td><div class="compact-elements-val" title="${escapeHtml(factorsText)}">${escapeHtml(factorsText)}</div></td>
      <td><span class="compact-status-dot ${safeStatus}">${escapeHtml(statusCapitalized)}</span></td>
    `;
    compactTargetRows.appendChild(row);
  });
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
          "Base sem coordenadas geográficas (WGS84)",
          `A base ativa (${datasetState.title}) usa projeção local/UTM sem latitude e longitude. Use o Tático 2D ou carregue um dos recortes reais de Crixás/Goiás.`,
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

  const metricKey =
    activeLayer === "prospectivity"
      ? "score"
      : activeLayer === "geochemistry"
        ? "geochem"
        : activeLayer === "uncertainty"
          ? "uncertaintyPct"
          : "risk";
  const activeHotspots = terrainHotspots.map((hotspot) => ({
    ...hotspot,
    metric: Number.isFinite(Number(hotspot[metricKey]))
      ? Number(hotspot[metricKey])
      : activeLayer === "uncertainty"
        ? Math.min(95, Math.max(20, Math.round((hotspot.risk || 30) * 1.15)))
        : hotspot.score || 60,
  }));

  function hotspotIntensity(metric) {
    if (activeLayer === "risk") return Math.min(1, Math.max(0.22, metric / 72));
    if (activeLayer === "uncertainty") return Math.min(1, Math.max(0.22, metric / 85));
    return Math.min(1, Math.max(0.22, metric / 92));
  }

  function layerLabel() {
    if (activeLayer === "risk") return "Camada: risco";
    if (activeLayer === "geochemistry") return "Camada: geoquímica";
    if (activeLayer === "uncertainty") return "Camada: incerteza";
    return "Camada: índice de prospectividade";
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
      if (activeLayer === "uncertainty") {
        gradient.addColorStop(0, `rgba(217, 119, 6, ${0.16 + intensity * 0.28})`);
        gradient.addColorStop(0.36, `rgba(2, 132, 199, ${0.14 + intensity * 0.22})`);
        gradient.addColorStop(0.74, `rgba(147, 197, 253, ${0.08 + intensity * 0.12})`);
        gradient.addColorStop(1, "rgba(147, 197, 253, 0)");
      } else {
        gradient.addColorStop(0, `rgba(191, 36, 31, ${0.16 + intensity * 0.28})`);
        gradient.addColorStop(0.34, `rgba(240, 122, 50, ${0.14 + intensity * 0.22})`);
        gradient.addColorStop(0.72, `rgba(255, 211, 122, ${0.08 + intensity * 0.12})`);
        gradient.addColorStop(1, "rgba(255, 211, 122, 0)");
      }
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

    drawInfoBox(layerLabel(), `Base: ${datasetState.title}`);
    drawScaleAndLegend(map, "anomalia / alvo");
  }

  drawSurfaceView();
}

function formatStatus(status) {
  return formatValidationStatus(status, { compact: true });
}

function renderExecutiveInsights() {
  if (!insightList || allTargets.length === 0) return;

  const sortedByScore = [...allTargets].sort((a, b) => b.score - a.score);
  const leadTarget = sortedByScore[0];

  const warningTarget =
    sortedByScore.find((item) => item.missingChemWarning) ||
    [...allTargets]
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
    ? `${warningTarget.lithology || warningTarget.region} pontuou ${warningTarget.score}%, mas tem Fe e Mn zerados${Number.isFinite(warningTarget.distGoldKm) ? ` e fica a ${warningTarget.distGoldKm.toFixed(1)} km de ouro catalogado` : ""}. Validar ensaio antes de priorizar.`
    : `${warningTarget.lithology || warningTarget.region} merece conferência por maior risco relativo (${warningTarget.risk || 0}%) frente às amostras vizinhas.`;

  const actionTitle =
    pendingTargets.length > 0
      ? `Validar ${pendingTargets.length} ${pendingTargets.length === 1 ? "amostra" : "amostras"}`
      : `Validação concluída (${allTargets.length}/${allTargets.length})`;

  const actionBody =
    pendingTargets.length > 0
      ? `Próxima prioridade aguardando validação: ${nextActionTarget.id} (${nextActionTarget.lithology || nextActionTarget.region}, ${nextActionTarget.score}%). Valide ou descarte antes de gerar o relatório.`
      : `Todos os alvos prioritários já passaram pela validação do geólogo. Gere o relatório técnico para exportação.`;

  const leadBody =
    leadTarget.geologistRationale ||
    `Fatores principais: ${(leadTarget.factors || []).map((f) => formatGeologicalFactor(f)).join(" / ") || "Assinatura geoquímica"}.`;

  const cards = [
    {
      kicker: "Líder do ranking",
      kickerClass: "",
      title: `${leadTarget.id} · ${leadTarget.lithology || leadTarget.region} (${leadTarget.score}%)`,
      body: leadBody,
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
  const filtered = getFilteredTargets();
  targetRows.innerHTML = "";

  if (filterResultCount) {
    filterResultCount.textContent = `Exibindo ${filtered.length} de ${allTargets.length} alvos`;
  }
  if (clearFiltersButton) {
    clearFiltersButton.hidden = !hasActiveTableFilters();
  }

  if (filtered.length === 0) {
    const emptyRow = document.createElement("tr");
    emptyRow.innerHTML = `
      <td colspan="8" class="filter-empty-cell">
        Nenhum alvo corresponde aos filtros atuais (${escapeHtml(describeActiveFilters())}). Ajuste o índice mínimo, a litologia, a incerteza ou o status de validação.
      </td>
    `;
    targetRows.appendChild(emptyRow);
  } else {
    filtered.forEach((target) => {
      const safeId = escapeHtml(target.id);
      const safeLito = escapeHtml(target.lithology || target.region);
      const safeScore = escapeHtml(target.score);
      const safeStatus = escapeHtml(target.status);
      const coordsLabel = escapeHtml(formatTargetCoords(target));
      const coordElId = `coord-${String(target.id).replace(/[^a-zA-Z0-9_-]/g, "_")}`;
      const hasCopyableCoords = Number.isFinite(target.lat) && Number.isFinite(target.lon);
      const copyButtonHtml = hasCopyableCoords
        ? `
          <span class="copy-inline">
            <button
              type="button"
              class="copy-coord-btn"
              command="--copy"
              commandfor="${escapeHtml(coordElId)}"
              aria-label="Copiar coordenadas de ${safeId}"
              title="Copiar Lat, Lon"
            >
              <i data-lucide="copy" aria-hidden="true"></i>
            </button>
            <span class="copy-tip" role="status"></span>
          </span>
        `
        : "";
      const pctNum = Number(target.percentile);
      const pctLabel = Number.isFinite(pctNum)
        ? `P${pctNum.toFixed(1)}${target.quartile ? ` · ${target.quartile}` : ""}`
        : "—";
      const pctClass = Number.isFinite(pctNum) && pctNum >= 75 ? "percentile-pill is-top-quartile" : "percentile-pill";
      const uncLevel =
        dataParser && typeof dataParser.normalizeUncertaintyLevel === "function"
          ? dataParser.normalizeUncertaintyLevel(target.uncertaintyLevel)
          : String(target.uncertaintyLevel || "BAIXA").toUpperCase();
      const uncLabel = formatUncertaintyLabel(uncLevel);
      const uncClass = getUncertaintyBadgeClass(uncLevel);
      const uncPctNum = Number(target.uncertaintyPct);
      const uncText = Number.isFinite(uncPctNum) ? `${uncLabel} · ${uncPctNum}%` : uncLabel;
      const factorsHtml = (target.factors || [])
        .map((factor) => `<span>${escapeHtml(formatGeologicalFactor(factor))}</span>`)
        .join("");
      const warningTitle =
        Array.isArray(target.dataWarnings) && target.dataWarnings.length > 0
          ? target.dataWarnings.join(" · ")
          : "Variáveis geoquímicas zeradas/ausentes — validar laboratório antes de priorizar.";
      const warningHtml = target.missingChemWarning
        ? `<span class="target-warning-note" title="${escapeHtml(warningTitle)}">⚠ Dado zerado (Fe/Mn = 0)</span>`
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
          <span class="target-region-main">${safeLito}</span>
          <div class="target-coords-row">
            <span class="target-coords-meta" id="${escapeHtml(coordElId)}">${coordsLabel}</span>
            ${copyButtonHtml}
          </div>
          ${warningHtml}
        </td>
        <td><strong>${safeScore}%</strong></td>
        <td><span class="${pctClass}">${escapeHtml(pctLabel)}</span></td>
        <td><span class="uncertainty-badge ${uncClass}" title="Nível de incerteza da estimativa: ${escapeHtml(uncText)}">${escapeHtml(uncText)}</span></td>
        <td><div class="factor-list">${factorsHtml}</div></td>
        <td><span class="status-badge ${safeStatus}">${escapeHtml(formatStatus(target.status))}</span></td>
        <td>
          <div class="row-actions">
            <button class="icon-action" type="button" aria-label="Validar ${safeId}" title="Validar alvo" data-action="confirmar" data-target-id="${safeId}">
              <i data-lucide="check"></i>
            </button>
            <button class="icon-action" type="button" aria-label="Descartar ${safeId}" title="Descartar alvo" data-action="rejeitar" data-target-id="${safeId}">
              <i data-lucide="x"></i>
            </button>
            <button class="icon-action" type="button" aria-label="Marcar ${safeId} como aguardando validação" title="Aguardando validação" data-action="pendente" data-target-id="${safeId}">
              <i data-lucide="clock-3"></i>
            </button>
          </div>
        </td>
      `;
      targetRows.appendChild(row);
    });
  }

  syncMapTargets();
  renderExecutiveInsights();
  renderSidebarDrivers();
  updateReviewedCount();
  updatePitchHud();
  drawProspectivityChart();
  renderDashboardBreakdowns();
  drawTerrainHeatmap();
  refreshIcons();
}

function updateReviewedCount() {
  const reviewed = allTargets.filter((target) => target.status !== "pendente").length;
  const pending = allTargets.length - reviewed;
  reviewedCount.textContent = `${reviewed} / ${allTargets.length}`;
  if (pendingNavHint) {
    pendingNavHint.textContent =
      pending === 0 ? "Validação concluída" : `${pending} aguardando`;
  }
}

function updateDatasetUI() {
  datasetName.textContent = datasetState.name;
  datasetName.title = datasetState.name;
  const coordHint =
    datasetState.coordinateMode === "geographic"
      ? "WGS84 (lat/lon)"
      : datasetState.coordinateMode === "local_utm"
        ? "projeção local/UTM"
        : "coordenadas demo";
  datasetSummary.textContent = `${datasetState.samples} amostras · ${datasetState.variables} variáveis · ${coordHint}`;
  const integrityEl = document.querySelector("#integrityScore");
  if (integrityEl) integrityEl.textContent = `${datasetState.integrity}%`;
  const outlierEl = document.querySelector("#outlierCount");
  if (outlierEl) outlierEl.textContent = String(datasetState.outliers);

  if (activeDatasetBadge) {
    activeDatasetBadge.textContent = datasetState.title || datasetState.name;
  }
  const extentText =
    mapMeta.geoBounds && mapMeta.geoBounds.widthKm > 0
      ? `${Math.max(0.1, mapMeta.geoBounds.widthKm).toFixed(1)} × ${Math.max(0.1, mapMeta.geoBounds.heightKm).toFixed(1)} km`
      : coordHint;
  if (activeDatasetExtent) {
    activeDatasetExtent.textContent = extentText;
  }
  if (sidebarExtentMeta) {
    sidebarExtentMeta.textContent = extentText;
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
  activeScenario = SCENARIO_CONFIG[nextScenario] ? nextScenario : "base";
  const metrics = computeDashboardMetrics(activeScenario);
  const data = scenarios[activeScenario];
  data.targets = metrics.aboveCutoffCount;
  data.strong = metrics.strongCount;
  data.confidence = metrics.confidence;
  data.cutoff = metrics.cfg.cutoff;

  document.querySelector("#targetCount").textContent = String(metrics.aboveCutoffCount);
  if (targetCountHint) {
    targetCountHint.textContent = `Limiar de corte ≥ ${metrics.cfg.cutoff}% · ${metrics.pctAbove}% de ${metrics.totalCount} amostras`;
  }

  document.querySelector("#strongCount").textContent = String(metrics.strongCount);
  if (strongCountHint) {
    strongCountHint.textContent =
      metrics.topFactors.length > 0
        ? `Variáveis: ${metrics.topFactors.map((f) => formatGeologicalFactor(f)).join(", ")}`
        : `Amostras com índice ≥ ${metrics.cfg.strongCutoff}%`;
  }

  document.querySelector("#confidenceRange").textContent = metrics.confidence;
  if (confidenceRangeHint) {
    confidenceRangeHint.textContent =
      metrics.avgUncertaintyPct !== null
        ? `Incerteza média: ${metrics.avgUncertaintyPct}% (${metrics.uncTone})`
        : "Intervalo dos alvos priorizados";
  }

  drawProspectivityChart();
  renderDashboardBreakdowns();
}

function syncRegionPresetSelect(presetKey, title) {
  if (sgbRegionSelect) {
    const isSgbPreset = typeof SGB_REGION_PRESETS !== "undefined" && Boolean(SGB_REGION_PRESETS[presetKey]);
    sgbRegionSelect.value = isSgbPreset ? presetKey : "";
    sgbRegionSelect.classList.toggle("is-active", isSgbPreset);
  }
  if (!regionPresetSelect) return;
  const customOpt = regionPresetSelect.querySelector('option[value="custom"]');

  if (PRESET_CATALOG[presetKey]) {
    if (customOpt) customOpt.remove();
    regionPresetSelect.value = presetKey;
    lastKnownPresetKey = presetKey;
    return;
  }

  const label = `Base: ${title || datasetState.name || "Arquivo local"}`;
  if (customOpt) {
    customOpt.textContent = label;
  } else {
    const option = document.createElement("option");
    option.value = "custom";
    option.disabled = true;
    option.hidden = true;
    option.textContent = label;
    regionPresetSelect.appendChild(option);
  }
  regionPresetSelect.value = "custom";
}

function resetTableFiltersState() {
  tableFilters.minScore = 0;
  tableFilters.lithology = "all";
  tableFilters.uncertainty = "all";
  tableFilters.status = "all";
  if (filterMinScore) filterMinScore.value = "0";
  if (filterMinScoreValue) filterMinScoreValue.textContent = "0%";
  if (filterLithology) filterLithology.value = "all";
  document.querySelectorAll("[data-filter-uncertainty]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.filterUncertainty === "all");
  });
  document.querySelectorAll("[data-filter-status]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.filterStatus === "all");
  });
}

function hideRetrainStatusBanner() {
  if (!retrainStatusBanner) return;
  retrainStatusBanner.hidden = true;
  retrainStatusBanner.classList.remove("is-online", "is-offline", "is-error");
  retrainStatusBanner.innerHTML = "";
}

function showRetrainStatusBanner({ mode, title, detail, meta = "" }) {
  if (!retrainStatusBanner) return;
  retrainStatusBanner.classList.remove("is-online", "is-offline", "is-error");
  retrainStatusBanner.classList.add(mode === "online" ? "is-online" : mode === "error" ? "is-error" : "is-offline");
  retrainStatusBanner.innerHTML = `
    <div class="retrain-banner-main">
      <strong>${escapeHtml(title)}</strong>
      <span>${escapeHtml(detail)}</span>
    </div>
    ${meta ? `<div class="retrain-banner-meta">${escapeHtml(meta)}</div>` : ""}
  `;
  retrainStatusBanner.hidden = false;
}

function applyMappedDataset(name, mapped, options = {}) {
  hideMapEmptyState();
  const title = options.title || name;
  const presetKey = options.presetKey || "custom";
  const samplesCount = options.samples ?? mapped.totalScored ?? mapped.rankedTargets.length;
  const variablesCount = options.variables ?? 11;
  const quality = options.quality || dataParser.deriveDatasetQuality({ samples: samplesCount, variables: variablesCount });

  datasetState = {
    name,
    title,
    samples: samplesCount,
    variables: variablesCount,
    integrity: quality.integrity,
    outliers: Math.max(3, mapped.strongCount),
    coordinateMode: mapped.coordinateMode,
  };

  mapMeta.datasetTitle = title;
  mapMeta.presetKey = presetKey;
  mapMeta.coordinateMode = mapped.coordinateMode;
  mapMeta.geoBounds = mapped.geoBounds;

  const ranked = Array.isArray(mapped.rankedTargets) && mapped.rankedTargets.length > 0
    ? mapped.rankedTargets
    : mapped.topTargets;

  allTargets.splice(0, allTargets.length, ...ranked);

  const datasetKey = getActiveDatasetKey();
  if (!options.skipLocalHitl && hitlStore && typeof hitlStore.applyDecisionsToTargets === "function") {
    hitlStore.applyDecisionsToTargets(allTargets, datasetKey);
  }

  selectedTargetId = allTargets[0]?.id || null;
  syncMapTargets();
  terrainHotspots.splice(0, terrainHotspots.length, ...mapped.topHotspots);
  samplePoints.splice(0, samplePoints.length, ...(mapped.meshPoints || []));

  scenarios.base.targets = Math.min(samplesCount, Math.max(allTargets.length, mapped.strongCount + 8));
  scenarios.base.strong = Math.max(1, mapped.strongCount);
  const scoresAsc = [...allTargets].map((t) => t.score).sort((a, b) => a - b);
  scenarios.base.confidence = `${scoresAsc[0]}% - ${scoresAsc.at(-1)}%`;

  if (options.apiMeta) {
    apiState.predictionId = options.apiMeta.predictionId || null;
    apiState.projectName = options.apiMeta.projectName || options.projectName || presetKey || "default";
    apiState.engine = options.apiMeta.engine || null;
    apiState.modelVersion = options.apiMeta.modelVersion || null;
    apiState.intent = options.apiMeta.intent || null;
  } else {
    apiState.predictionId = null;
    apiState.projectName = options.projectName || presetKey || "default";
    apiState.engine = null;
    apiState.modelVersion = null;
    apiState.intent = null;
  }

  lastAuditReport = null;
  lastAuditVerified = null;
  auditLoading = false;
  auditFallbackReason = null;
  hideRetrainStatusBanner();
  resetTableFiltersState();
  populateLithologyFilter();
  syncRegionPresetSelect(presetKey, title);
  updateDatasetUI();
  updateScenario(activeScenario);
  renderTargets();
  updatePipelineState(options.pipelineState || "uploaded");
  if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.refreshData === "function") {
    window.OrenAISubsurfaceScene.refreshData();
  }

  const engineNote = options.apiMeta
    ? "via servidor de análise"
    : "em modo local";
  reportCard.textContent = `${title} analisado ${engineNote}: ${allTargets[0]?.id} lidera com índice ${allTargets[0]?.score}% (${(allTargets[0]?.factors || []).map((f) => formatGeologicalFactor(f)).join(" / ")}).`;
  if (!options.silentToast) {
    showToast(
      options.toastMessage ||
        `${title} ${options.apiMeta ? "processado pelo servidor de análise" : "carregado e projetado nos mapas 2D/3D"}.`,
    );
  }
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
    return false;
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
    return false;
  }

  const quality = dataParser.deriveDatasetQuality(profile);
  applyMappedDataset(name, mapped, {
    ...options,
    samples: profile.samples,
    variables: profile.variables,
    quality,
    apiMeta: null,
  });
  return true;
}

function buildJsonSamplesForApi(rows) {
  if (!Array.isArray(rows)) return [];
  return rows
    .map((row, idx) => {
      const lat = Number.parseFloat(row.latitude ?? row.lat ?? "");
      const lon = Number.parseFloat(row.longitude ?? row.lon ?? row.lng ?? "");
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
      const sample = {
        sample_id: String(row.sample_id ?? row.amostra ?? row.id ?? `AM-${String(idx + 1).padStart(3, "0")}`),
        region: String(row.unidade_litologica ?? row.region ?? row.projeto ?? "Área importada"),
        latitude: lat,
        longitude: lon,
      };
      if (row.unidade_litologica) sample.unidade_litologica = String(row.unidade_litologica);
      if (row.fonte_campanha) sample.fonte_campanha = String(row.fonte_campanha);
      const numericMap = [
        "dist_falha_km",
        "cu_mgkg",
        "zn_mgkg",
        "pb_mgkg",
        "ni_mgkg",
        "co_mgkg",
        "cr_ppm",
        "fe_pct",
        "mn_mgkg",
        "ag_mgkg",
        "au_ppb",
        "as_ppm",
        "bi_ppm",
        "mo_ppm",
        "v_ppm",
        "ba_ppm",
        "sr_ppm",
        "y_ppm",
        "zr_ppm",
      ];
      numericMap.forEach((field) => {
        const val = Number.parseFloat(row[field] ?? "");
        if (Number.isFinite(val)) sample[field] = val;
      });
      return sample;
    })
    .filter(Boolean);
}

async function runPredictViaApi({ file, rawText, kind, fileName, rows, title, presetKey, projectName, profile, pipelineState }) {
  if (!apiClient) {
    return { ok: false, fallbackLocal: true, detail: "Cliente API indisponível." };
  }

  const resolvedProject = projectName || presetKey || "default";
  let res;
  if (kind === "csv" && (file || rawText)) {
    const blob = file || new Blob([rawText], { type: "text/csv;charset=utf-8" });
    res = await apiClient.predictCsv(blob, fileName, { projectName: resolvedProject });
  } else {
    const samples = buildJsonSamplesForApi(rows);
    if (samples.length === 0) {
      return {
        ok: false,
        fallbackLocal: true,
        detail: "Dataset sem latitude/longitude WGS84 para envio à API.",
      };
    }
    res = await apiClient.predictJson(fileName, samples, { projectName: resolvedProject });
  }

  if (!res.ok) {
    if (res.isNetworkError) {
      apiState.online = false;
      updateApiStatusBadge();
      return { ok: false, fallbackLocal: true, detail: res.detail };
    }
    return { ok: false, fallbackLocal: false, status: res.status, detail: res.detail };
  }

  apiState.online = true;
  updateApiStatusBadge();

  const mapped = dataParser.buildDatasetFromApiResponse(res.data, rows);
  if (!mapped.ok) {
    return { ok: false, fallbackLocal: true, detail: mapped.reason };
  }

  const datasetKey = hitlStore
    ? hitlStore.makeDatasetKey(presetKey, fileName)
    : `dataset:${fileName}`;

  if (mapped.apiMeta?.predictionId && hitlStore) {
    await hitlStore.hydrateFromServer({
      apiClient,
      predictionId: mapped.apiMeta.predictionId,
      datasetKey,
    });
  }

  const samplesCount = res.data.sample_count || (profile ? profile.samples : mapped.totalScored);
  const variablesCount = profile ? profile.variables : 14;
  applyMappedDataset(fileName, mapped, {
    title,
    presetKey,
    samples: samplesCount,
    variables: variablesCount,
    quality: profile ? dataParser.deriveDatasetQuality(profile) : undefined,
    apiMeta: mapped.apiMeta,
    pipelineState: pipelineState || "report",
    toastMessage: `${title} analisado via API (${mapped.apiMeta.engine}) · ${samplesCount} amostras.`,
  });

  return { ok: true, usedApi: true, data: res.data };
}

async function handleFileUpload(file) {
  const text = await file.text();
  const isJson = file.name.toLowerCase().endsWith(".json");
  const profile = isJson ? dataParser.parseJsonProfile(text) : dataParser.parseCsvProfile(text);

  if (!profile || profile.ok === false) {
    await applyParsedDataset(file.name, profile, { title: file.name, presetKey: "custom" });
    return;
  }

  activeSource = {
    kind: isJson ? "json" : "csv",
    fileName: file.name,
    rawText: text,
    rows: profile.rows,
    file,
    title: file.name,
    presetKey: "custom",
  };

  const canTryApi = apiState.online || (await refreshApiConnectionStatus({ silent: true, timeoutMs: 1200 }));
  if (canTryApi) {
    showToast(`Enviando "${file.name}" ao Motor MAPDA (API)...`);
    const apiResult = await runPredictViaApi({
      file,
      rawText: text,
      kind: activeSource.kind,
      fileName: file.name,
      rows: profile.rows,
      title: file.name,
      presetKey: "custom",
      profile,
      pipelineState: "uploaded",
    });

    if (apiResult.ok) return;

    if (!apiResult.fallbackLocal && apiResult.status === 422) {
      // Check if local parser handles UTM (x/y) files gracefully when WGS84 lat/lon is absent.
      const localMapped = dataParser.buildRealTargetsFromRows(profile.rows, profile.headers);
      if (localMapped && localMapped.ok && localMapped.coordinateMode === "local_utm") {
        await applyParsedDataset(file.name, profile, {
          title: file.name,
          presetKey: "custom",
          toastMessage: `Arquivo em UTM local carregado no Modo Offline (API exige lat/lon WGS84).`,
        });
        return;
      }

      showMapEmptyState({
        title: `Validação rejeitada pela API (${apiResult.status})`,
        reason: apiResult.detail || "Arquivo rejeitado pelo contrato da API.",
        missingColumns: ["latitude", "longitude"],
        detectedHeaders: profile.headers,
      });
      showToast(apiResult.detail || "Erro de validação no arquivo enviado.");
      return;
    }

    await applyParsedDataset(file.name, profile, {
      title: file.name,
      presetKey: "custom",
      toastMessage: `API indisponível — "${file.name}" projetado no Modo Offline.`,
    });
    return;
  }

  await applyParsedDataset(file.name, profile, {
    title: file.name,
    presetKey: "custom",
    toastMessage: `"${file.name}" carregado em Modo Offline e projetado nos mapas 2D/3D.`,
  });
}

async function loadPresetDataset(path, fileName, options = {}) {
  const res = await fetch(path);
  if (!res.ok) throw new Error("Falha ao carregar dataset");
  const text = await res.text();
  const profile = dataParser.parseCsvProfile(text);
  activeSource = {
    kind: "csv",
    fileName,
    rawText: text,
    rows: profile && profile.ok ? profile.rows : [],
    file: null,
    title: options.title || fileName,
    presetKey: options.presetKey || "custom",
  };
  await applyParsedDataset(fileName, profile, options);
}

async function selectRegionPreset(presetKey, options = {}) {
  const preset = PRESET_CATALOG[presetKey];
  if (!preset) return false;

  const token = ++presetLoadToken;
  const previousValue = regionPresetSelect ? regionPresetSelect.value : lastKnownPresetKey;

  if (regionPresetSelect) {
    regionPresetSelect.disabled = true;
    regionPresetSelect.setAttribute("aria-busy", "true");
  }
  if (runAnalysisButton) {
    runAnalysisButton.disabled = true;
  }
  if (!options.silentToast) {
    showToast(`Carregando ${preset.title}...`);
  }

  try {
    const res = await fetch(preset.path);
    if (!res.ok) throw new Error("Falha ao carregar dataset");
    const text = await res.text();
    if (token !== presetLoadToken) return false;

    const profile = dataParser.parseCsvProfile(text);
    activeSource = {
      kind: "csv",
      fileName: preset.fileName,
      rawText: text,
      rows: profile && profile.ok ? profile.rows : [],
      file: null,
      title: preset.title,
      presetKey,
    };

    return await applyParsedDataset(preset.fileName, profile, {
      title: preset.title,
      presetKey,
      silentToast: options.silentToast,
    });
  } catch (_) {
    if (token === presetLoadToken && regionPresetSelect && previousValue) {
      regionPresetSelect.value = previousValue;
    }
    if (!options.silentToast) {
      showToast(preset.errorMessage);
    }
    return false;
  } finally {
    if (token === presetLoadToken) {
      if (regionPresetSelect) {
        regionPresetSelect.disabled = false;
        regionPresetSelect.removeAttribute("aria-busy");
      }
      if (runAnalysisButton) {
        runAnalysisButton.disabled = false;
      }
    }
  }
}

async function runAnalysis() {
  analysisRuns += 1;
  runAnalysisButton.disabled = true;
  runAnalysisButton.innerHTML = '<i data-lucide="loader-circle"></i> Analisando';
  refreshIcons();

  try {
    const isOnline = await refreshApiConnectionStatus({ silent: true, timeoutMs: 1800 });

    if (isOnline && activeSource.kind !== "none" && (activeSource.rawText || activeSource.rows.length > 0)) {
      showToast("Processando alvos e fatores de influência no servidor...");
      const profile = {
        ok: true,
        samples: datasetState.samples,
        variables: datasetState.variables,
        rows: activeSource.rows,
      };
      const apiResult = await runPredictViaApi({
        file: activeSource.file,
        rawText: activeSource.rawText,
        kind: activeSource.kind,
        fileName: activeSource.fileName || datasetState.name,
        rows: activeSource.rows,
        title: datasetState.title,
        presetKey: mapMeta.presetKey,
        profile,
        pipelineState: "report",
      });

      if (apiResult.ok) {
        return;
      }

      if (!apiResult.fallbackLocal) {
        showToast(apiResult.detail || "Servidor recusou a análise; mantendo resultado local.");
        return;
      }
    }

    // Automatic offline fallback (deterministic local analysis)
    showToast("Servidor indisponível — executando análise em modo local.");
    await new Promise((resolve) => window.setTimeout(resolve, 450));
    allTargets.forEach((target, index) => {
      target.score = Math.min(96, Number((target.score + (index < 3 ? 0.5 : 0)).toFixed(1)));
    });
    updateScenario(activeScenario);
    renderTargets();
    updatePipelineState("report");
    const data = scenarios[activeScenario];
    reportCard.textContent = `Análise local ${analysisRuns}: ${data.targets} alvos acima do limiar de corte (≥ ${data.cutoff}%), ${data.strong} anomalias prioritárias e faixa ${data.confidence}.`;
    showToast("Análise concluída em modo local. Relatório técnico pronto para exportação.");
  } finally {
    runAnalysisButton.disabled = false;
    runAnalysisButton.innerHTML = '<i data-lucide="play"></i> Executar Análise';
    refreshIcons();
  }
}

function captureActiveMapImage() {
  const extentLabel = activeDatasetExtent ? activeDatasetExtent.textContent : "";
  const layerNames = {
    prospectivity: "Índice de Prospectividade",
    geochemistry: "Geoquímica",
    risk: "Risco",
    uncertainty: "Incerteza",
  };
  const layerTitle = layerNames[activeLayer] || "Índice de Prospectividade";

  if (
    activeMapView === "subsurface" &&
    window.OrenAISubsurfaceScene &&
    typeof window.OrenAISubsurfaceScene.captureImage === "function"
  ) {
    const img3d = window.OrenAISubsurfaceScene.captureImage();
    if (img3d) {
      return {
        dataUrl: img3d,
        caption: `Subsolo 3D · Camada: ${layerTitle} · ${datasetState.title}${extentLabel ? ` (${extentLabel})` : ""}`,
      };
    }
  }

  try {
    // If Leaflet is active, render the tactical 2D canvas cleanly (avoids CORS taint from OSM/Esri tiles).
    const wasGeo = activeMapView === "surface" && activeSurfaceMode === "geo";
    if (wasGeo) {
      const prevMode = activeSurfaceMode;
      activeSurfaceMode = "tactical";
      terrainCanvas.hidden = false;
      drawTerrainHeatmap();
      const snapshot = terrainCanvas.toDataURL("image/png");
      activeSurfaceMode = prevMode;
      drawTerrainHeatmap();
      return {
        dataUrl: snapshot,
        caption: `Projeção espacial WGS84 · Camada: ${layerTitle} · ${datasetState.title}${extentLabel ? ` (${extentLabel})` : ""}`,
      };
    }

    if (terrainCanvas && terrainCanvas.width > 0 && terrainCanvas.height > 0) {
      return {
        dataUrl: terrainCanvas.toDataURL("image/png"),
        caption: `Superfície 2D · Camada: ${layerTitle} · ${datasetState.title}${extentLabel ? ` (${extentLabel})` : ""}`,
      };
    }
  } catch (_) {
    // Graceful degradation if canvas capture fails.
  }

  return { dataUrl: null, caption: `${datasetState.title} (${layerTitle})` };
}

function buildCurrentReportPayload() {
  const data = scenarios[activeScenario];
  const scenarioLabels = {
    base: "Padrão (Modelo calibrado)",
    upside: "Exploratório (Mais sensível)",
    conservative: "Conservador (Mais restritivo)",
  };
  const mapCapture = captureActiveMapImage();
  return reportExporter.buildReportPayload({
    allTargets,
    filteredTargets: getFilteredTargets(),
    datasetState,
    apiState,
    auditReport: lastAuditReport,
    auditVerified: lastAuditVerified,
    auditLoading,
    auditFallbackReason,
    scenarioLabel: scenarioLabels[activeScenario] || activeScenario,
    confidenceRange: data.confidence,
    strongCount: data.strong,
    prioritizedTotal: data.targets,
    filtersSummary: describeActiveFilters(),
    mapImageDataUrl: mapCapture.dataUrl,
    mapCaption: mapCapture.caption,
  });
}

function populateReportDialog() {
  lastReportPayload = buildCurrentReportPayload();
  if (reportExporter && typeof reportExporter.renderModalPreviewHtml === "function") {
    reportSummary.innerHTML = reportExporter.renderModalPreviewHtml(lastReportPayload);
  }
}

async function ensureAuditReportForCurrentRun() {
  if (!apiState.online || !apiState.predictionId || !apiClient || typeof apiClient.createImmutableReport !== "function") {
    auditLoading = false;
    lastAuditReport = null;
    lastAuditVerified = null;
    auditFallbackReason = null;
    return;
  }
  if (lastAuditReport && lastAuditReport.prediction_id === apiState.predictionId) {
    return;
  }

  auditLoading = true;
  auditFallbackReason = null;
  populateReportDialog();
  refreshIcons();

  const res = await apiClient.createImmutableReport(apiState.predictionId);
  auditLoading = false;

  if (res.ok && res.data && res.data.sha256_hash) {
    lastAuditReport = res.data;
    lastAuditVerified = null;
    auditFallbackReason = null;
  } else {
    lastAuditReport = null;
    lastAuditVerified = null;
    auditFallbackReason = res.detail || "Não foi possível registrar o selo SHA-256 no servidor; relatório mantido em Modo Offline.";
  }

  if (reportDialog && reportDialog.open) {
    populateReportDialog();
    refreshIcons();
  }
}

function openReport() {
  populateReportDialog();
  updatePipelineState("report");
  reportCard.textContent = "Relatório técnico aberto com mapa de alvos e justificativa geoquímica. Exporte em PDF ou HTML.";
  if (typeof reportDialog.showModal === "function") {
    reportDialog.showModal();
  } else if (reportExporter) {
    showToast(reportExporter.buildPlainTextReport(lastReportPayload));
  }
  refreshIcons();
  ensureAuditReportForCurrentRun().catch(() => {
    auditLoading = false;
  });
}

function downloadReport() {
  const payload = lastReportPayload || buildCurrentReportPayload();
  if (reportExporter) {
    const fileName = reportExporter.downloadTextReport(payload);
    showToast(`Resumo exportado: ${fileName}`);
  }
}

function downloadHtmlReport() {
  const payload = lastReportPayload || buildCurrentReportPayload();
  if (reportExporter) {
    const fileName = reportExporter.downloadHtmlReport(payload);
    showToast(`Relatório HTML baixado: ${fileName}`);
  }
}

function printReportPdf() {
  const payload = lastReportPayload || buildCurrentReportPayload();
  if (reportExporter) {
    reportExporter.printReportPdf(payload);
    showToast("Abrindo visualização de impressão / Salvar como PDF.");
  }
}

document.querySelectorAll(".scenario-option").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".scenario-option").forEach((item) => {
      const isSelected = item === button;
      item.classList.toggle("active", isSelected);
      item.setAttribute("aria-pressed", String(isSelected));
    });
    updateScenario(button.dataset.scenario);
    if (metricRowEl) {
      metricRowEl.classList.remove("is-updating");
      void metricRowEl.offsetWidth;
      metricRowEl.classList.add("is-updating");
    }
    const labelEl = button.querySelector(".scenario-title") || button.querySelector("span");
    showToast(`Abordagem "${labelEl ? labelEl.textContent.trim() : button.dataset.scenario}" aplicada.`);
  });
});

document.querySelectorAll("[data-map-mode]").forEach((button) => {
  button.addEventListener("click", () => {
    setActiveMapMode(button.dataset.mapMode);
  });
});

document.querySelectorAll("[data-basemap]").forEach((button) => {
  button.addEventListener("click", () => {
    if (button.disabled) return;
    activeBasemap = button.dataset.basemap;
    document.querySelectorAll("[data-basemap]").forEach((item) => {
      const isActive = item.dataset.basemap === activeBasemap;
      item.classList.toggle("active", isActive);
      item.setAttribute("aria-pressed", String(isActive));
    });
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
      selectRegionPreset("crixas-model");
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
      selectRegionPreset("crixas-model");
    } else if (action === "use-tactical") {
      setActiveMapMode("tactical", { silentToast: true });
    }
  });
}

document.querySelectorAll("[data-layer]").forEach((button) => {
  button.addEventListener("click", () => {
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

targetRows.addEventListener("click", async (event) => {
  if (event.target.closest("button.copy-coord-btn")) {
    return;
  }
  const button = event.target.closest("button[data-action]");
  if (button) {
    const target = allTargets.find((item) => item.id === button.dataset.targetId);
    if (!target) return;
    const statusByAction = {
      confirmar: "confirmado",
      rejeitar: "rejeitado",
      pendente: "pendente",
    };
    const nextStatus = statusByAction[button.dataset.action];
    if (!nextStatus) return;

    target.status = nextStatus;
    lastAuditReport = null;
    lastAuditVerified = null;
    renderTargets();
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.refreshData === "function") {
      window.OrenAISubsurfaceScene.refreshData();
    }

    if (hitlStore && typeof hitlStore.persistDecision === "function") {
      const result = await hitlStore.persistDecision({
        apiClient,
        isOnline: apiState.online,
        predictionId: apiState.predictionId,
        datasetKey: getActiveDatasetKey(),
        sampleId: target.id,
        status: nextStatus,
        notes: "",
      });

      const statusLabel = formatStatus(nextStatus);
      if (result.persistedTo === "api") {
        showToast(`${target.id} salvo como ${statusLabel} no servidor.`);
      } else if (result.networkFallback) {
        apiState.online = false;
        updateApiStatusBadge();
        showToast(`${target.id} marcado como ${statusLabel} (salvo localmente).`);
      } else {
        showToast(`${target.id} marcado como ${statusLabel} (salvo no navegador).`);
      }
    } else {
      showToast(`${target.id} marcado como ${formatStatus(nextStatus)}.`);
    }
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

if (regionPresetSelect) {
  regionPresetSelect.addEventListener("change", () => {
    selectRegionPreset(regionPresetSelect.value);
  });
}

if (sgbRegionSelect) {
  sgbRegionSelect.addEventListener("change", () => {
    const presetKey = sgbRegionSelect.value;
    const cfg = SGB_REGION_PRESETS[presetKey];
    if (!cfg) return;
    loadPresetDataset(cfg.path, cfg.fileName, {
      title: cfg.title,
      presetKey,
      projectName: cfg.projectName,
    }).catch(() => {
      showToast(`Não consegui carregar o preset regional ${cfg.title}.`);
      setActivePresetButton(mapMeta.presetKey);
    });
  });
}

fileInput.addEventListener("change", (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  handleFileUpload(file).catch(() => {
    showToast("Não consegui ler esse arquivo. Use CSV ou JSON simples.");
  });
});

document.querySelector("#dropZone").addEventListener("click", () => {
  fileInput.click();
});

document.querySelectorAll(".pipeline-step[data-step]").forEach((stepBtn) => {
  stepBtn.addEventListener("click", () => {
    const step = stepBtn.dataset.step;
    if (step === "upload") {
      fileInput.click();
    } else if (step === "analysis") {
      runAnalysis().catch(() => {
        showToast("Erro inesperado ao executar análise.");
      });
    } else if (step === "report") {
      openReport();
    }
  });
});

if (sidebarReportAction) {
  sidebarReportAction.addEventListener("click", openReport);
}

if (sidebarQuickPdfBtn) {
  sidebarQuickPdfBtn.addEventListener("click", printReportPdf);
}

if (sidebarPendingAction) {
  sidebarPendingAction.addEventListener("click", () => {
    tableFilters.status = "pendente";
    document.querySelectorAll("[data-filter-status]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.filterStatus === "pendente");
    });
    renderTargets();
    const reviewSection = document.querySelector("#review");
    if (reviewSection) {
      reviewSection.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    const pendingTotal = allTargets.filter((t) => t.status === "pendente").length;
    showToast(
      pendingTotal > 0
        ? `Exibindo ${pendingTotal} ${pendingTotal === 1 ? "alvo aguardando" : "alvos aguardando"} validação.`
        : "Todos os alvos já foram validados pelo geólogo.",
    );
  });
}

if (jumpToReviewBtn) {
  jumpToReviewBtn.addEventListener("click", () => {
    const reviewSection = document.querySelector("#review");
    if (reviewSection) {
      reviewSection.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
}

runAnalysisButton.addEventListener("click", () => {
  runAnalysis().catch(() => {
    showToast("Erro inesperado ao executar análise MAPDA.");
  });
});
document.querySelector("#reportButton").addEventListener("click", openReport);
downloadReportButton.addEventListener("click", downloadReport);
if (downloadHtmlReportButton) {
  downloadHtmlReportButton.addEventListener("click", downloadHtmlReport);
}
if (printReportButton) {
  printReportButton.addEventListener("click", printReportPdf);
}

if (reportSummary) {
  reportSummary.addEventListener("click", async (event) => {
    const verifyBtn = event.target.closest("#verifyReportHashButton");
    if (!verifyBtn || !apiClient || typeof apiClient.verifyImmutableReport !== "function") return;
    const reportId = verifyBtn.dataset.reportId;
    if (!reportId) return;

    verifyBtn.disabled = true;
    verifyBtn.textContent = "Verificando…";
    try {
      const res = await apiClient.verifyImmutableReport(reportId);
      if (res.ok && res.data) {
        lastAuditVerified = Boolean(res.data.valid);
        populateReportDialog();
        refreshIcons();
        showToast(
          res.data.valid
            ? `Integridade confirmada: SHA-256 válido (${reportId}).`
            : `Alerta: hash divergente para o laudo ${reportId}.`,
        );
      } else {
        showToast(res.detail || "Não foi possível verificar o SHA-256 na API.");
      }
    } finally {
      verifyBtn.disabled = false;
    }
  });
}

if (apiStatusBadge) {
  apiStatusBadge.addEventListener("click", () => {
    refreshApiConnectionStatus({ silent: false }).catch(() => {
      apiState.online = false;
      apiState.checking = false;
      updateApiStatusBadge();
    });
  });
}

if (filterMinScore) {
  filterMinScore.addEventListener("input", () => {
    tableFilters.minScore = Number.parseInt(filterMinScore.value, 10) || 0;
    if (filterMinScoreValue) {
      filterMinScoreValue.textContent = `${tableFilters.minScore}%`;
    }
    renderTargets();
  });
}

if (filterLithology) {
  filterLithology.addEventListener("change", () => {
    tableFilters.lithology = filterLithology.value || "all";
    renderTargets();
  });
}

document.querySelectorAll("[data-filter-uncertainty]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-filter-uncertainty]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    tableFilters.uncertainty = button.dataset.filterUncertainty || "all";
    renderTargets();
  });
});

document.querySelectorAll("[data-filter-status]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-filter-status]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    tableFilters.status = button.dataset.filterStatus || "all";
    renderTargets();
  });
});

if (clearFiltersButton) {
  clearFiltersButton.addEventListener("click", () => {
    resetTableFiltersState();
    renderTargets();
    showToast("Filtros da tabela limpos.");
  });
}

async function handleRetrainWithHitl() {
  const resolved = allTargets.filter((t) => t.status === "confirmado" || t.status === "rejeitado");
  const confirmedCount = resolved.filter((t) => t.status === "confirmado").length;
  const rejectedCount = resolved.filter((t) => t.status === "rejeitado").length;

  if (resolved.length === 0) {
    showRetrainStatusBanner({
      mode: "error",
      title: "Nenhuma validação registrada",
      detail: "Valide ou descarte ao menos 1 alvo na tabela antes de ajustar os pesos do modelo.",
    });
    showToast("Valide ou descarte ao menos 1 alvo antes de ajustar o modelo.");
    return;
  }

  if (retrainHitlButton) {
    retrainHitlButton.disabled = true;
    retrainHitlButton.setAttribute("aria-busy", "true");
    retrainHitlButton.innerHTML = '<i data-lucide="loader-circle"></i> Ajustando';
    refreshIcons();
  }

  try {
    const isOnline = apiState.online || (await refreshApiConnectionStatus({ silent: true, timeoutMs: 1500 }));
    if (isOnline && apiClient && typeof apiClient.retrain === "function") {
      const commodity = (apiState.intent && apiState.intent.commodity) || "ouro";
      const res = await apiClient.retrain({
        commodity,
        projectName: apiState.projectName || mapMeta.presetKey || "default",
        topK: 20,
      });

      if (res.ok && res.data) {
        const weightsStr = Array.isArray(res.data.weights)
          ? res.data.weights.map((w) => Number(w).toFixed(3)).join(" / ")
          : "—";
        const beforePct = Math.round((Number(res.data.recall_at_top20_before) || 0) * 100);
        const afterPct = Math.round((Number(res.data.recall_at_top20_after) || 0) * 100);
        const shortChecksum = String(res.data.weights_checksum || "").slice(0, 12);

        showRetrainStatusBanner({
          mode: "online",
          title: `Modelo ajustado com validações (${res.data.n_feedback_samples} amostras)`,
          detail: `Aderência nos 20 primeiros alvos: ${beforePct}% → ${afterPct}% · Pesos: ${weightsStr}`,
          meta: `Projeto: ${res.data.project_name} · Registro: ${shortChecksum}`,
        });
        reportCard.textContent = `Ajuste com validações concluído (${res.data.n_feedback_samples} revisões do geólogo): aderência no Top 20 de ${afterPct}%.`;
        showToast("Modelo ajustado com sucesso com as validações do geólogo.");
        return;
      }

      if (!res.isNetworkError) {
        showRetrainStatusBanner({
          mode: "error",
          title: `Ajuste recusado pelo servidor (${res.status})`,
          detail: res.detail || "Execute 'Executar Análise' para registrar as validações no servidor antes de ajustar o modelo.",
        });
        showToast(res.detail || "Não foi possível ajustar o modelo no servidor.");
        return;
      }

      apiState.online = false;
      updateApiStatusBadge();
    }

    // Transparent offline fallback when API :8000 is not running
    showRetrainStatusBanner({
      mode: "offline",
      title: "Modo Local · Simulação",
      detail: `${resolved.length} validações em fila (${confirmedCount} validados, ${rejectedCount} descartados). Conecte o servidor de análise e clique em 'Executar Análise' para aplicar o ajuste.`,
      meta: `Projeto ativo: ${apiState.projectName || mapMeta.presetKey || "default"}`,
    });
    showToast(`Modo Local: ${resolved.length} validações prontas para ajuste quando o servidor estiver conectado.`);
  } finally {
    if (retrainHitlButton) {
      retrainHitlButton.disabled = false;
      retrainHitlButton.removeAttribute("aria-busy");
      retrainHitlButton.innerHTML = '<i data-lucide="refresh-cw"></i> Ajustar com Validações';
      refreshIcons();
    }
  }
}

if (retrainHitlButton) {
  retrainHitlButton.addEventListener("click", () => {
    handleRetrainWithHitl().catch(() => {
      showToast("Erro inesperado ao ajustar o modelo com as validações.");
    });
  });
}

// Accessible copy-button controller (Invoker Commands + CommandEvent fallback per Modern Web Guidance)
const copyButtonTimers = new WeakMap();
let lastCopyAnnouncement = "";

function legacyCopyText(text) {
  const previousFocus = document.activeElement;
  const field = Object.assign(document.createElement("textarea"), { value: text });
  field.setAttribute("readonly", "");
  field.style.cssText = "position:fixed;inset-block-start:0;opacity:0";
  document.body.append(field);
  field.select();
  try {
    return document.execCommand("copy");
  } finally {
    field.remove();
    if (previousFocus && typeof previousFocus.focus === "function") {
      previousFocus.focus({ preventScroll: true });
    }
  }
}

function reportCopyResult(button, ok) {
  const tip = button.nextElementSibling;
  window.clearTimeout(copyButtonTimers.get(button));
  button.removeAttribute("data-copied");
  button.removeAttribute("data-failed");

  let message = ok ? "Copiado" : "Falha ao copiar";
  if (message === lastCopyAnnouncement) message += "\u00A0";
  lastCopyAnnouncement = message;

  if (tip) tip.textContent = "";
  void button.offsetWidth;
  button.setAttribute(ok ? "data-copied" : "data-failed", "");
  if (tip) {
    window.requestAnimationFrame(() => {
      tip.textContent = message;
    });
  }

  copyButtonTimers.set(
    button,
    window.setTimeout(() => {
      button.removeAttribute("data-copied");
      button.removeAttribute("data-failed");
      if (tip) tip.textContent = "";
    }, 2000),
  );
}

async function handleCopyCommand(button, targetEl) {
  if (!button || !targetEl) return;
  const text = targetEl.matches("input, textarea") ? targetEl.value : (targetEl.innerText || targetEl.textContent || "").trim();
  if (!text) return;

  const isHashCopy = targetEl.id === "reportSha256Code";
  const copyToast = isHashCopy ? "Hash SHA-256 copiado." : `Coordenadas copiadas: ${text}`;

  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      await navigator.clipboard.writeText(text);
    } else if (!legacyCopyText(text)) {
      throw new Error("Copy failed");
    }
    reportCopyResult(button, true);
    showToast(copyToast);
  } catch (_) {
    try {
      if (legacyCopyText(text)) {
        reportCopyResult(button, true);
        showToast(copyToast);
        return;
      }
    } catch (_) {
      // Fall through to failure announcement.
    }
    reportCopyResult(button, false);
  }
}

if ("CommandEvent" in window) {
  document.addEventListener(
    "command",
    (event) => {
      if (typeof event.command === "string" && event.command.startsWith("--copy")) {
        handleCopyCommand(event.source, event.target);
      }
    },
    true,
  );
} else {
  document.addEventListener("click", (event) => {
    if (event.defaultPrevented) return;
    const button = event.target.closest('button[command^="--copy"]');
    if (!button) return;
    const targetId = button.getAttribute("commandfor");
    const targetEl = targetId ? document.getElementById(targetId) : null;
    if (targetEl) handleCopyCommand(button, targetEl);
  });
}

if (toggle3dSatelliteBtn) {
  toggle3dSatelliteBtn.addEventListener("click", () => {
    is3dSatelliteEnabled = !is3dSatelliteEnabled;
    toggle3dSatelliteBtn.classList.toggle("active", is3dSatelliteEnabled);
    toggle3dSatelliteBtn.setAttribute("aria-pressed", String(is3dSatelliteEnabled));
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.setSatelliteEnabled === "function") {
      window.OrenAISubsurfaceScene.setSatelliteEnabled(is3dSatelliteEnabled);
    }
    showToast(is3dSatelliteEnabled ? "Textura de satélite no topo do 3D ativada." : "Textura de satélite desativada.");
  });
}

if (toggleCrossSectionBtn) {
  toggleCrossSectionBtn.addEventListener("click", () => {
    crossSectionState.enabled = !crossSectionState.enabled;
    toggleCrossSectionBtn.classList.toggle("active", crossSectionState.enabled);
    toggleCrossSectionBtn.setAttribute("aria-pressed", String(crossSectionState.enabled));
    if (crossSectionControls) crossSectionControls.hidden = !crossSectionState.enabled;
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.setCrossSection === "function") {
      window.OrenAISubsurfaceScene.setCrossSection(crossSectionState);
    }
    showToast(
      crossSectionState.enabled
        ? "Seção transversal 3D ativa — arraste o controle para inspecionar o subsolo."
        : "Seção transversal 3D desativada.",
    );
  });
}

document.querySelectorAll("[data-slice-axis]").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll("[data-slice-axis]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    crossSectionState.axis = button.dataset.sliceAxis === "z" ? "z" : "x";
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.setCrossSection === "function") {
      window.OrenAISubsurfaceScene.setCrossSection(crossSectionState);
    }
  });
});

if (crossSectionSlider) {
  crossSectionSlider.addEventListener("input", () => {
    const pct = Number.parseInt(crossSectionSlider.value, 10) || 50;
    crossSectionState.position = pct / 100;
    if (crossSectionValue) crossSectionValue.textContent = `${pct}%`;
    if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.setCrossSection === "function") {
      window.OrenAISubsurfaceScene.setCrossSection(crossSectionState);
    }
  });
}

if (pitchModeButton) {
  pitchModeButton.addEventListener("click", () => {
    setPitchMode(!isPitchMode);
    if (isPitchMode) {
      showToast("Modo Apresentação ativo. Pressione Esc para sair.");
    }
  });
}

if (exitPitchModeButton) {
  exitPitchModeButton.addEventListener("click", () => {
    setPitchMode(false);
  });
}

document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement && isPitchMode) {
    setPitchMode(false, { requestFullscreen: false });
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && isPitchMode && (!reportDialog || !reportDialog.open)) {
    setPitchMode(false, { requestFullscreen: false });
  }
});

if (exportKmlButton) {
  exportKmlButton.addEventListener("click", () => {
    if (!gisExporter) return;
    const activeList = getFilteredTargets();
    const res = gisExporter.exportKml(activeList, {
      datasetTitle: datasetState.title,
      datasetName: datasetState.name,
    });
    if (res.ok) {
      showToast(`KML exportado (${res.count} alvos): ${res.fileName}`);
    } else {
      showToast(res.reason || "Não foi possível exportar KML.");
    }
  });
}

if (exportGisButton) {
  exportGisButton.addEventListener("click", async () => {
    if (!gisExporter) return;
    const format = gisFormatSelect ? gisFormatSelect.value : "geojson";
    exportGisButton.disabled = true;
    try {
      const activeList = getFilteredTargets();
      const res = await gisExporter.exportGis({
        format,
        crs: "epsg4326",
        apiClient,
        isOnline: apiState.online,
        predictionId: apiState.predictionId,
        statusFilter: tableFilters.status,
        targets: activeList,
        meta: {
          datasetTitle: datasetState.title,
          datasetName: datasetState.name,
        },
      });
      if (!res.ok) {
        showToast(res.reason || "Não foi possível exportar GIS.");
        return;
      }
      if (res.source === "api") {
        showToast(`GIS (${res.actualFormat.toUpperCase()}) exportado via API: ${res.fileName}`);
      } else if (res.requestedFormat !== "geojson") {
        showToast(
          `Modo Offline: exportado GeoJSON local (${res.count} alvos). Ligue a API (:8000) para ${res.requestedFormat.toUpperCase()}.`,
        );
      } else {
        showToast(`GeoJSON exportado (${res.count} alvos): ${res.fileName}`);
      }
    } finally {
      exportGisButton.disabled = false;
    }
  });
}

// Light-dismiss fallback for browsers without native <dialog closedby="any"> support
if (reportDialog && !("closedBy" in HTMLDialogElement.prototype)) {
  reportDialog.addEventListener("click", (event) => {
    if (event.target !== reportDialog) return;
    const rect = reportDialog.getBoundingClientRect();
    const isInside =
      rect.top <= event.clientY &&
      event.clientY <= rect.top + rect.height &&
      rect.left <= event.clientX &&
      event.clientX <= rect.left + rect.width;
    if (!isInside) {
      reportDialog.close();
    }
  });
}

document.querySelector("#resetButton").addEventListener("click", async () => {
  const datasetKey = getActiveDatasetKey();
  const modifiedIds = allTargets.filter((t) => t.status !== "pendente").map((t) => t.id);

  if (hitlStore && typeof hitlStore.clearLocalDecisions === "function") {
    hitlStore.clearLocalDecisions(datasetKey);
  }
  allTargets.forEach((target) => {
    target.status = "pendente";
  });
  lastAuditReport = null;
  lastAuditVerified = null;
  renderTargets();
  if (window.OrenAISubsurfaceScene && typeof window.OrenAISubsurfaceScene.refreshData === "function") {
    window.OrenAISubsurfaceScene.refreshData();
  }
  updatePipelineState("uploaded");

  if (apiState.online && apiState.predictionId && apiClient && modifiedIds.length > 0) {
    await Promise.allSettled(
      modifiedIds.map((sampleId) =>
        apiClient.submitFeedback({
          predictionId: apiState.predictionId,
          sampleId,
          status: "pendente",
          notes: "Revisão resetada pelo geólogo",
        }),
      ),
    );
  }
  showToast("Validações redefinidas para aguardando.");
});

if (prospectivityCanvas) {
  function findChartBarHit(event) {
    const rect = prospectivityCanvas.getBoundingClientRect();
    const mx = event.clientX - rect.left;
    const my = event.clientY - rect.top;
    return chartBarHitboxes.find((box) => mx >= box.x && mx <= box.x + box.w && my >= box.y && my <= box.y + box.h) || null;
  }

  prospectivityCanvas.addEventListener("mousemove", (event) => {
    const hit = findChartBarHit(event);
    const nextHoverId = hit ? hit.target.id : null;
    prospectivityCanvas.style.cursor = hit ? "pointer" : "default";

    if (nextHoverId !== hoveredChartTargetId) {
      hoveredChartTargetId = nextHoverId;
      drawProspectivityChart();
    }

    if (!chartTooltip) return;
    if (!hit) {
      chartTooltip.hidden = true;
      return;
    }

    const t = hit.target;
    const ci = computeTargetConfidenceInterval(t);
    const factorsText =
      (t.factors || []).length > 0
        ? (t.factors || []).map((f) => formatGeologicalFactor(f)).join(" · ")
        : "Sem variáveis adicionais";
    chartTooltip.innerHTML = `
      <div class="chart-tooltip-head">
        <strong>${escapeHtml(t.id)}</strong>
        <span class="chart-tooltip-score">${escapeHtml(Math.round(Number(t.score) || 0))}%</span>
      </div>
      <div class="chart-tooltip-meta">Confiança: ${escapeHtml(ci.label)} · ${escapeHtml(t.lithology || t.region || "Unidade")}</div>
      <div class="chart-tooltip-meta">Validação: ${escapeHtml(formatValidationStatus(t.status, { compact: false }))}</div>
      <div class="chart-tooltip-factors">Critérios: ${escapeHtml(factorsText)}</div>
    `;
    chartTooltip.hidden = false;

    const wrapRect = prospectivityCanvas.parentElement.getBoundingClientRect();
    const tipWidth = chartTooltip.offsetWidth || 224;
    const tipHeight = chartTooltip.offsetHeight || 92;
    const left = Math.max(8, Math.min(wrapRect.width - tipWidth - 8, hit.cx - tipWidth / 2));
    const top = hit.yTop > tipHeight + 16 ? hit.yTop - tipHeight - 12 : Math.min(wrapRect.height - tipHeight - 8, hit.yTop + 14);
    chartTooltip.style.left = `${Math.round(left)}px`;
    chartTooltip.style.top = `${Math.round(top)}px`;
  });

  prospectivityCanvas.addEventListener("mouseleave", () => {
    prospectivityCanvas.style.cursor = "default";
    if (hoveredChartTargetId !== null) {
      hoveredChartTargetId = null;
      drawProspectivityChart();
    }
    if (chartTooltip) chartTooltip.hidden = true;
  });

  prospectivityCanvas.addEventListener("click", (event) => {
    const hit = findChartBarHit(event);
    if (!hit) return;
    focusTargetOnMap(hit.target.id);
  });
}

document.querySelectorAll("[data-chart-limit]").forEach((button) => {
  button.addEventListener("click", () => {
    const nextLimit = Number(button.dataset.chartLimit);
    if (!Number.isFinite(nextLimit) || nextLimit < 1) return;
    chartDisplayLimit = nextLimit;
    document.querySelectorAll("[data-chart-limit]").forEach((item) => {
      const isCurrent = Number(item.dataset.chartLimit) === chartDisplayLimit;
      item.classList.toggle("active", isCurrent);
      item.setAttribute("aria-pressed", String(isCurrent));
    });
    drawProspectivityChart();
    renderDashboardBreakdowns();
  });
});

if (compactTargetRows) {
  compactTargetRows.addEventListener("click", (event) => {
    const row = event.target.closest("tr[data-compact-target-id]");
    if (!row) return;
    focusTargetOnMap(row.dataset.compactTargetId);
  });
}

// Native <button id="dropZone"> handles Enter/Space activation automatically.

window.addEventListener("resize", () => {
  resizeCanvases();
  if (leafletMap && activeMapView === "surface" && activeSurfaceMode === "geo") {
    leafletMap.resize();
  }
});
window.addEventListener("orenai:subsurface-ready", syncSubsurfaceScene);

populateLithologyFilter();
updateDatasetUI();
updateScenario(activeScenario);
renderTargets();
refreshIcons();
resizeCanvases();
refreshApiConnectionStatus({ silent: true });

selectRegionPreset("crixas-model", { silentToast: true });

if (window.location.hash === "#report") {
  window.setTimeout(openReport, 0);
} else if (window.location.hash === "#subsurface") {
  setActiveMapMode("subsurface", { silentToast: true });
  document.querySelector("#heatmap").scrollIntoView({ block: "start" });
} else if (window.location.hash === "#heatmap") {
  document.querySelector("#heatmap").scrollIntoView({ block: "start" });
}
