import * as THREE from "./assets/three.module.js";
import { OrbitControls } from "./assets/three-addons/controls/OrbitControls.js";

const container = document.querySelector("#subsurfaceViewport");
const data = window.OrenAIMapData || { targets: [], terrainHotspots: [] };
const terrainEngine = window.OrenTerrain3D || null;

const layerConfig = {
  prospectivity: {
    metric: "score",
    threshold: 55,
    title: "Score MAPDA",
    heat: ["#f0d2a2", "#cc785c", "#a32e22"],
  },
  geochemistry: {
    metric: "geochem",
    threshold: 56,
    title: "Geoquimica",
    heat: ["#f5ddb0", "#d4843a", "#9e3620"],
  },
  risk: {
    metric: "risk",
    threshold: 34,
    title: "Risco",
    heat: ["#f2d0a4", "#d96b43", "#9b221c"],
  },
  uncertainty: {
    metric: "uncertaintyPct",
    threshold: 30,
    title: "Incerteza",
    heat: ["#93c5fd", "#0284c7", "#d97706"],
  },
};

const world = {
  width: 10,
  depth: 6.4,
  height: 3.4,
  skirtDepth: 0.48,
};

const RELIEF_COLS = 72;
const RELIEF_ROWS = 48;

let activeLayer = "prospectivity";
let activeView = "surface";
let renderer;
let scene;
let camera;
let controls;
let surfaceMesh;
let surfaceGeometry;
let surfaceMaterial;
let heatTexture;
let strataSkirtTexture;
let terrainSkirtGroup;
let volumeGroup;
let markerGroup;
let depthSliceGroup;
let crossSectionGroup;
let interactiveMarkers = [];
let targetPointsById = new Map();
let focusRing = null;
let selectedTargetId = null;
let animationFrame = 0;
let isReady = false;

let satelliteEnabled = true;
let satelliteCanvas = null;
let satelliteSignature = "";
let satelliteLoadToken = 0;

let reliefEnabled = true;
let reliefExaggeration = 2.0;
let activeReliefGrid = null;
let rawDemHeights = null;
let demSignature = "";
let demLoadToken = 0;

const raycaster = new THREE.Raycaster();
const pointerNdc = new THREE.Vector2();
let pointerDownPos = null;

const crossSection = {
  enabled: false,
  axis: "x",
  position: 0.5,
};
const clippingPlane = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0);

function activeClippingPlanes() {
  return crossSection.enabled ? [clippingPlane] : [];
}

function getEffectiveExaggeration() {
  return reliefEnabled ? reliefExaggeration : 0;
}

function getActiveGeoBounds() {
  const meta = data.meta || {};
  const bounds = meta.geoBounds;
  if (
    bounds &&
    Number.isFinite(bounds.minLat) &&
    Number.isFinite(bounds.maxLat) &&
    Number.isFinite(bounds.minLon) &&
    Number.isFinite(bounds.maxLon)
  ) {
    return bounds;
  }
  return terrainEngine ? terrainEngine.DEFAULT_BOUNDS : null;
}

function terrainYAt(u, v) {
  if (!reliefEnabled || !activeReliefGrid || typeof activeReliefGrid.sampleWorldHeight !== "function") {
    return 0;
  }
  return activeReliefGrid.sampleWorldHeight(u, v);
}

function metricValue(hotspot) {
  const config = layerConfig[activeLayer] || layerConfig.prospectivity;
  const val = hotspot[config.metric];
  if (Number.isFinite(Number(val))) return Number(val);
  if (activeLayer === "uncertainty") {
    return Math.min(95, Math.max(20, Math.round((hotspot.risk || 30) * 1.15)));
  }
  return hotspot.score || 0;
}

function metricIntensity(hotspot) {
  const value = metricValue(hotspot);
  const divisor = activeLayer === "risk" ? 72 : activeLayer === "uncertainty" ? 85 : 92;
  return THREE.MathUtils.clamp(value / divisor, 0.18, 1);
}

function toWorld(x, y, elevation = 0) {
  return new THREE.Vector3((x - 0.5) * world.width, elevation, (y - 0.5) * world.depth);
}

function hexToColor(hex) {
  return new THREE.Color(hex);
}

function setObjectOpacity(object, opacity) {
  object.traverse((child) => {
    if (child.material && child.userData?.preserveOpacity !== true) {
      child.material.opacity = opacity;
      child.material.needsUpdate = true;
    }
  });
}

function createRenderer() {
  const isMobile = /iPhone|iPad|Android/i.test(navigator.userAgent || "");
  renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: true,
    preserveDrawingBuffer: true,
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile ? 1 : 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.06;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.localClippingEnabled = true;
  container.appendChild(renderer.domElement);
  attachPointerInteractions();
}

function createScene() {
  scene = new THREE.Scene();
  // Clean editorial obsidian-stage fog matching entrada.html (#141413)
  scene.fog = new THREE.Fog(0x161614, 15, 32);

  camera = new THREE.PerspectiveCamera(38, 1, 0.1, 80);
  camera.position.set(6.5, 3.65, 7.9);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0.1, -1.2, 0.05);
  controls.enableDamping = true;
  controls.dampingFactor = 0.07;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.28;
  controls.minDistance = 5.4;
  controls.maxDistance = 15.5;
  controls.minPolarAngle = 0.28;
  controls.maxPolarAngle = 1.44;
  controls.update();

  const ambient = new THREE.HemisphereLight(0xfaf8f2, 0x3b352d, 1.55);
  scene.add(ambient);

  const key = new THREE.DirectionalLight(0xfff7ec, 2.4);
  key.position.set(-4.2, 7.2, 4.8);
  key.castShadow = true;
  scene.add(key);

  const rim = new THREE.DirectionalLight(0xd7e0ea, 0.72);
  rim.position.set(5.4, 3.0, -5.2);
  scene.add(rim);

  const warm = new THREE.PointLight(0xcc785c, 2.0, 11);
  warm.position.set(2.2, -1.9, 1.1);
  scene.add(warm);
}

function computeLocalReliefGrid() {
  const bounds = getActiveGeoBounds();
  if (terrainEngine && typeof terrainEngine.computeTerrainReliefGrid === "function") {
    activeReliefGrid = terrainEngine.computeTerrainReliefGrid(
      bounds,
      { cols: RELIEF_COLS, rows: RELIEF_ROWS },
      {
        exaggeration: getEffectiveExaggeration(),
        externalHeights: rawDemHeights,
      },
    );
    return activeReliefGrid;
  }
  activeReliefGrid = null;
  return null;
}

function buildFallbackEsriUrl(zoom, x, y) {
  return `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${zoom}/${y}/${x}`;
}

function requestSatelliteTextureForBounds() {
  const meta = data.meta || {};
  const bounds = meta.geoBounds;
  if (
    !satelliteEnabled ||
    meta.coordinateMode !== "geographic" ||
    !bounds ||
    !Number.isFinite(bounds.minLat) ||
    !Number.isFinite(bounds.maxLat) ||
    !Number.isFinite(bounds.minLon) ||
    !Number.isFinite(bounds.maxLon)
  ) {
    satelliteCanvas = null;
    satelliteSignature = "";
    return;
  }

  const sig = `${bounds.minLat.toFixed(4)}|${bounds.maxLat.toFixed(4)}|${bounds.minLon.toFixed(4)}|${bounds.maxLon.toFixed(4)}`;
  if (sig === satelliteSignature && satelliteCanvas) return;
  satelliteSignature = sig;
  satelliteCanvas = null;

  const token = ++satelliteLoadToken;
  const loader =
    terrainEngine && typeof terrainEngine.fetchEsriImageryCanvas === "function"
      ? terrainEngine.fetchEsriImageryCanvas(bounds, { outWidth: 1024, outHeight: 656 })
      : new Promise((resolve) => {
          const img = new Image();
          img.crossOrigin = "anonymous";
          img.onload = () => {
            const c = document.createElement("canvas");
            c.width = 256;
            c.height = 256;
            c.getContext("2d").drawImage(img, 0, 0, 256, 256);
            resolve({ canvas: c });
          };
          img.onerror = () => resolve(null);
          img.src = buildFallbackEsriUrl(11, 739, 1107);
        });

  loader.then((result) => {
    if (token !== satelliteLoadToken || !satelliteEnabled) return;
    if (!result || !result.canvas) return;
    satelliteCanvas = result.canvas;
    if (isReady) {
      updateHeatLayer();
      renderer.render(scene, camera);
    }
  });
}

function requestDemReliefForBounds() {
  const meta = data.meta || {};
  const bounds = meta.geoBounds;
  if (
    !terrainEngine ||
    typeof terrainEngine.fetchTerrariumDemGrid !== "function" ||
    meta.coordinateMode !== "geographic" ||
    !bounds ||
    !Number.isFinite(bounds.minLat)
  ) {
    rawDemHeights = null;
    demSignature = "";
    computeLocalReliefGrid();
    return;
  }

  const sig = `${bounds.minLat.toFixed(4)}|${bounds.maxLat.toFixed(4)}|${bounds.minLon.toFixed(4)}|${bounds.maxLon.toFixed(4)}`;
  if (sig === demSignature && rawDemHeights) {
    computeLocalReliefGrid();
    return;
  }

  demSignature = sig;
  rawDemHeights = null;
  computeLocalReliefGrid();

  const token = ++demLoadToken;
  terrainEngine
    .fetchTerrariumDemGrid(bounds, { cols: RELIEF_COLS, rows: RELIEF_ROWS }, { exaggeration: getEffectiveExaggeration() })
    .then((grid) => {
      if (token !== demLoadToken || !grid || !grid.heightsMeters) return;
      rawDemHeights = grid.heightsMeters;
      computeLocalReliefGrid();
      if (isReady) {
        applyReliefToTerrainMesh();
        rebuildTerrainSkirts();
        createMarkers();
        updateHeatLayer();
        renderer.render(scene, camera);
      }
    });
}

function createHeatTexture() {
  const config = layerConfig[activeLayer] || layerConfig.prospectivity;
  let canvas;
  if (terrainEngine && typeof terrainEngine.composeTerrainSurfaceCanvas === "function") {
    canvas = terrainEngine.composeTerrainSurfaceCanvas({
      width: 1024,
      height: 656,
      satelliteEnabled,
      satelliteCanvas,
      reliefGrid: activeReliefGrid,
      hotspots: data.terrainHotspots || [],
      heatStops: config.heat,
      metricIntensity,
      showContours: true,
    });
  } else {
    canvas = document.createElement("canvas");
    canvas.width = 1024;
    canvas.height = 656;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ece9df";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (satelliteEnabled && satelliteCanvas) {
      ctx.drawImage(satelliteCanvas, 0, 0, canvas.width, canvas.height);
    }
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return texture;
}

function createStrataSkirtTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 128;
  const ctx = canvas.getContext("2d");

  // Layered geological bedrock / greenstone / saprolite strata bands
  const grad = ctx.createLinearGradient(0, 0, 0, canvas.height);
  grad.addColorStop(0, "#7c6753");
  grad.addColorStop(0.18, "#645546");
  grad.addColorStop(0.45, "#484239");
  grad.addColorStop(0.74, "#35322d");
  grad.addColorStop(1, "#242320");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle folded foliation / strata lines
  const bandColors = [
    "rgba(204, 120, 92, 0.22)",
    "rgba(235, 224, 206, 0.14)",
    "rgba(168, 91, 63, 0.18)",
    "rgba(250, 249, 245, 0.08)",
  ];
  for (let b = 0; b < 6; b += 1) {
    ctx.strokeStyle = bandColors[b % bandColors.length];
    ctx.lineWidth = b % 2 === 0 ? 2 : 1.2;
    ctx.beginPath();
    const baseY = 18 + b * 18;
    for (let x = 0; x <= canvas.width; x += 16) {
      const wave = Math.sin((x / canvas.width) * Math.PI * 4 + b * 0.9) * 5;
      if (x === 0) ctx.moveTo(x, baseY + wave);
      else ctx.lineTo(x, baseY + wave);
    }
    ctx.stroke();
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  return tex;
}

function applyReliefToTerrainMesh() {
  if (!surfaceGeometry) return;
  const positions = surfaceGeometry.attributes.position;
  const count = positions.count;
  const heights = activeReliefGrid && activeReliefGrid.worldHeights ? activeReliefGrid.worldHeights : null;
  const useHeights = reliefEnabled && heights && heights.length === count;

  for (let idx = 0; idx < count; idx += 1) {
    const y = useHeights ? heights[idx] : 0;
    positions.setY(idx, y);
  }
  positions.needsUpdate = true;
  surfaceGeometry.computeVertexNormals();
}

function buildSkirtStripGeometry(edgePoints, bottomY) {
  const n = edgePoints.length;
  const positions = new Float32Array(n * 2 * 3);
  const uvs = new Float32Array(n * 2 * 2);
  const indices = [];

  for (let i = 0; i < n; i += 1) {
    const pt = edgePoints[i];
    const u = n > 1 ? i / (n - 1) : 0;
    const topIdx = i * 2;
    const botIdx = topIdx + 1;

    positions[topIdx * 3] = pt.x;
    positions[topIdx * 3 + 1] = pt.y;
    positions[topIdx * 3 + 2] = pt.z;
    uvs[topIdx * 2] = u;
    uvs[topIdx * 2 + 1] = 1;

    positions[botIdx * 3] = pt.x;
    positions[botIdx * 3 + 1] = bottomY;
    positions[botIdx * 3 + 2] = pt.z;
    uvs[botIdx * 2] = u;
    uvs[botIdx * 2 + 1] = 0;

    if (i < n - 1) {
      const a = topIdx;
      const b = botIdx;
      const c = topIdx + 2;
      const d = botIdx + 2;
      indices.push(a, b, c, c, b, d);
    }
  }

  const geom = new THREE.BufferGeometry();
  geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geom.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geom.setIndex(indices);
  geom.computeVertexNormals();
  return geom;
}

function rebuildTerrainSkirts() {
  if (terrainSkirtGroup) {
    scene.remove(terrainSkirtGroup);
    disposeGroup(terrainSkirtGroup);
  }
  terrainSkirtGroup = new THREE.Group();

  if (!strataSkirtTexture) {
    strataSkirtTexture = createStrataSkirtTexture();
  }

  const planes = activeClippingPlanes();
  const bottomY = -world.skirtDepth;
  const skirtMat = new THREE.MeshStandardMaterial({
    map: strataSkirtTexture,
    roughness: 0.86,
    metalness: 0.04,
    transparent: true,
    opacity: 0.92,
    side: THREE.DoubleSide,
    clippingPlanes: planes,
  });

  const rimMat = new THREE.LineBasicMaterial({
    color: 0xcc785c,
    transparent: true,
    opacity: 0.55,
    clippingPlanes: planes,
  });

  const northEdge = [];
  const southEdge = [];
  for (let c = 0; c < RELIEF_COLS; c += 1) {
    const u = c / (RELIEF_COLS - 1);
    const x = (u - 0.5) * world.width;
    northEdge.push(new THREE.Vector3(x, terrainYAt(u, 0), -world.depth / 2));
    southEdge.push(new THREE.Vector3(x, terrainYAt(u, 1), world.depth / 2));
  }

  const westEdge = [];
  const eastEdge = [];
  for (let r = 0; r < RELIEF_ROWS; r += 1) {
    const v = r / (RELIEF_ROWS - 1);
    const z = (v - 0.5) * world.depth;
    westEdge.push(new THREE.Vector3(-world.width / 2, terrainYAt(0, v), z));
    eastEdge.push(new THREE.Vector3(world.width / 2, terrainYAt(1, v), z));
  }

  [northEdge, southEdge, westEdge, eastEdge].forEach((edgePts) => {
    const geom = buildSkirtStripGeometry(edgePts, bottomY);
    const mesh = new THREE.Mesh(geom, skirtMat);
    mesh.receiveShadow = true;
    terrainSkirtGroup.add(mesh);

    const rimLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(edgePts), rimMat);
    rimLine.position.y = 0.008;
    terrainSkirtGroup.add(rimLine);
  });

  scene.add(terrainSkirtGroup);
}

function createSurface() {
  computeLocalReliefGrid();
  heatTexture = createHeatTexture();

  surfaceGeometry = new THREE.PlaneGeometry(world.width, world.depth, RELIEF_COLS - 1, RELIEF_ROWS - 1);
  // Rotate once into XZ plane so row 0 = North (-Z) and col 0 = West (-X)
  surfaceGeometry.rotateX(-Math.PI / 2);
  applyReliefToTerrainMesh();

  surfaceMaterial = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    map: heatTexture,
    roughness: 0.78,
    metalness: 0.04,
    transparent: true,
    opacity: satelliteEnabled && satelliteCanvas ? 0.94 : 0.88,
    side: THREE.DoubleSide,
    clippingPlanes: activeClippingPlanes(),
  });

  surfaceMesh = new THREE.Mesh(surfaceGeometry, surfaceMaterial);
  surfaceMesh.position.y = 0;
  surfaceMesh.receiveShadow = true;
  surfaceMesh.castShadow = true;
  scene.add(surfaceMesh);

  rebuildTerrainSkirts();
}

function createBoundingVolume() {
  const box = new THREE.BoxGeometry(world.width, world.height, world.depth);
  const edges = new THREE.EdgesGeometry(box);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({
      color: 0xa69f91,
      transparent: true,
      opacity: 0.24,
    }),
  );
  line.position.y = -world.height / 2;
  scene.add(line);

  const bottom = new THREE.Mesh(
    new THREE.PlaneGeometry(world.width, world.depth),
    new THREE.MeshBasicMaterial({
      color: 0x22211e,
      transparent: true,
      opacity: 0.56,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
  );
  bottom.rotation.x = -Math.PI / 2;
  bottom.position.y = -world.height;
  scene.add(bottom);
}

function createDepthSlices() {
  if (depthSliceGroup) {
    scene.remove(depthSliceGroup);
    disposeGroup(depthSliceGroup);
  }
  depthSliceGroup = new THREE.Group();
  const planes = activeClippingPlanes();

  const sliceMaterial = new THREE.MeshBasicMaterial({
    color: 0x9c9281,
    transparent: true,
    opacity: 0.055,
    side: THREE.DoubleSide,
    depthWrite: false,
    clippingPlanes: planes,
  });
  const lineMaterial = new THREE.LineBasicMaterial({
    color: 0x9f9789,
    transparent: true,
    opacity: 0.26,
    clippingPlanes: planes,
  });

  [-0.92, -1.78, -2.64].forEach((level) => {
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(world.width, world.depth), sliceMaterial.clone());
    plane.rotation.x = -Math.PI / 2;
    plane.position.y = level;
    depthSliceGroup.add(plane);

    const edgeGeometry = new THREE.EdgesGeometry(new THREE.PlaneGeometry(world.width, world.depth));
    const edge = new THREE.LineSegments(edgeGeometry, lineMaterial);
    edge.rotation.x = -Math.PI / 2;
    edge.position.y = level + 0.01;
    depthSliceGroup.add(edge);
  });

  scene.add(depthSliceGroup);
}

function createCrossSectionTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");

  // Geological strata cross-section backdrop for editorial dark stage
  const strata = ctx.createLinearGradient(0, 0, 0, canvas.height);
  strata.addColorStop(0, "rgba(124, 103, 83, 0.52)");
  strata.addColorStop(0.28, "rgba(76, 68, 59, 0.44)");
  strata.addColorStop(0.66, "rgba(48, 45, 41, 0.42)");
  strata.addColorStop(1, "rgba(28, 27, 25, 0.48)");
  ctx.fillStyle = strata;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle horizontal depth guides
  ctx.strokeStyle = "rgba(204, 120, 92, 0.34)";
  ctx.lineWidth = 1;
  ctx.setLineDash([6, 6]);
  [0.27, 0.52, 0.78].forEach((ratio) => {
    const y = canvas.height * ratio;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(canvas.width, y);
    ctx.stroke();
  });
  ctx.setLineDash([]);

  // Project nearby hotspots onto the cut wall
  const config = layerConfig[activeLayer] || layerConfig.prospectivity;
  const sliceNorm = crossSection.position;
  data.terrainHotspots.forEach((hotspot, idx) => {
    const distFromCut =
      crossSection.axis === "x"
        ? Math.abs(hotspot.x - sliceNorm)
        : Math.abs(hotspot.y - sliceNorm);
    const proximity = Math.max(0, 1 - distFromCut / 0.36);
    if (proximity <= 0.04) return;

    const intensity = metricIntensity(hotspot) * proximity;
    const u = crossSection.axis === "x" ? hotspot.y : hotspot.x;
    const cx = u * canvas.width;
    const cy = canvas.height * (0.34 + intensity * 0.36 + (idx % 3) * 0.05);
    const rx = canvas.width * (0.12 + intensity * 0.14);
    const ry = canvas.height * (0.16 + intensity * 0.18);

    const grad = ctx.createRadialGradient(cx, cy, 2, cx, cy, Math.max(rx, ry));
    grad.addColorStop(0, `${config.heat[2]}d8`);
    grad.addColorStop(0.45, `${config.heat[1]}96`);
    grad.addColorStop(1, `${config.heat[0]}00`);
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
    ctx.fill();
  });

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function updateCrossSectionVisuals() {
  if (crossSectionGroup) {
    scene.remove(crossSectionGroup);
    crossSectionGroup.traverse((child) => {
      if (child.geometry) child.geometry.dispose();
      if (child.material) {
        if (child.material.map) child.material.map.dispose();
        child.material.dispose();
      }
    });
    crossSectionGroup = null;
  }

  const posNorm = THREE.MathUtils.clamp(Number(crossSection.position) || 0.5, 0.04, 0.96);
  if (crossSection.axis === "z") {
    const worldZ = (posNorm - 0.5) * world.depth;
    clippingPlane.set(new THREE.Vector3(0, 0, -1), worldZ);
  } else {
    const worldX = (posNorm - 0.5) * world.width;
    clippingPlane.set(new THREE.Vector3(-1, 0, 0), worldX);
  }

  if (surfaceMaterial) {
    surfaceMaterial.clippingPlanes = activeClippingPlanes();
    surfaceMaterial.needsUpdate = true;
  }

  if (!crossSection.enabled) return;

  crossSectionGroup = new THREE.Group();
  const isZ = crossSection.axis === "z";
  const samples = isZ ? RELIEF_COLS : RELIEF_ROWS;
  const topProfile = [];
  for (let i = 0; i < samples; i += 1) {
    const t = i / (samples - 1);
    if (isZ) {
      const worldX = (t - 0.5) * world.width;
      const worldZ = (posNorm - 0.5) * world.depth;
      topProfile.push(new THREE.Vector3(worldX, terrainYAt(t, posNorm), worldZ));
    } else {
      const worldX = (posNorm - 0.5) * world.width;
      const worldZ = (t - 0.5) * world.depth;
      topProfile.push(new THREE.Vector3(worldX, terrainYAt(posNorm, t), worldZ));
    }
  }

  // Build terrain-conforming cross-section curtain down to -world.height
  const geom = buildSkirtStripGeometry(topProfile, -world.height);
  const tex = createCrossSectionTexture();
  const mat = new THREE.MeshBasicMaterial({
    map: tex,
    transparent: true,
    opacity: 0.84,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const wall = new THREE.Mesh(geom, mat);
  crossSectionGroup.add(wall);

  // Crisp terracotta clay topographic profile outline on the cut face
  const outlinePoints = [
    ...topProfile,
    new THREE.Vector3(topProfile[topProfile.length - 1].x, -world.height, topProfile[topProfile.length - 1].z),
    new THREE.Vector3(topProfile[0].x, -world.height, topProfile[0].z),
    topProfile[0],
  ];
  const frame = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(outlinePoints),
    new THREE.LineBasicMaterial({
      color: 0xcc785c,
      transparent: true,
      opacity: 0.92,
    }),
  );
  crossSectionGroup.add(frame);
  scene.add(crossSectionGroup);
}

function createTextSprite(text, color = "#141413", borderColor = "rgba(204, 120, 92, 0.58)") {
  const canvas = document.createElement("canvas");
  const measureCtx = canvas.getContext("2d");
  const font = "700 24px Archivo, Inter, Segoe UI, Arial, sans-serif";
  measureCtx.font = font;
  const textWidth = Math.ceil(measureCtx.measureText(text).width);
  canvas.width = Math.max(116, textWidth + 36);
  canvas.height = 54;

  const ctx = canvas.getContext("2d");
  ctx.font = font;
  ctx.fillStyle = "rgba(250, 249, 245, 0.95)";
  ctx.strokeStyle = borderColor;
  ctx.lineWidth = 2.6;
  ctx.beginPath();
  ctx.roundRect(4, 5, canvas.width - 8, canvas.height - 10, 14);
  ctx.fill();
  ctx.stroke();

  ctx.fillStyle = color;
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  ctx.fillText(text, canvas.width / 2, canvas.height / 2 + 1);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthWrite: false,
  });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(canvas.width / 178, 0.31, 1);
  return sprite;
}

function createDepthScaleLabels() {
  const edgeSurfaceY = terrainYAt(0.05, 0.96);
  const ticks = [
    { y: edgeSurfaceY + 0.14, label: "0 m" },
    { y: -0.92, label: "-150 m" },
    { y: -1.78, label: "-300 m" },
    { y: -2.64, label: "-450 m" },
  ];
  ticks.forEach((tick) => {
    const sprite = createTextSprite(tick.label, "#55524b", "rgba(227, 224, 213, 0.72)");
    sprite.scale.multiplyScalar(0.72);
    sprite.position.set(-world.width / 2 + 0.45, tick.y, world.depth / 2 - 0.12);
    markerGroup.add(sprite);
  });
}

function createMarkers() {
  if (markerGroup) {
    scene.remove(markerGroup);
    markerGroup.traverse((child) => {
      if (child.geometry) child.geometry.dispose();
      if (child.material) {
        if (child.material.map) child.material.map.dispose();
        child.material.dispose();
      }
    });
  }
  markerGroup = new THREE.Group();
  interactiveMarkers = [];
  targetPointsById.clear();
  createDepthScaleLabels();

  // Background geochemical sample cloud draped directly onto elevated terrain
  const bgPoints = Array.isArray(data.samplePoints) ? data.samplePoints : [];
  if (bgPoints.length > 0) {
    const bgPositions = [];
    const bgColors = [];
    bgPoints.forEach((sp) => {
      const surfaceY = terrainYAt(sp.x, sp.y);
      const pt = toWorld(sp.x, sp.y, surfaceY + 0.045);
      bgPositions.push(pt.x, pt.y, pt.z);
      const col = new THREE.Color(sp.score >= 80 ? 0xc93b2b : sp.score >= 65 ? 0xe08d4f : 0xcbc6ba);
      bgColors.push(col.r, col.g, col.b);
    });
    const bgGeom = new THREE.BufferGeometry();
    bgGeom.setAttribute("position", new THREE.Float32BufferAttribute(bgPositions, 3));
    bgGeom.setAttribute("color", new THREE.Float32BufferAttribute(bgColors, 3));
    const bgCloud = new THREE.Points(
      bgGeom,
      new THREE.PointsMaterial({
        size: 0.072,
        vertexColors: true,
        transparent: true,
        opacity: 0.65,
        depthWrite: false,
      }),
    );
    bgCloud.userData.preserveOpacity = true;
    markerGroup.add(bgCloud);
  }

  const markerGeometry = new THREE.SphereGeometry(0.088, 24, 14);
  const footRingGeometry = new THREE.RingGeometry(0.085, 0.125, 24);
  const placedLabels = [];

  data.targets.forEach((target, idx) => {
    const surfaceY = terrainYAt(target.x, target.y);
    const groundPt = toWorld(target.x, target.y, surfaceY + 0.015);
    const point = toWorld(target.x, target.y, surfaceY + 0.14);
    const isRejected = target.status === "rejeitado";
    const isConfirmed = target.status === "confirmado";
    const colorHex = isRejected ? 0xd94b37 : isConfirmed ? 0x3b9c64 : 0xcc785c;
    const borderCss = isRejected
      ? "rgba(217, 75, 55, 0.65)"
      : isConfirmed
        ? "rgba(59, 156, 100, 0.65)"
        : "rgba(204, 120, 92, 0.65)";

    // Surface anchor ring + pin stalk anchored directly to elevated DEM topography
    const footRing = new THREE.Mesh(
      footRingGeometry,
      new THREE.MeshBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: 0.85,
        side: THREE.DoubleSide,
      }),
    );
    footRing.rotation.x = -Math.PI / 2;
    footRing.position.copy(groundPt);
    markerGroup.add(footRing);

    const anchorStem = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([groundPt, point]),
      new THREE.LineBasicMaterial({ color: 0xfaf9f5, transparent: true, opacity: 0.72 }),
    );
    markerGroup.add(anchorStem);

    const marker = new THREE.Mesh(
      markerGeometry,
      new THREE.MeshStandardMaterial({
        color: colorHex,
        emissive: colorHex,
        emissiveIntensity: 0.22,
        roughness: 0.38,
        metalness: 0.1,
      }),
    );
    marker.position.copy(point);
    marker.castShadow = true;
    marker.userData.targetId = target.id;
    markerGroup.add(marker);
    interactiveMarkers.push(marker);
    targetPointsById.set(target.id, point.clone());

    // De-conflict label positions vertically and radially when markers cluster
    let labelY = point.y + 0.36;
    let offsetX = 0.26;
    let offsetZ = 0.05;
    for (let attempt = 0; attempt < 12; attempt += 1) {
      const candidate = new THREE.Vector3(point.x + offsetX, labelY, point.z + offsetZ);
      const collides = placedLabels.some(
        (prev) => Math.hypot(prev.x - candidate.x, prev.z - candidate.z) < 1.65 && Math.abs(prev.y - candidate.y) < 0.38,
      );
      if (!collides) break;
      const angle = (idx * 1.15 + attempt * 0.95) % (Math.PI * 2);
      offsetX = Math.cos(angle) * (0.55 + attempt * 0.16);
      offsetZ = Math.sin(angle) * (0.42 + attempt * 0.12);
      labelY = point.y + 0.36 + (attempt % 4) * 0.36;
    }

    const labelPos = new THREE.Vector3(point.x + offsetX, labelY, point.z + offsetZ);
    placedLabels.push(labelPos);

    const stemGeom = new THREE.BufferGeometry().setFromPoints([
      point,
      labelPos.clone().add(new THREE.Vector3(0, -0.14, 0)),
    ]);
    const stem = new THREE.Line(
      stemGeom,
      new THREE.LineBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: 0.65,
      }),
    );
    stem.userData.preserveOpacity = true;
    markerGroup.add(stem);

    const shortLabel = target.id.replace("AM-", "A");
    const label = createTextSprite(shortLabel, "#141413", borderCss);
    label.position.copy(labelPos);
    markerGroup.add(label);
  });

  if (selectedTargetId && targetPointsById.has(selectedTargetId)) {
    const focusPt = targetPointsById.get(selectedTargetId);
    const ringGeom = new THREE.RingGeometry(0.15, 0.23, 32);
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0xf5c06b,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.96,
    });
    focusRing = new THREE.Mesh(ringGeom, ringMat);
    focusRing.rotation.x = -Math.PI / 2;
    focusRing.position.set(focusPt.x, focusPt.y - 0.11, focusPt.z);
    markerGroup.add(focusRing);
  } else {
    focusRing = null;
  }

  scene.add(markerGroup);
}

function createDropLine(hotspot, center) {
  const surfaceY = terrainYAt(hotspot.x, hotspot.y);
  const surface = toWorld(hotspot.x, hotspot.y, surfaceY);
  const geometry = new THREE.BufferGeometry().setFromPoints([surface, center]);
  const line = new THREE.Line(
    geometry,
    new THREE.LineDashedMaterial({
      color: 0xc2b9a8,
      dashSize: 0.09,
      gapSize: 0.08,
      transparent: true,
      opacity: 0.48,
    }),
  );
  line.computeLineDistances();
  return line;
}

function createDensityCloud(hotspot, center, index, intensity, colorStops) {
  const count = Math.round(150 + intensity * 170);
  const positions = [];
  const colors = [];
  const colorA = hexToColor(colorStops[0]);
  const colorB = hexToColor(colorStops[1]);
  const colorC = hexToColor(colorStops[2]);

  for (let i = 0; i < count; i += 1) {
    const seed = (i + 1) * (index + 2);
    const rx = Math.sin(seed * 12.9898) * 43758.5453;
    const rz = Math.sin(seed * 78.233) * 24634.6345;
    const ry = Math.sin(seed * 37.719) * 17321.9171;
    const nx = (rx - Math.floor(rx) - 0.5) * 1.55;
    const ny = (ry - Math.floor(ry) - 0.5) * 0.62;
    const nz = (rz - Math.floor(rz) - 0.5) * 1.05;
    const taper = 1 - Math.min(0.72, Math.sqrt(nx * nx + nz * nz) * 0.34);
    positions.push(
      center.x + nx * (0.78 + intensity * 0.55),
      center.y + ny * (0.62 + intensity * 0.34) * taper,
      center.z + nz * (0.56 + intensity * 0.52),
    );
    const mixed = colorA
      .clone()
      .lerp(colorB, Math.min(1, intensity * 0.9))
      .lerp(colorC, i / count > 0.72 ? 0.5 : 0.12);
    colors.push(mixed.r, mixed.g, mixed.b);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  return new THREE.Points(
    geometry,
    new THREE.PointsMaterial({
      size: 0.068,
      transparent: true,
      opacity: 0.82,
      vertexColors: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      clippingPlanes: activeClippingPlanes(),
    }),
  );
}

function createVolumeBlob(hotspot, index, config) {
  const intensity = metricIntensity(hotspot);
  const center = toWorld(
    hotspot.x + Math.sin(index * 2.13) * 0.02,
    hotspot.y + Math.cos(index * 1.77) * 0.025,
    -1.15 - intensity * 1.12 - index * 0.12,
  );

  const group = new THREE.Group();
  group.add(createDropLine(hotspot, center));

  const baseRotation = new THREE.Euler(-0.16, -0.62 + index * 0.28, 0.1);
  const sphere = new THREE.SphereGeometry(1, 48, 24);
  const scales = [
    [1.18 + intensity * 0.48, 0.36 + intensity * 0.14, 0.68 + intensity * 0.32, 0.18],
    [0.78 + intensity * 0.38, 0.26 + intensity * 0.12, 0.46 + intensity * 0.24, 0.38],
    [0.44 + intensity * 0.26, 0.16 + intensity * 0.08, 0.28 + intensity * 0.16, 0.78],
  ];

  // Surface footprint ring anchored right on top of the elevated terrain
  const surfaceY = terrainYAt(hotspot.x, hotspot.y);
  const surfaceCenter = toWorld(hotspot.x, hotspot.y, surfaceY + 0.03);
  const ringGeom = new THREE.RingGeometry(0.32 + intensity * 0.18, 0.37 + intensity * 0.22, 48);
  const ringMat = new THREE.MeshBasicMaterial({
    color: config.heat[1],
    transparent: true,
    opacity: 0.56,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const ring = new THREE.Mesh(ringGeom, ringMat);
  ring.rotation.x = -Math.PI / 2;
  ring.position.copy(surfaceCenter);
  group.add(ring);

  scales.forEach((scale, layerIndex) => {
    const color = layerIndex === 0 ? config.heat[0] : layerIndex === 1 ? config.heat[1] : config.heat[2];
    const material = new THREE.MeshPhysicalMaterial({
      color,
      emissive: layerIndex === 2 ? 0x5c1810 : 0x33120b,
      emissiveIntensity: activeLayer === "uncertainty" ? 0.08 : layerIndex === 2 ? 0.24 : 0.1,
      roughness: 0.44,
      clearcoat: 0.14,
      transmission: layerIndex === 0 ? 0.08 : 0,
      transparent: true,
      opacity: scale[3],
      side: THREE.DoubleSide,
      depthWrite: false,
      clippingPlanes: activeClippingPlanes(),
    });
    const mesh = new THREE.Mesh(sphere, material);
    mesh.position.copy(center).add(new THREE.Vector3(layerIndex * 0.08, layerIndex * 0.045, -layerIndex * 0.05));
    mesh.rotation.copy(baseRotation);
    mesh.scale.set(scale[0], scale[1], scale[2]);
    mesh.castShadow = true;
    group.add(mesh);
  });

  group.add(createDensityCloud(hotspot, center, index, intensity, config.heat));
  return group;
}

function disposeGroup(group) {
  group.traverse((child) => {
    if (child.geometry) child.geometry.dispose();
    if (child.material) {
      if (Array.isArray(child.material)) {
        child.material.forEach((material) => material.dispose());
      } else {
        child.material.dispose();
      }
    }
  });
  group.clear();
}

function rebuildVolumes() {
  if (volumeGroup) {
    scene.remove(volumeGroup);
    disposeGroup(volumeGroup);
  }

  const config = layerConfig[activeLayer] || layerConfig.prospectivity;
  volumeGroup = new THREE.Group();

  data.terrainHotspots
    .filter((hotspot) => metricValue(hotspot) >= config.threshold)
    .sort((left, right) => metricValue(left) - metricValue(right))
    .forEach((hotspot, index) => {
      volumeGroup.add(createVolumeBlob(hotspot, index, config));
    });

  scene.add(volumeGroup);
}

function updateHeatLayer() {
  if (!surfaceMaterial) return;
  if (heatTexture) heatTexture.dispose();
  heatTexture = createHeatTexture();
  surfaceMaterial.map = heatTexture;
  surfaceMaterial.opacity = satelliteEnabled && satelliteCanvas ? 0.94 : 0.88;
  surfaceMaterial.clippingPlanes = activeClippingPlanes();
  surfaceMaterial.needsUpdate = true;
  rebuildTerrainSkirts();
  createDepthSlices();
  rebuildVolumes();
  updateCrossSectionVisuals();
}

function attachPointerInteractions() {
  if (!renderer || !renderer.domElement) return;
  const dom = renderer.domElement;

  function hitTestTarget(clientX, clientY) {
    if (!isReady || activeView !== "subsurface" || interactiveMarkers.length === 0) return null;
    const rect = dom.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    pointerNdc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    pointerNdc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(pointerNdc, camera);
    const hits = raycaster.intersectObjects(interactiveMarkers, false);
    if (hits.length > 0 && hits[0].object?.userData?.targetId) {
      return hits[0].object.userData.targetId;
    }
    return null;
  }

  dom.addEventListener("pointerdown", (event) => {
    pointerDownPos = { x: event.clientX, y: event.clientY };
  });

  dom.addEventListener("pointermove", (event) => {
    if (pointerDownPos) return;
    const hitId = hitTestTarget(event.clientX, event.clientY);
    dom.style.cursor = hitId ? "pointer" : "grab";
  });

  dom.addEventListener("pointerup", (event) => {
    if (!pointerDownPos) return;
    const dist = Math.hypot(event.clientX - pointerDownPos.x, event.clientY - pointerDownPos.y);
    pointerDownPos = null;
    if (dist > 6) return;
    const hitId = hitTestTarget(event.clientX, event.clientY);
    if (hitId) {
      window.OrenAISubsurfaceScene.focusTarget(hitId);
      window.dispatchEvent(new CustomEvent("orenai:subsurface-select-target", { detail: { targetId: hitId } }));
    }
  });
}

function setCameraForSize() {
  const width = Math.max(1, container.clientWidth);
  const height = Math.max(1, container.clientHeight);
  camera.aspect = width / height;
  if (width < 640) {
    camera.position.set(7.4, 5.2, 9.6);
  } else {
    camera.position.set(6.5, 3.65, 7.9);
  }
  controls.target.set(0.1, -1.2, 0.05);
  camera.updateProjectionMatrix();
  controls.update();
}

function resize() {
  if (!renderer || !container) return;
  const width = Math.max(1, container.clientWidth);
  const height = Math.max(1, container.clientHeight);
  renderer.setSize(width, height, false);
  setCameraForSize();
  renderer.render(scene, camera);
}

function animate() {
  animationFrame = window.requestAnimationFrame(animate);
  if (activeView === "subsurface") {
    controls.update();
    renderer.render(scene, camera);
  }
}

function init() {
  if (!container || isReady) return;
  createRenderer();
  createScene();
  createSurface();
  createBoundingVolume();
  createDepthSlices();
  createMarkers();
  rebuildVolumes();
  updateCrossSectionVisuals();
  requestSatelliteTextureForBounds();
  requestDemReliefForBounds();
  resize();
  animate();
  isReady = true;
  container.dataset.ready = "true";
  window.dispatchEvent(new CustomEvent("orenai:subsurface-ready"));
}

window.OrenAISubsurfaceScene = {
  setLayer(layer) {
    if (!layerConfig[layer]) return;
    if (activeLayer === layer && isReady) return;
    activeLayer = layer;
    if (isReady) updateHeatLayer();
  },
  setView(view) {
    activeView = view;
    if (container) {
      setObjectOpacity(markerGroup || scene, view === "subsurface" ? 1 : 0.72);
    }
    if (view === "subsurface" && isReady) resize();
  },
  refreshData() {
    if (!isReady) return;
    requestSatelliteTextureForBounds();
    requestDemReliefForBounds();
    applyReliefToTerrainMesh();
    createMarkers();
    updateHeatLayer();
    setObjectOpacity(markerGroup || scene, activeView === "subsurface" ? 1 : 0.72);
    renderer.render(scene, camera);
  },
  setCrossSection({ enabled, axis, position } = {}) {
    if (typeof enabled === "boolean") crossSection.enabled = enabled;
    if (axis === "x" || axis === "z") crossSection.axis = axis;
    if (Number.isFinite(Number(position))) {
      crossSection.position = THREE.MathUtils.clamp(Number(position), 0.04, 0.96);
    }
    if (!isReady) return;
    rebuildTerrainSkirts();
    createDepthSlices();
    rebuildVolumes();
    updateCrossSectionVisuals();
    renderer.render(scene, camera);
  },
  setSatelliteEnabled(enabled) {
    satelliteEnabled = Boolean(enabled);
    if (!isReady) return;
    if (satelliteEnabled) {
      requestSatelliteTextureForBounds();
    }
    updateHeatLayer();
    renderer.render(scene, camera);
  },
  setReliefConfig({ enabled, exaggeration } = {}) {
    if (typeof enabled === "boolean") reliefEnabled = enabled;
    if (Number.isFinite(Number(exaggeration))) {
      reliefExaggeration = THREE.MathUtils.clamp(Number(exaggeration), 0, 4);
    }
    computeLocalReliefGrid();
    if (!isReady) return;
    applyReliefToTerrainMesh();
    createMarkers();
    updateHeatLayer();
    renderer.render(scene, camera);
  },
  setAutoRotate(enabled) {
    if (controls) controls.autoRotate = Boolean(enabled);
  },
  focusTarget(targetId) {
    selectedTargetId = targetId || null;
    if (!isReady) return false;
    createMarkers();
    setObjectOpacity(markerGroup || scene, activeView === "subsurface" ? 1 : 0.72);
    const pt = targetId ? targetPointsById.get(targetId) : null;
    if (pt && controls) {
      controls.target.set(pt.x, Math.max(-0.55, pt.y - 0.65), pt.z);
      controls.autoRotate = false;
      controls.update();
    }
    renderer.render(scene, camera);
    return Boolean(pt);
  },
  resize,
  captureImage() {
    if (!isReady || !renderer) return null;
    renderer.render(scene, camera);
    return renderer.domElement.toDataURL("image/png");
  },
  getStatus() {
    return {
      ready: isReady,
      activeLayer,
      activeView,
      renderer: Boolean(renderer),
      volumes: volumeGroup ? volumeGroup.children.length : 0,
      markers: markerGroup ? markerGroup.children.length : 0,
      animationFrame: Boolean(animationFrame),
      satelliteEnabled,
      satelliteLoaded: Boolean(satelliteCanvas),
      reliefEnabled,
      reliefExaggeration,
      demSource: activeReliefGrid ? activeReliefGrid.source : "none",
      crossSection: { ...crossSection },
      width: container ? container.clientWidth : 0,
      height: container ? container.clientHeight : 0,
    };
  },
};

try {
  init();
} catch (error) {
  if (container) {
    container.dataset.ready = "false";
    container.textContent = "Visualizacao 3D indisponivel neste navegador.";
  }
}
