import * as THREE from "./assets/three.module.js";
import { OrbitControls } from "./assets/three-addons/controls/OrbitControls.js";

const container = document.querySelector("#subsurfaceViewport");
const data = window.OrenAIMapData || { targets: [], terrainHotspots: [] };

const layerConfig = {
  prospectivity: {
    metric: "score",
    threshold: 55,
    title: "Índice de Prospectividade",
    heat: ["#ffd37a", "#f07a32", "#bf241f"],
  },
  geochemistry: {
    metric: "geochem",
    threshold: 56,
    title: "Geoquimica",
    heat: ["#ffe0a3", "#dc7b2f", "#a33123"],
  },
  risk: {
    metric: "risk",
    threshold: 34,
    title: "Risco",
    heat: ["#f3d29a", "#e2763f", "#9b211b"],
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
};

let activeLayer = "prospectivity";
let activeView = "surface";
let renderer;
let scene;
let camera;
let controls;
let surfaceMaterial;
let heatTexture;
let volumeGroup;
let markerGroup;
let depthSliceGroup;
let crossSectionGroup;
let targetPointsById = new Map();
let focusRing = null;
let selectedTargetId = null;
let animationFrame = 0;
let isReady = false;

let satelliteEnabled = true;
let satelliteCanvas = null;
let satelliteSignature = "";
let satelliteLoadToken = 0;

const crossSection = {
  enabled: false,
  axis: "x",
  position: 0.5,
};
const clippingPlane = new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0);

function activeClippingPlanes() {
  return crossSection.enabled ? [clippingPlane] : [];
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
    if (child.material) {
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
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.localClippingEnabled = true;
  container.appendChild(renderer.domElement);
}

function createScene() {
  scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0xf7f6f2, 12, 26);

  camera = new THREE.PerspectiveCamera(39, 1, 0.1, 80);
  camera.position.set(6.4, 3.25, 7.8);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0.15, -1.55, 0.08);
  controls.enableDamping = true;
  controls.dampingFactor = 0.07;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.34;
  controls.minDistance = 5.8;
  controls.maxDistance = 14;
  controls.minPolarAngle = 0.35;
  controls.maxPolarAngle = 1.42;
  controls.update();

  const ambient = new THREE.HemisphereLight(0xffffff, 0xd7cdbd, 1.85);
  scene.add(ambient);

  const key = new THREE.DirectionalLight(0xffffff, 2.35);
  key.position.set(-3.4, 6.5, 4.6);
  key.castShadow = true;
  scene.add(key);

  const warm = new THREE.PointLight(0xff8b3d, 2.2, 9);
  warm.position.set(2.4, -2.05, 1.1);
  scene.add(warm);
}

function latLonToTileFloat(lat, lon, zoom) {
  const n = 2 ** zoom;
  const x = ((lon + 180) / 360) * n;
  const latRad = (lat * Math.PI) / 180;
  const y = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n;
  return { x, y };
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
  const spanDeg = Math.max(bounds.maxLat - bounds.minLat, bounds.maxLon - bounds.minLon, 0.02);
  let zoom = 11;
  if (spanDeg > 2.0) zoom = 8;
  else if (spanDeg > 0.9) zoom = 9;
  else if (spanDeg > 0.45) zoom = 10;
  else if (spanDeg > 0.2) zoom = 11;
  else if (spanDeg > 0.08) zoom = 12;
  else zoom = 13;

  const topLeft = latLonToTileFloat(bounds.maxLat, bounds.minLon, zoom);
  const bottomRight = latLonToTileFloat(bounds.minLat, bounds.maxLon, zoom);
  const minTx = Math.floor(topLeft.x);
  const maxTx = Math.min(minTx + 4, Math.floor(bottomRight.x));
  const minTy = Math.floor(topLeft.y);
  const maxTy = Math.min(minTy + 4, Math.floor(bottomRight.y));

  const cols = Math.max(1, maxTx - minTx + 1);
  const rows = Math.max(1, maxTy - minTy + 1);
  const mosaic = document.createElement("canvas");
  mosaic.width = cols * 256;
  mosaic.height = rows * 256;
  const mctx = mosaic.getContext("2d");

  const tileTasks = [];
  for (let tx = minTx; tx <= maxTx; tx += 1) {
    for (let ty = minTy; ty <= maxTy; ty += 1) {
      tileTasks.push(
        new Promise((resolve) => {
          const img = new Image();
          img.crossOrigin = "anonymous";
          img.onload = () => {
            try {
              mctx.drawImage(img, (tx - minTx) * 256, (ty - minTy) * 256, 256, 256);
              resolve(true);
            } catch (_) {
              resolve(false);
            }
          };
          img.onerror = () => resolve(false);
          img.src = `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${zoom}/${ty}/${tx}`;
        }),
      );
    }
  }

  Promise.all(tileTasks).then((results) => {
    if (token !== satelliteLoadToken || !satelliteEnabled) return;
    if (!results.some(Boolean)) return;

    const cropX = (topLeft.x - minTx) * 256;
    const cropY = (topLeft.y - minTy) * 256;
    const cropW = Math.max(32, (bottomRight.x - topLeft.x) * 256);
    const cropH = Math.max(32, (bottomRight.y - topLeft.y) * 256);

    const out = document.createElement("canvas");
    out.width = 1024;
    out.height = 656;
    const octx = out.getContext("2d");
    try {
      octx.drawImage(mosaic, cropX, cropY, cropW, cropH, 0, 0, out.width, out.height);
      // Verify canvas is not tainted before committing to WebGL texture
      octx.getImageData(0, 0, 1, 1);
      satelliteCanvas = out;
      if (isReady) {
        updateHeatLayer();
        renderer.render(scene, camera);
      }
    } catch (_) {
      satelliteCanvas = null;
    }
  });
}

function createHeatTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 1024;
  canvas.height = 656;
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  if (satelliteEnabled && satelliteCanvas) {
    ctx.drawImage(satelliteCanvas, 0, 0, canvas.width, canvas.height);
    // Subtle veil so markers and anomaly overlays remain readable over satellite imagery
    ctx.fillStyle = "rgba(247, 246, 242, 0.22)";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
  }

  const config = layerConfig[activeLayer] || layerConfig.prospectivity;
  data.terrainHotspots.forEach((hotspot) => {
    const intensity = metricIntensity(hotspot);
    const x = hotspot.x * canvas.width;
    const y = hotspot.y * canvas.height;
    const radius = canvas.width * (0.13 + intensity * 0.08);
    const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius);
    gradient.addColorStop(0, `${config.heat[2]}d8`);
    gradient.addColorStop(0.38, `${config.heat[1]}9a`);
    gradient.addColorStop(0.74, `${config.heat[0]}4a`);
    gradient.addColorStop(1, `${config.heat[0]}00`);
    ctx.fillStyle = gradient;
    ctx.beginPath();
    ctx.ellipse(x, y, radius * 1.25, radius * 0.62, -0.24, 0, Math.PI * 2);
    ctx.fill();
  });

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return texture;
}

function createSurface() {
  heatTexture = createHeatTexture();

  const surfaceGeometry = new THREE.PlaneGeometry(world.width, world.depth, 96, 56);
  const positions = surfaceGeometry.attributes.position;
  for (let index = 0; index < positions.count; index += 1) {
    const x = positions.getX(index);
    const y = positions.getY(index);
    const lift = Math.sin(x * 1.25) * 0.035 + Math.cos(y * 1.45) * 0.025;
    positions.setZ(index, lift);
  }
  positions.needsUpdate = true;
  surfaceGeometry.computeVertexNormals();
  surfaceGeometry.rotateX(-Math.PI / 2);

  surfaceMaterial = new THREE.MeshPhysicalMaterial({
    color: 0xf7f2e7,
    map: heatTexture,
    roughness: 0.72,
    clearcoat: 0.08,
    transparent: true,
    opacity: 0.46,
    side: THREE.DoubleSide,
    depthWrite: false,
  });

  const surface = new THREE.Mesh(surfaceGeometry, surfaceMaterial);
  surface.position.y = 0;
  surface.receiveShadow = true;
  scene.add(surface);
}

function createBoundingVolume() {
  const box = new THREE.BoxGeometry(world.width, world.height, world.depth);
  const edges = new THREE.EdgesGeometry(box);
  const line = new THREE.LineSegments(
    edges,
    new THREE.LineBasicMaterial({
      color: 0x9a9180,
      transparent: true,
      opacity: 0.28,
    }),
  );
  line.position.y = -world.height / 2;
  scene.add(line);

  const bottom = new THREE.Mesh(
    new THREE.PlaneGeometry(world.width, world.depth),
    new THREE.MeshBasicMaterial({
      color: 0xe8e2d7,
      transparent: true,
      opacity: 0.22,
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
    color: 0xd8cab6,
    transparent: true,
    opacity: 0.065,
    side: THREE.DoubleSide,
    depthWrite: false,
    clippingPlanes: planes,
  });
  const lineMaterial = new THREE.LineBasicMaterial({
    color: 0x9a8f80,
    transparent: true,
    opacity: 0.22,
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

  // Geological strata backdrop
  const strata = ctx.createLinearGradient(0, 0, 0, canvas.height);
  strata.addColorStop(0, "rgba(247, 246, 242, 0.32)");
  strata.addColorStop(0.32, "rgba(215, 206, 188, 0.26)");
  strata.addColorStop(0.68, "rgba(182, 174, 158, 0.24)");
  strata.addColorStop(1, "rgba(138, 132, 122, 0.28)");
  ctx.fillStyle = strata;
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle horizontal depth lines
  ctx.strokeStyle = "rgba(17, 126, 127, 0.28)";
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
    grad.addColorStop(0, `${config.heat[2]}cc`);
    grad.addColorStop(0.45, `${config.heat[1]}88`);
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

  if (!crossSection.enabled) return;

  crossSectionGroup = new THREE.Group();
  const isZ = crossSection.axis === "z";
  const planeW = isZ ? world.width : world.depth;
  const planeH = world.height;
  const geom = new THREE.PlaneGeometry(planeW, planeH);
  const tex = createCrossSectionTexture();
  const mat = new THREE.MeshBasicMaterial({
    map: tex,
    transparent: true,
    opacity: 0.78,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const wall = new THREE.Mesh(geom, mat);

  const frame = new THREE.LineSegments(
    new THREE.EdgesGeometry(geom),
    new THREE.LineBasicMaterial({
      color: 0x117e7f,
      transparent: true,
      opacity: 0.88,
    }),
  );

  if (isZ) {
    const worldZ = (posNorm - 0.5) * world.depth;
    wall.position.set(0, -world.height / 2, worldZ);
    frame.position.copy(wall.position);
  } else {
    const worldX = (posNorm - 0.5) * world.width;
    wall.rotation.y = Math.PI / 2;
    wall.position.set(worldX, -world.height / 2, 0);
    frame.rotation.y = Math.PI / 2;
    frame.position.copy(wall.position);
  }

  crossSectionGroup.add(wall);
  crossSectionGroup.add(frame);
  scene.add(crossSectionGroup);
}

function createHexGrid() {
  const vertices = [];
  const radius = 0.28;
  const rowStep = radius * 1.52;
  const colStep = radius * Math.sqrt(3);
  for (let row = 0; row < 16; row += 1) {
    for (let col = 0; col < 24; col += 1) {
      const x = -world.width / 2 + 0.42 + col * colStep + (row % 2) * colStep * 0.5;
      const z = -world.depth / 2 + 0.34 + row * rowStep;
      if (x > world.width / 2 - 0.25 || z > world.depth / 2 - 0.25) continue;
      const points = [];
      for (let side = 0; side < 6; side += 1) {
        const angle = Math.PI / 6 + side * (Math.PI / 3);
        points.push([x + Math.cos(angle) * radius, 0.065, z + Math.sin(angle) * radius]);
      }
      for (let side = 0; side < 6; side += 1) {
        const a = points[side];
        const b = points[(side + 1) % 6];
        vertices.push(...a, ...b);
      }
    }
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  const grid = new THREE.LineSegments(
    geometry,
    new THREE.LineBasicMaterial({
      color: 0x8f897c,
      transparent: true,
      opacity: 0.34,
    }),
  );
  scene.add(grid);
}

function createContourLines() {
  const material = new THREE.LineBasicMaterial({
    color: 0xb1aa9a,
    transparent: true,
    opacity: 0.3,
  });

  for (let band = 0; band < 7; band += 1) {
    const points = [];
    for (let step = 0; step < 90; step += 1) {
      const t = step / 89;
      const x = -world.width / 2 + t * world.width;
      const z = -world.depth / 2 + 0.48 + band * 0.82 + Math.sin(t * Math.PI * 3 + band) * 0.12;
      points.push(new THREE.Vector3(x, 0.095 + band * 0.004, z));
    }
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), material);
    scene.add(line);
  }
}

function createTextSprite(text, color = "#17191b", borderColor = "rgba(17, 126, 127, 0.45)") {
  const canvas = document.createElement("canvas");
  const measureCtx = canvas.getContext("2d");
  const font = "700 24px Segoe UI, Arial, sans-serif";
  measureCtx.font = font;
  const textWidth = Math.ceil(measureCtx.measureText(text).width);
  canvas.width = Math.max(120, textWidth + 34);
  canvas.height = 56;

  const ctx = canvas.getContext("2d");
  ctx.font = font;
  ctx.fillStyle = "rgba(255, 255, 255, 0.92)";
  ctx.strokeStyle = borderColor;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.roundRect(4, 6, canvas.width - 8, canvas.height - 12, 12);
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
  sprite.scale.set(canvas.width / 175, 0.32, 1);
  return sprite;
}

function createDepthScaleLabels() {
  const ticks = [
    { y: 0.08, label: "0 m" },
    { y: -0.92, label: "-150 m" },
    { y: -1.78, label: "-300 m" },
    { y: -2.64, label: "-450 m" },
  ];
  ticks.forEach((tick) => {
    const sprite = createTextSprite(tick.label, "#5f6563", "rgba(154, 143, 128, 0.35)");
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
  targetPointsById.clear();
  createDepthScaleLabels();

  // Subtle background surface points showing full dataset spatial distribution
  const bgPoints = Array.isArray(data.samplePoints) ? data.samplePoints : [];
  if (bgPoints.length > 0) {
    const bgPositions = [];
    const bgColors = [];
    bgPoints.forEach((sp) => {
      const pt = toWorld(sp.x, sp.y, 0.09);
      bgPositions.push(pt.x, pt.y, pt.z);
      const col = new THREE.Color(sp.score >= 80 ? 0xbf241f : sp.score >= 65 ? 0xf07a32 : 0x117e7f);
      bgColors.push(col.r, col.g, col.b);
    });
    const bgGeom = new THREE.BufferGeometry();
    bgGeom.setAttribute("position", new THREE.Float32BufferAttribute(bgPositions, 3));
    bgGeom.setAttribute("color", new THREE.Float32BufferAttribute(bgColors, 3));
    const bgCloud = new THREE.Points(
      bgGeom,
      new THREE.PointsMaterial({
        size: 0.075,
        vertexColors: true,
        transparent: true,
        opacity: 0.52,
        depthWrite: false,
      }),
    );
    markerGroup.add(bgCloud);
  }

  const markerGeometry = new THREE.SphereGeometry(0.08, 24, 12);
  const placedLabels = [];

  data.targets.forEach((target, idx) => {
    const point = toWorld(target.x, target.y, 0.16);
    const isRejected = target.status === "rejeitado";
    const isConfirmed = target.status === "confirmado";
    const colorHex = isRejected ? 0xd94b37 : isConfirmed ? 0x2b9b60 : 0x117e7f;
    const borderCss = isRejected ? "rgba(217, 75, 55, 0.55)" : isConfirmed ? "rgba(43, 155, 96, 0.55)" : "rgba(17, 126, 127, 0.45)";

    const marker = new THREE.Mesh(
      markerGeometry,
      new THREE.MeshStandardMaterial({
        color: colorHex,
        roughness: 0.45,
        metalness: 0.08,
      }),
    );
    marker.position.copy(point);
    marker.castShadow = true;
    markerGroup.add(marker);
    targetPointsById.set(target.id, point.clone());

    // De-conflict label positions vertically and radially when markers cluster
    let labelY = point.y + 0.36;
    let offsetX = 0.25;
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

    // Thin leader stem connecting sphere to pill badge
    const stemGeom = new THREE.BufferGeometry().setFromPoints([point, labelPos.clone().add(new THREE.Vector3(0, -0.14, 0))]);
    const stem = new THREE.Line(
      stemGeom,
      new THREE.LineBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: 0.55,
      }),
    );
    markerGroup.add(stem);

    const shortLabel = target.id.replace("AM-", "A");
    const label = createTextSprite(shortLabel, "#17191b", borderCss);
    label.position.copy(labelPos);
    markerGroup.add(label);
  });

  if (selectedTargetId && targetPointsById.has(selectedTargetId)) {
    const focusPt = targetPointsById.get(selectedTargetId);
    const ringGeom = new THREE.RingGeometry(0.14, 0.21, 32);
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0xf59e0b,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.92,
    });
    focusRing = new THREE.Mesh(ringGeom, ringMat);
    focusRing.rotation.x = -Math.PI / 2;
    focusRing.position.set(focusPt.x, focusPt.y + 0.01, focusPt.z);
    markerGroup.add(focusRing);
  } else {
    focusRing = null;
  }

  scene.add(markerGroup);
}

function createDropLine(hotspot, center) {
  const surface = toWorld(hotspot.x, hotspot.y, 0.04);
  const geometry = new THREE.BufferGeometry().setFromPoints([surface, center]);
  const line = new THREE.Line(
    geometry,
    new THREE.LineDashedMaterial({
      color: 0x8a8172,
      dashSize: 0.09,
      gapSize: 0.08,
      transparent: true,
      opacity: 0.42,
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
    const mixed = colorA.clone().lerp(colorB, Math.min(1, intensity * 0.9)).lerp(colorC, i / count > 0.72 ? 0.5 : 0.12);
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
      opacity: 0.78,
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
    -1.12 - intensity * 1.15 - index * 0.12,
  );

  const group = new THREE.Group();
  group.add(createDropLine(hotspot, center));

  const baseRotation = new THREE.Euler(-0.16, -0.62 + index * 0.28, 0.1);
  const sphere = new THREE.SphereGeometry(1, 48, 24);
  const scales = [
    [1.18 + intensity * 0.48, 0.36 + intensity * 0.14, 0.68 + intensity * 0.32, 0.16],
    [0.78 + intensity * 0.38, 0.26 + intensity * 0.12, 0.46 + intensity * 0.24, 0.36],
    [0.44 + intensity * 0.26, 0.16 + intensity * 0.08, 0.28 + intensity * 0.16, 0.74],
  ];

  // Surface footprint ring directly above subsurface anomaly
  const surfaceCenter = toWorld(hotspot.x, hotspot.y, 0.085);
  const ringGeom = new THREE.RingGeometry(0.32 + intensity * 0.18, 0.37 + intensity * 0.22, 48);
  const ringMat = new THREE.MeshBasicMaterial({
    color: config.heat[1],
    transparent: true,
    opacity: 0.45,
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
      emissive: layerIndex === 2 ? 0x4c0c09 : 0x2d0806,
      emissiveIntensity: activeLayer === "uncertainty" ? 0.06 : layerIndex === 2 ? 0.18 : 0.08,
      roughness: 0.46,
      clearcoat: 0.18,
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
  surfaceMaterial.opacity = satelliteEnabled && satelliteCanvas ? 0.82 : 0.48;
  surfaceMaterial.needsUpdate = true;
  createDepthSlices();
  rebuildVolumes();
  updateCrossSectionVisuals();
}

function setCameraForSize() {
  const width = Math.max(1, container.clientWidth);
  const height = Math.max(1, container.clientHeight);
  camera.aspect = width / height;
  if (width < 640) {
    camera.position.set(7.2, 5.2, 9.6);
  } else {
    camera.position.set(6.4, 3.25, 7.8);
  }
  controls.target.set(0.15, -1.55, 0.08);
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
  createHexGrid();
  createContourLines();
  createMarkers();
  rebuildVolumes();
  updateCrossSectionVisuals();
  requestSatelliteTextureForBounds();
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
      controls.target.set(pt.x, -0.55, pt.z);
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
