(function initOrenTerrain3D(globalScope) {
  "use strict";

  const DEFAULT_BOUNDS = {
    minLat: -14.9236,
    maxLat: -14.1671,
    minLon: -50.1248,
    maxLon: -49.5149,
  };

  const MAX_MERCATOR_LAT = 85.05112878;

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function normalizeBounds(bounds) {
    if (
      bounds &&
      Number.isFinite(Number(bounds.minLat)) &&
      Number.isFinite(Number(bounds.maxLat)) &&
      Number.isFinite(Number(bounds.minLon)) &&
      Number.isFinite(Number(bounds.maxLon)) &&
      Number(bounds.maxLat) > Number(bounds.minLat) &&
      Number(bounds.maxLon) > Number(bounds.minLon)
    ) {
      return {
        minLat: Number(bounds.minLat),
        maxLat: Number(bounds.maxLat),
        minLon: Number(bounds.minLon),
        maxLon: Number(bounds.maxLon),
      };
    }
    return { ...DEFAULT_BOUNDS };
  }

  /**
   * Converts WGS84 longitude/latitude to floating-point and integer Web Mercator slippy tile coordinates.
   */
  function lonLatToTileXY(lon, lat, zoom = 11) {
    const z = clamp(Math.round(Number(zoom) || 0), 0, 19);
    const n = Math.pow(2, z);
    const safeLon = clamp(Number(lon) || 0, -180, 180);
    const safeLat = clamp(Number(lat) || 0, -MAX_MERCATOR_LAT, MAX_MERCATOR_LAT);
    const x = ((safeLon + 180) / 360) * n;
    const latRad = (safeLat * Math.PI) / 180;
    const y = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n;
    return {
      x,
      y,
      tileX: clamp(Math.floor(x), 0, n - 1),
      tileY: clamp(Math.floor(y), 0, n - 1),
      zoom: z,
    };
  }

  function chooseTileZoom(bounds, options = {}) {
    const safeBounds = normalizeBounds(bounds);
    const minZoom = Number.isFinite(Number(options.minZoom)) ? Number(options.minZoom) : 8;
    const maxZoom = Number.isFinite(Number(options.maxZoom)) ? Number(options.maxZoom) : 13;
    const spanDeg = Math.max(
      safeBounds.maxLat - safeBounds.minLat,
      safeBounds.maxLon - safeBounds.minLon,
      0.015,
    );
    let zoom = 11;
    if (spanDeg > 2.2) zoom = 8;
    else if (spanDeg > 1.0) zoom = 9;
    else if (spanDeg > 0.48) zoom = 10;
    else if (spanDeg > 0.22) zoom = 11;
    else if (spanDeg > 0.09) zoom = 12;
    else zoom = 13;
    return clamp(zoom, minZoom, maxZoom);
  }

  /**
   * Decodes AWS Elevation Tiles Terrarium RGB pixels into elevation in meters.
   * Official Terrarium formula: (R * 256 + G + B / 256) - 32768.
   */
  function decodeTerrariumHeight(r, g, b) {
    const red = clamp(Number(r) || 0, 0, 255);
    const green = clamp(Number(g) || 0, 0, 255);
    const blue = clamp(Number(b) || 0, 0, 255);
    return red * 256 + green + blue / 256 - 32768;
  }

  /**
   * Builds an Esri World Imagery REST tile URL (note Esri uses tile/{z}/{y}/{x}).
   */
  function buildEsriTileUrl(z, x, y) {
    const zoom = Math.max(0, Math.round(Number(z) || 0));
    const tx = Math.max(0, Math.floor(Number(x) || 0));
    const ty = Math.max(0, Math.floor(Number(y) || 0));
    return `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${zoom}/${ty}/${tx}`;
  }

  /**
   * Builds an AWS Open Data Terrarium DEM tile URL (note Terrarium uses {z}/{x}/{y}.png).
   */
  function buildTerrariumTileUrl(z, x, y) {
    const zoom = Math.max(0, Math.round(Number(z) || 0));
    const tx = Math.max(0, Math.floor(Number(x) || 0));
    const ty = Math.max(0, Math.floor(Number(y) || 0));
    return `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${zoom}/${tx}/${ty}.png`;
  }

  // Deterministic 2D hash + smoothstep value noise for offline geological relief fallback
  function hash2d(ix, iy, seed) {
    const n = Math.sin(ix * 127.1 + iy * 311.7 + seed * 74.7) * 43758.5453123;
    return n - Math.floor(n);
  }

  function valueNoise2d(x, y, seed) {
    const ix = Math.floor(x);
    const iy = Math.floor(y);
    const fx = x - ix;
    const fy = y - iy;
    const ux = fx * fx * (3 - 2 * fx);
    const uy = fy * fy * (3 - 2 * fy);
    const a = hash2d(ix, iy, seed);
    const b = hash2d(ix + 1, iy, seed);
    const c = hash2d(ix, iy + 1, seed);
    const d = hash2d(ix + 1, iy + 1, seed);
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
  }

  function geologicalFbm(u, v, seed) {
    // Structural strike angle characteristic of Goiás / Crixás greenstone ridges
    const angle = -0.42;
    const cu = u * Math.cos(angle) - v * Math.sin(angle);
    const cv = u * Math.sin(angle) + v * Math.cos(angle);

    let sum = 0;
    let amp = 0.52;
    let freq = 2.6;
    let norm = 0;

    for (let octave = 0; octave < 4; octave += 1) {
      const n = valueNoise2d(cu * freq * 1.35 + octave * 3.1, cv * freq * 0.92 - octave * 1.7, seed + octave * 19.3);
      // Blend smooth plateau hills with subtle ridged structural crests
      const ridge = 1 - Math.abs(n * 2 - 1);
      const layer = octave === 1 ? n * 0.45 + ridge * ridge * 0.55 : n;
      sum += layer * amp;
      norm += amp;
      freq *= 2.08;
      amp *= 0.48;
    }

    // Incise a soft meandering drainage valley across the terrain
    const valleyPath = 0.54 + Math.sin(u * Math.PI * 1.9 + seed * 0.3) * 0.16;
    const valleyDist = Math.abs(v - valleyPath);
    const valleyCarve = Math.exp(-(valleyDist * valleyDist) / 0.022) * 0.22;

    return clamp(sum / Math.max(norm, 1e-6) - valleyCarve, 0, 1);
  }

  function resolveSampleGrid(samples) {
    if (samples && typeof samples === "object") {
      const cols = clamp(Math.round(Number(samples.cols) || 72), 4, 256);
      const rows = clamp(Math.round(Number(samples.rows) || 48), 4, 256);
      return { cols, rows };
    }
    if (Number.isFinite(Number(samples))) {
      const cols = clamp(Math.round(Number(samples)), 4, 256);
      const rows = clamp(Math.round(cols * 0.64), 4, 256);
      return { cols, rows };
    }
    return { cols: 72, rows: 48 };
  }

  function deriveSeedFromBounds(bounds) {
    return (
      Math.abs(bounds.minLat * 17.3 + bounds.maxLat * 31.7 + bounds.minLon * 13.1 + bounds.maxLon * 29.3) % 997
    );
  }

  /**
   * Computes a deterministic 3D topographic relief grid from either real decoded Terrarium DEM
   * heights (when provided via options.externalHeights) or a multi-octave geological fallback.
   */
  function computeTerrainReliefGrid(bounds, samples = { cols: 72, rows: 48 }, options = {}) {
    const safeBounds = normalizeBounds(bounds);
    const { cols, rows } = resolveSampleGrid(samples);
    const total = cols * rows;
    const exaggeration = clamp(Number.isFinite(Number(options.exaggeration)) ? Number(options.exaggeration) : 2.0, 0, 5);
    const baseElevationM = Number.isFinite(Number(options.baseElevationM)) ? Number(options.baseElevationM) : 440;
    const reliefSpanM = Number.isFinite(Number(options.reliefSpanM)) ? Number(options.reliefSpanM) : 340;
    const seed = Number.isFinite(Number(options.seed)) ? Number(options.seed) : deriveSeedFromBounds(safeBounds);

    const heightsMeters = new Float32Array(total);
    const normalized = new Float32Array(total);
    const worldHeights = new Float32Array(total);

    const external = options.externalHeights;
    const hasExternal = external && external.length === total;
    const source = hasExternal ? "terrarium" : "procedural_dem";

    let minMeters = Infinity;
    let maxMeters = -Infinity;

    if (hasExternal) {
      for (let i = 0; i < total; i += 1) {
        const val = Number(external[i]);
        const safeVal = Number.isFinite(val) ? val : baseElevationM;
        heightsMeters[i] = safeVal;
        if (safeVal < minMeters) minMeters = safeVal;
        if (safeVal > maxMeters) maxMeters = safeVal;
      }
    } else {
      for (let r = 0; r < rows; r += 1) {
        const v = rows > 1 ? r / (rows - 1) : 0.5;
        for (let c = 0; c < cols; c += 1) {
          const u = cols > 1 ? c / (cols - 1) : 0.5;
          const idx = r * cols + c;
          const f = geologicalFbm(u, v, seed);
          const meters = baseElevationM + f * reliefSpanM;
          heightsMeters[idx] = meters;
          if (meters < minMeters) minMeters = meters;
          if (meters > maxMeters) maxMeters = meters;
        }
      }
    }

    if (!Number.isFinite(minMeters) || !Number.isFinite(maxMeters)) {
      minMeters = baseElevationM;
      maxMeters = baseElevationM + 1;
    }

    const reliefMeters = Math.max(1, maxMeters - minMeters);
    // Keep relief visually sculptural on a 10x6.4 world slab without distorting proportions
    const baseAmplitude = clamp(0.24 + (Math.min(reliefMeters, 1500) / 1500) * 0.34, 0.24, 0.58);
    const effectiveAmplitude = baseAmplitude * (exaggeration / 2.0);

    for (let i = 0; i < total; i += 1) {
      const norm = clamp((heightsMeters[i] - minMeters) / reliefMeters, 0, 1);
      normalized[i] = norm;
      worldHeights[i] = norm * effectiveAmplitude;
    }

    function sampleArrayBilinear(arr, u, v) {
      const cu = clamp(Number(u) || 0, 0, 1);
      const cv = clamp(Number(v) || 0, 0, 1);
      const fx = cu * (cols - 1);
      const fy = cv * (rows - 1);
      const x0 = Math.floor(fx);
      const y0 = Math.floor(fy);
      const x1 = Math.min(cols - 1, x0 + 1);
      const y1 = Math.min(rows - 1, y0 + 1);
      const tx = fx - x0;
      const ty = fy - y0;
      const a = arr[y0 * cols + x0];
      const b = arr[y0 * cols + x1];
      const c = arr[y1 * cols + x0];
      const d = arr[y1 * cols + x1];
      return a * (1 - tx) * (1 - ty) + b * tx * (1 - ty) + c * (1 - tx) * ty + d * tx * ty;
    }

    return {
      cols,
      rows,
      bounds: safeBounds,
      heightsMeters,
      normalized,
      worldHeights,
      minMeters,
      maxMeters,
      reliefMeters,
      exaggeration,
      amplitude: effectiveAmplitude,
      source,
      sampleWorldHeight(u, v) {
        return sampleArrayBilinear(worldHeights, u, v);
      },
      sampleElevationMeters(u, v) {
        return sampleArrayBilinear(heightsMeters, u, v);
      },
    };
  }

  function fetchTileMosaic(options = {}) {
    if (typeof document === "undefined" || typeof Image === "undefined") {
      return Promise.resolve(null);
    }

    const safeBounds = normalizeBounds(options.bounds);
    const buildUrl = options.buildUrl;
    if (typeof buildUrl !== "function") {
      return Promise.resolve(null);
    }

    const zoom = Number.isFinite(Number(options.zoom)) ? Number(options.zoom) : chooseTileZoom(safeBounds, options);
    const maxTilesPerAxis = clamp(Math.round(Number(options.maxTilesPerAxis) || 5), 1, 6);
    const tileSize = Number(options.tileSize) || 256;
    const outWidth = Number(options.outWidth) || 1024;
    const outHeight = Number(options.outHeight) || 656;

    const topLeft = lonLatToTileXY(safeBounds.minLon, safeBounds.maxLat, zoom);
    const bottomRight = lonLatToTileXY(safeBounds.maxLon, safeBounds.minLat, zoom);

    const minTx = topLeft.tileX;
    const maxTx = Math.min(minTx + maxTilesPerAxis - 1, bottomRight.tileX);
    const minTy = topLeft.tileY;
    const maxTy = Math.min(minTy + maxTilesPerAxis - 1, bottomRight.tileY);

    const cols = Math.max(1, maxTx - minTx + 1);
    const rows = Math.max(1, maxTy - minTy + 1);

    const mosaic = document.createElement("canvas");
    mosaic.width = cols * tileSize;
    mosaic.height = rows * tileSize;
    const mctx = mosaic.getContext("2d");
    if (!mctx) return Promise.resolve(null);

    const tasks = [];
    for (let tx = minTx; tx <= maxTx; tx += 1) {
      for (let ty = minTy; ty <= maxTy; ty += 1) {
        tasks.push(
          new Promise((resolve) => {
            const img = new Image();
            img.crossOrigin = "anonymous";
            img.onload = () => {
              try {
                mctx.drawImage(img, (tx - minTx) * tileSize, (ty - minTy) * tileSize, tileSize, tileSize);
                resolve(true);
              } catch (_) {
                resolve(false);
              }
            };
            img.onerror = () => resolve(false);
            img.src = buildUrl(zoom, tx, ty);
          }),
        );
      }
    }

    return Promise.all(tasks).then((results) => {
      const tilesLoaded = results.filter(Boolean).length;
      if (tilesLoaded === 0) return null;

      const cropX = (topLeft.x - minTx) * tileSize;
      const cropY = (topLeft.y - minTy) * tileSize;
      const cropW = Math.max(16, (bottomRight.x - topLeft.x) * tileSize);
      const cropH = Math.max(16, (bottomRight.y - topLeft.y) * tileSize);

      const out = document.createElement("canvas");
      out.width = outWidth;
      out.height = outHeight;
      const octx = out.getContext("2d", { willReadFrequently: Boolean(options.readPixels) });
      if (!octx) return null;

      try {
        octx.drawImage(mosaic, cropX, cropY, cropW, cropH, 0, 0, outWidth, outHeight);
        // Guard against CORS-tainted canvas before handing off to WebGL or DEM decoder
        octx.getImageData(0, 0, 1, 1);
        return {
          canvas: out,
          zoom,
          bounds: safeBounds,
          tilesLoaded,
          tilesTotal: tasks.length,
        };
      } catch (_) {
        return null;
      }
    });
  }

  function fetchEsriImageryCanvas(bounds, options = {}) {
    return fetchTileMosaic({
      bounds,
      buildUrl: buildEsriTileUrl,
      maxZoom: options.maxZoom || 13,
      outWidth: options.outWidth || 1024,
      outHeight: options.outHeight || 656,
    });
  }

  function fetchTerrariumDemGrid(bounds, samples = { cols: 72, rows: 48 }, options = {}) {
    const { cols, rows } = resolveSampleGrid(samples);
    return fetchTileMosaic({
      bounds,
      buildUrl: buildTerrariumTileUrl,
      maxZoom: options.maxZoom || 12,
      outWidth: cols,
      outHeight: rows,
      readPixels: true,
    }).then((result) => {
      if (!result || !result.canvas) return null;
      try {
        const ctx = result.canvas.getContext("2d", { willReadFrequently: true });
        const pixels = ctx.getImageData(0, 0, cols, rows).data;
        const rawHeights = new Float32Array(cols * rows);
        let validCount = 0;
        for (let i = 0; i < cols * rows; i += 1) {
          const offset = i * 4;
          const alpha = pixels[offset + 3];
          if (alpha > 0) {
            const h = decodeTerrariumHeight(pixels[offset], pixels[offset + 1], pixels[offset + 2]);
            if (Number.isFinite(h) && h > -500 && h < 9000) {
              rawHeights[i] = h;
              validCount += 1;
              continue;
            }
          }
          rawHeights[i] = NaN;
        }
        if (validCount < cols * rows * 0.45) return null;

        // Fill occasional missing boundary pixels with nearest valid elevation
        let fallbackH = 500;
        for (let i = 0; i < rawHeights.length; i += 1) {
          if (Number.isFinite(rawHeights[i])) {
            fallbackH = rawHeights[i];
            break;
          }
        }
        for (let i = 0; i < rawHeights.length; i += 1) {
          if (!Number.isFinite(rawHeights[i])) {
            rawHeights[i] = fallbackH;
          } else {
            fallbackH = rawHeights[i];
          }
        }

        // Light 3x3 box pass softens single-pixel quantization artifacts on lower zooms
        const smoothed = new Float32Array(cols * rows);
        for (let r = 0; r < rows; r += 1) {
          for (let c = 0; c < cols; c += 1) {
            let acc = 0;
            let cnt = 0;
            for (let dr = -1; dr <= 1; dr += 1) {
              const nr = clamp(r + dr, 0, rows - 1);
              for (let dc = -1; dc <= 1; dc += 1) {
                const nc = clamp(c + dc, 0, cols - 1);
                acc += rawHeights[nr * cols + nc];
                cnt += 1;
              }
            }
            smoothed[r * cols + c] = acc / cnt;
          }
        }

        return computeTerrainReliefGrid(bounds, { cols, rows }, {
          ...options,
          externalHeights: smoothed,
        });
      } catch (_) {
        return null;
      }
    });
  }

  /**
   * Composes the 3D terrain surface texture on an offscreen canvas:
   * - Real Esri World Imagery satellite mosaic (or warm editorial shaded topo relief offline)
   * - Subtle elevation contour isolines derived from the relief grid
   * - Clay-warm prospectivity / geochemistry / risk / uncertainty heatmap drape
   */
  function composeTerrainSurfaceCanvas(options = {}) {
    if (typeof document === "undefined") return null;

    const width = Number(options.width) || 1024;
    const height = Number(options.height) || 656;
    const satelliteEnabled = options.satelliteEnabled !== false;
    const satelliteCanvas = options.satelliteCanvas || null;
    const reliefGrid = options.reliefGrid || null;
    const hotspots = Array.isArray(options.hotspots) ? options.hotspots : [];
    const heatStops = Array.isArray(options.heatStops) && options.heatStops.length >= 3
      ? options.heatStops
      : ["#f0d2a2", "#cc785c", "#963a28"];
    const intensityFn = typeof options.metricIntensity === "function"
      ? options.metricIntensity
      : (h) => clamp((Number(h.score) || 50) / 95, 0.18, 1);
    const showContours = options.showContours !== false;

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas;

    const hasSatellite = Boolean(satelliteEnabled && satelliteCanvas);

    if (hasSatellite) {
      ctx.drawImage(satelliteCanvas, 0, 0, width, height);
      // Warm editorial contrast veil so terracotta anomalies and target pins stay legible
      ctx.fillStyle = "rgba(20, 20, 19, 0.14)";
      ctx.fillRect(0, 0, width, height);
    } else if (reliefGrid && reliefGrid.normalized) {
      // Shaded warm editorial topographic relief when satellite is off or offline
      const topoCv = document.createElement("canvas");
      topoCv.width = reliefGrid.cols;
      topoCv.height = reliefGrid.rows;
      const tctx = topoCv.getContext("2d");
      const imgData = tctx.createImageData(reliefGrid.cols, reliefGrid.rows);
      const data = imgData.data;
      const { cols, rows, normalized } = reliefGrid;

      for (let r = 0; r < rows; r += 1) {
        for (let c = 0; c < cols; c += 1) {
          const idx = r * cols + c;
          const h = normalized[idx];
          const hx = normalized[r * cols + Math.min(cols - 1, c + 1)] - normalized[r * cols + Math.max(0, c - 1)];
          const hy = normalized[Math.min(rows - 1, r + 1) * cols + c] - normalized[Math.max(0, r - 1) * cols + c];
          const shade = clamp(0.84 - hx * 1.45 - hy * 1.15, 0.56, 1.14);

          // Hypsometric warm stone-ivory ramp (lowland warm taupe -> ridge alabaster ivory)
          const baseR = (212 + h * 36) * shade;
          const baseG = (206 + h * 37) * shade;
          const baseB = (194 + h * 38) * shade;
          const o = idx * 4;
          data[o] = clamp(Math.round(baseR), 0, 255);
          data[o + 1] = clamp(Math.round(baseG), 0, 255);
          data[o + 2] = clamp(Math.round(baseB), 0, 255);
          data[o + 3] = 255;
        }
      }
      tctx.putImageData(imgData, 0, 0);
      ctx.drawImage(topoCv, 0, 0, width, height);
    } else {
      ctx.fillStyle = "#ece9df";
      ctx.fillRect(0, 0, width, height);
    }

    // Topographic contour isolines directly from the relief grid
    if (showContours && reliefGrid && reliefGrid.normalized) {
      const { cols, rows, normalized } = reliefGrid;
      const levels = [0.22, 0.38, 0.54, 0.70, 0.84];
      const cellW = width / Math.max(1, cols - 1);
      const cellH = height / Math.max(1, rows - 1);

      ctx.save();
      ctx.lineWidth = hasSatellite ? 1.1 : 1.0;
      ctx.strokeStyle = hasSatellite ? "rgba(250, 249, 245, 0.24)" : "rgba(78, 72, 62, 0.26)";
      ctx.beginPath();

      for (let li = 0; li < levels.length; li += 1) {
        const level = levels[li];
        for (let r = 0; r < rows - 1; r += 1) {
          for (let c = 0; c < cols - 1; c += 1) {
            const h00 = normalized[r * cols + c];
            const h10 = normalized[r * cols + (c + 1)];
            const h01 = normalized[(r + 1) * cols + c];
            const h11 = normalized[(r + 1) * cols + (c + 1)];

            const pts = [];
            if ((h00 < level) !== (h10 < level)) {
              const t = (level - h00) / (h10 - h00 || 1e-6);
              pts.push([(c + t) * cellW, r * cellH]);
            }
            if ((h10 < level) !== (h11 < level)) {
              const t = (level - h10) / (h11 - h10 || 1e-6);
              pts.push([(c + 1) * cellW, (r + t) * cellH]);
            }
            if ((h01 < level) !== (h11 < level)) {
              const t = (level - h01) / (h11 - h01 || 1e-6);
              pts.push([(c + t) * cellW, (r + 1) * cellH]);
            }
            if ((h00 < level) !== (h01 < level)) {
              const t = (level - h00) / (h01 - h00 || 1e-6);
              pts.push([c * cellW, (r + t) * cellH]);
            }
            if (pts.length >= 2) {
              ctx.moveTo(pts[0][0], pts[0][1]);
              ctx.lineTo(pts[1][0], pts[1][1]);
            }
          }
        }
      }
      ctx.stroke();
      ctx.restore();
    }

    // Clay-warm prospectivity / anomaly drape
    const drapeScale = hasSatellite ? 0.72 : 0.92;
    hotspots.forEach((hotspot) => {
      const intensity = intensityFn(hotspot);
      const x = clamp(Number(hotspot.x) || 0.5, 0, 1) * width;
      const y = clamp(Number(hotspot.y) || 0.5, 0, 1) * height;
      const radius = width * (0.12 + intensity * 0.085);
      const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius);
      const a0 = Math.round(clamp(0.82 * drapeScale, 0, 1) * 255).toString(16).padStart(2, "0");
      const a1 = Math.round(clamp(0.56 * drapeScale, 0, 1) * 255).toString(16).padStart(2, "0");
      const a2 = Math.round(clamp(0.24 * drapeScale, 0, 1) * 255).toString(16).padStart(2, "0");
      gradient.addColorStop(0, `${heatStops[2]}${a0}`);
      gradient.addColorStop(0.4, `${heatStops[1]}${a1}`);
      gradient.addColorStop(0.76, `${heatStops[0]}${a2}`);
      gradient.addColorStop(1, `${heatStops[0]}00`);
      ctx.fillStyle = gradient;
      ctx.beginPath();
      ctx.ellipse(x, y, radius * 1.22, radius * 0.68, -0.22, 0, Math.PI * 2);
      ctx.fill();
    });

    // Subtle editorial perimeter frame line
    ctx.strokeStyle = hasSatellite ? "rgba(250, 249, 245, 0.22)" : "rgba(20, 20, 19, 0.14)";
    ctx.lineWidth = 2;
    ctx.strokeRect(1, 1, width - 2, height - 2);

    return canvas;
  }

  const api = {
    DEFAULT_BOUNDS,
    lonLatToTileXY,
    chooseTileZoom,
    decodeTerrariumHeight,
    buildEsriTileUrl,
    buildTerrariumTileUrl,
    computeTerrainReliefGrid,
    fetchTileMosaic,
    fetchEsriImageryCanvas,
    fetchTerrariumDemGrid,
    composeTerrainSurfaceCanvas,
  };

  if (globalScope) {
    globalScope.OrenTerrain3D = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : typeof globalThis !== "undefined" ? globalThis : this);
