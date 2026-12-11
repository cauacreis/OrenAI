(function initOrenAIDataParser(globalScope) {
  "use strict";

  const helpers = globalScope.OrenAIHelpers || {};
  const haversineKm =
    typeof helpers.haversineKm === "function"
      ? helpers.haversineKm
      : function fallbackHaversine() {
          return 0;
        };

  function splitCsvLine(line, separator) {
    const cells = [];
    let current = "";
    let inQuotes = false;
    for (let i = 0; i < line.length; i += 1) {
      const ch = line[i];
      if (ch === '"') {
        if (inQuotes && line[i + 1] === '"') {
          current += '"';
          i += 1;
        } else {
          inQuotes = !inQuotes;
        }
      } else if (ch === separator && !inQuotes) {
        cells.push(current.trim());
        current = "";
      } else {
        current += ch;
      }
    }
    cells.push(current.trim());
    return cells;
  }

  function parseCsvProfile(text) {
    if (typeof text !== "string") {
      return {
        ok: false,
        reason: "Conteúdo CSV inválido.",
        missingColumns: ["latitude / longitude (ou x / y)"],
        detectedHeaders: [],
      };
    }

    const cleanText = text.replace(/^\uFEFF/, "");
    const lines = cleanText
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean);

    if (lines.length < 2) {
      return {
        ok: false,
        reason: "O arquivo CSV precisa ter cabeçalho e pelo menos uma linha de amostra.",
        missingColumns: ["linhas de dados"],
        detectedHeaders: lines.length === 1 ? splitCsvLine(lines[0], lines[0].includes(";") ? ";" : ",") : [],
      };
    }

    const separator = lines[0].includes(";") ? ";" : ",";
    const headers = splitCsvLine(lines[0], separator)
      .map((col) => col.replace(/^"|"$/g, "").trim())
      .filter(Boolean);

    if (headers.length < 2) {
      return {
        ok: false,
        reason: "Não foi possível identificar colunas separadas por vírgula ou ponto-e-vírgula.",
        missingColumns: ["latitude / longitude (ou x / y)", "identificador ou atributo geoquímico"],
        detectedHeaders: headers,
      };
    }

    const rows = [];
    for (let i = 1; i < lines.length; i += 1) {
      const values = splitCsvLine(lines[i], separator);
      const row = {};
      headers.forEach((header, idx) => {
        row[header] = (values[idx] ?? "").replace(/^"|"$/g, "").trim();
      });
      rows.push(row);
    }

    return {
      ok: true,
      samples: rows.length,
      variables: Math.max(1, headers.length),
      headers,
      rows,
    };
  }

  function parseJsonProfile(text) {
    let parsed;
    try {
      parsed = JSON.parse(text);
    } catch (error) {
      return {
        ok: false,
        reason: "JSON malformado. Verifique a sintaxe do arquivo.",
        missingColumns: ["JSON válido"],
        detectedHeaders: [],
      };
    }

    const rows = Array.isArray(parsed)
      ? parsed
      : parsed && Array.isArray(parsed.samples)
        ? parsed.samples
        : [];
    const firstRow = rows.find((row) => row && typeof row === "object");

    if (!firstRow || rows.length === 0) {
      return {
        ok: false,
        reason: "O JSON não contém uma lista de amostras em raiz ou em { samples: [...] }.",
        missingColumns: ["array de amostras"],
        detectedHeaders: [],
      };
    }

    const headers = Object.keys(firstRow);
    return {
      ok: true,
      samples: rows.length,
      variables: Math.max(1, headers.length),
      headers,
      rows,
    };
  }

  function normalizeUncertaintyLevel(value) {
    const raw = String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .trim()
      .toUpperCase();
    if (raw === "ALTA" || raw === "HIGH") return "ALTA";
    if (raw === "MEDIA" || raw === "MEDIO" || raw === "MEDIUM") return "MEDIA";
    return "BAIXA";
  }

  function computeUncertaintyMetrics({ score, risk, missingChemWarning, rawUncertainty }) {
    const parsedRaw = Number(rawUncertainty);
    if (Number.isFinite(parsedRaw) && parsedRaw >= 0) {
      const normalized = parsedRaw > 1 ? Math.min(1, parsedRaw / 100) : Math.min(1, parsedRaw);
      const uncertainty = Number(normalized.toFixed(4));
      const uncertaintyPct = Math.round(uncertainty * 100);
      const uncertaintyLevel = uncertainty >= 0.65 ? "ALTA" : uncertainty >= 0.35 ? "MEDIA" : "BAIXA";
      return { uncertainty, uncertaintyPct, uncertaintyLevel };
    }

    const p = Math.min(0.98, Math.max(0.02, (Number(score) || 50) / 100));
    const entropy = -(p * Math.log2(p) + (1 - p) * Math.log2(1 - p));
    const riskNorm = Math.min(1, Math.max(0, (Number(risk) || 30) / 100));
    const chemBoost = missingChemWarning ? 0.22 : 0;
    const uncertainty = Number(Math.min(0.98, Math.max(0.08, 0.45 * entropy + 0.35 * riskNorm + chemBoost)).toFixed(4));
    const uncertaintyPct = Math.round(uncertainty * 100);
    const uncertaintyLevel = uncertainty >= 0.65 ? "ALTA" : uncertainty >= 0.35 ? "MEDIA" : "BAIXA";
    return { uncertainty, uncertaintyPct, uncertaintyLevel };
  }

  function quartileForPercentile(percentile) {
    const p = Number(percentile);
    if (!Number.isFinite(p)) return "Q2";
    if (p >= 75) return "Q4";
    if (p >= 50) return "Q3";
    if (p >= 25) return "Q2";
    return "Q1";
  }

  function computeEmpiricalPercentiles(scores) {
    if (!Array.isArray(scores) || scores.length === 0) return [];
    const n = scores.length;
    const indexed = scores.map((val, idx) => ({
      idx,
      val: Number.isFinite(Number(val)) ? Number(val) : 0,
    }));
    indexed.sort((a, b) => a.val - b.val);

    const percentiles = new Array(n).fill(0);
    let i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && indexed[j + 1].val === indexed[i].val) {
        j += 1;
      }
      // Average 1-based rank matching pandas Series.rank(method="average", pct=True) * 100
      const avgRank = (i + 1 + (j + 1)) / 2;
      const pct = Number(((avgRank / n) * 100).toFixed(1));
      for (let k = i; k <= j; k += 1) {
        percentiles[indexed[k].idx] = pct;
      }
      i = j + 1;
    }
    return percentiles;
  }

  function applyPercentiles(items) {
    if (!Array.isArray(items) || items.length === 0) return;
    const computed = computeEmpiricalPercentiles(items.map((item) => item.score));
    items.forEach((item, idx) => {
      const existing = Number(item.percentile);
      const pct =
        Number.isFinite(existing) && existing >= 0 && existing <= 100
          ? Number(existing.toFixed(1))
          : computed[idx];
      item.percentile = pct;
      item.quartile = item.quartile || quartileForPercentile(pct);
    });
  }

  function buildRealTargetsFromRows(rows, headers) {
    if (!Array.isArray(rows) || rows.length === 0 || !Array.isArray(headers)) {
      return {
        ok: false,
        reason: "Nenhuma linha de dados encontrada no arquivo.",
        missingColumns: ["latitude / longitude (ou x / y)"],
        detectedHeaders: headers || [],
      };
    }

    const latKey = headers.find((h) => /^lat(itude)?$/i.test(h));
    const lonKey = headers.find((h) => /^lon(g(itude)?)?$/i.test(h));
    const xKey = headers.find((h) => /^(x|utm_e|easting)$/i.test(h));
    const yKey = headers.find((h) => /^(y|utm_n|northing)$/i.test(h));
    const idKey = headers.find((h) => /^sample_id$/i.test(h)) || headers.find((h) => /id|processo/i.test(h));
    const regionKey =
      headers.find((h) => /^empresa_ou_toponimia$/i.test(h)) ||
      headers.find((h) => /unidade_litologica|region|projeto|municipio|state|nome/i.test(h));
    const lithologyKey =
      headers.find((h) => /^(unidade_litologica|litologia|lithology)$/i.test(h)) ||
      headers.find((h) => /^(matrix|substancia)$/i.test(h)) ||
      regionKey;
    const scoreKey =
      headers.find((h) => /^score_anomalia_mapda$/i.test(h)) || headers.find((h) => /score/i.test(h));
    const percentileKey = headers.find((h) => /^percentil(_mapda)?$|^percentile$/i.test(h));
    const uncertaintyKey = headers.find((h) => /^uncertainty(_pct)?$|^incerteza$/i.test(h));
    const factorKey =
      headers.find((h) => /^fatores_dominantes$/i.test(h)) || headers.find((h) => /factors/i.test(h));
    const phaseKey =
      headers.find((h) => /^fase_ou_status$/i.test(h)) || headers.find((h) => /fase|status|substancia/i.test(h));

    const chemKeys = headers.filter((h) => /^(au|as|cu|ag|zn|pb|ni|co|fe|mn|sb|mo)(_|$)/i.test(h));

    const chemMedians = {};
    chemKeys.forEach((key) => {
      const vals = rows
        .map((row) => Number.parseFloat(row[key]))
        .filter((num) => Number.isFinite(num))
        .sort((a, b) => a - b);
      chemMedians[key] = vals.length ? vals[Math.floor(vals.length / 2)] || 1 : 1;
    });

    const scored = rows.map((row, idx) => {
      const rawLat = latKey ? Number.parseFloat(row[latKey]) : NaN;
      const rawLon = lonKey ? Number.parseFloat(row[lonKey]) : NaN;
      const hasValidLatLon =
        Number.isFinite(rawLat) &&
        Number.isFinite(rawLon) &&
        rawLat >= -90 &&
        rawLat <= 90 &&
        rawLon >= -180 &&
        rawLon <= 180;
      const lat = hasValidLatLon ? rawLat : NaN;
      const lon = hasValidLatLon ? rawLon : NaN;

      const rawX = xKey ? Number.parseFloat(row[xKey]) : NaN;
      const rawY = yKey ? Number.parseFloat(row[yKey]) : NaN;
      const hasValidUtm = Number.isFinite(rawX) && Number.isFinite(rawY);

      let score = scoreKey ? Number.parseFloat(row[scoreKey]) : NaN;
      let factors =
        factorKey && row[factorKey]
          ? String(row[factorKey])
              .split(/[\/|,;]+/)
              .map((s) => s.trim())
              .filter(Boolean)
          : [];
      let risk = 28;

      if (!Number.isFinite(score)) {
        if (chemKeys.length > 0) {
          const ratios = chemKeys
            .map((key) => {
              const val = Number.parseFloat(row[key]);
              if (!Number.isFinite(val)) return { key, ratio: 0 };
              const med = Math.max(chemMedians[key], 0.05);
              return {
                key: key.split("_")[0].replace(/^(.)/, (m) => m.toUpperCase()),
                ratio: Math.log1p(Math.max(0, val) / med),
              };
            })
            .sort((a, b) => b.ratio - a.ratio);

          const topSum = ratios.slice(0, 3).reduce((acc, item) => acc + item.ratio, 0);
          score = Math.round(Math.min(96, Math.max(38, 42 + topSum * 11)));
          if (factors.length === 0) {
            factors = ratios.slice(0, 3).map((item) => item.key);
          }
          const feVal = Number.parseFloat(row.fe_pct || row.Fe || "0");
          const auVal = Number.parseFloat(row.au_ppb || row.Au || "0");
          risk = feVal > 8 && auVal < 5 ? 58 : Math.max(14, Math.min(62, Math.round(78 - score * 0.65)));
        } else {
          const phaseText = `${row.fase_ou_status || (phaseKey ? row[phaseKey] : "")} ${row.substancia || ""}`.toUpperCase();
          const isGold = phaseText.includes("OURO");
          const isLavra = phaseText.includes("CONCESSÃO DE LAVRA") || /\bMINA\b/.test(phaseText);
          const isReqLavra = phaseText.includes("REQUERIMENTO DE LAVRA") || phaseText.includes("GARIMPO");
          score = isLavra ? 92 : isReqLavra ? 85 : phaseText.includes("PESQUISA") ? 74 : 61;
          if (isGold) score = Math.min(96, score + 4);
          factors = [
            row.substancia || "Ouro",
            row.fase_ou_status || "ANM",
            row.area_ha ? `${row.area_ha}ha` : "Crixás",
          ]
            .filter(Boolean)
            .slice(0, 3);
          risk = isLavra ? 16 : isReqLavra ? 26 : 38;
        }
      } else {
        score = Math.round(Math.min(98, Math.max(15, score)));
        const feVal = Number.parseFloat(row.fe_pct || row.Fe || "0");
        const auVal = Number.parseFloat(row.au_ppb || row.Au || "0");
        risk = feVal > 12 && auVal < 10 ? 54 : Math.max(14, Math.min(65, Math.round(82 - score * 0.68)));
      }

      const rawId = idKey && row[idKey] ? String(row[idKey]).trim() : "";
      const rawRegion = regionKey && row[regionKey] ? String(row[regionKey]).trim() : "";
      const rawLithology = lithologyKey && row[lithologyKey] ? String(row[lithologyKey]).trim() : "";
      const hasFeCol = headers.some((h) => /^fe(_pct)?$/i.test(h));
      const hasMnCol = headers.some((h) => /^mn(_mgkg)?$/i.test(h));
      const feRaw = Number.parseFloat(row.fe_pct ?? row.Fe ?? "");
      const mnRaw = Number.parseFloat(row.mn_mgkg ?? row.Mn ?? "");
      const zeroFeMn =
        hasFeCol &&
        hasMnCol &&
        Number.isFinite(feRaw) &&
        Number.isFinite(mnRaw) &&
        feRaw === 0 &&
        mnRaw === 0;

      const chemValues = chemKeys.map((k) => Number.parseFloat(row[k]));
      const allChemZeroOrMissing =
        chemKeys.length >= 3 && chemValues.every((v) => !Number.isFinite(v) || v === 0);

      const missingChemWarning = zeroFeMn || allChemZeroOrMissing;
      const dataWarnings = [];
      if (zeroFeMn) {
        dataWarnings.push("Fe e Mn zerados na amostra (possível dado ausente de laboratório).");
      } else if (allChemZeroOrMissing) {
        dataWarnings.push("Variáveis geoquímicas zeradas ou ausentes na amostra.");
      }

      const rawPercentile = percentileKey ? Number.parseFloat(row[percentileKey]) : NaN;
      const rawUncertainty = uncertaintyKey ? Number.parseFloat(row[uncertaintyKey]) : NaN;
      const uncertaintyInfo = computeUncertaintyMetrics({
        score,
        risk,
        missingChemWarning,
        rawUncertainty,
      });
      const distGoldRaw = Number.parseFloat(row.dist_ouro_real_km ?? "");
      const distGoldKm = Number.isFinite(distGoldRaw) ? distGoldRaw : null;

      return {
        id: rawId || `AM-${String(idx + 1).padStart(3, "0")}`,
        region: rawRegion ? rawRegion.slice(0, 26) : "Região importada",
        lithology: rawLithology ? rawLithology.slice(0, 42) : rawRegion ? rawRegion.slice(0, 42) : "Não informada",
        score,
        percentile: Number.isFinite(rawPercentile) ? rawPercentile : NaN,
        quartile: "",
        uncertainty: uncertaintyInfo.uncertainty,
        uncertaintyPct: uncertaintyInfo.uncertaintyPct,
        uncertaintyLevel: uncertaintyInfo.uncertaintyLevel,
        factors: factors.length ? factors.slice(0, 3) : ["Geoq.", "ESP"],
        shapBreakdown: [],
        dataWarnings,
        geologistRationale: "",
        status: "pendente",
        lat,
        lon,
        utmX: hasValidUtm ? rawX : NaN,
        utmY: hasValidUtm ? rawY : NaN,
        risk,
        geochem: Math.min(96, Math.max(40, Math.round(score * 0.94 + 4))),
        missingChemWarning,
        distGoldKm,
      };
    });

    const validGeo = scored.filter((item) => Number.isFinite(item.lat) && Number.isFinite(item.lon));
    const validUtm = scored.filter((item) => Number.isFinite(item.utmX) && Number.isFinite(item.utmY));

    if (validGeo.length === 0 && validUtm.length === 0) {
      const missingColumns = [];
      if (!latKey || !lonKey) missingColumns.push("latitude e longitude (WGS84) ou x e y (UTM)");
      else missingColumns.push("valores numéricos válidos de latitude/longitude");
      return {
        ok: false,
        reason:
          "O arquivo não possui coordenadas geográficas (latitude/longitude) nem coordenadas planas (x/y) válidas para projeção nos mapas.",
        missingColumns,
        detectedHeaders: headers,
      };
    }

    const coordinateMode = validGeo.length > 0 ? "geographic" : "local_utm";
    let geoBounds = null;

    if (coordinateMode === "geographic") {
      const lats = validGeo.map((item) => item.lat);
      const lons = validGeo.map((item) => item.lon);
      const minLat = Math.min(...lats);
      const maxLat = Math.max(...lats);
      const minLon = Math.min(...lons);
      const maxLon = Math.max(...lons);
      const spanLat = Math.max(maxLat - minLat, 0.01);
      const spanLon = Math.max(maxLon - minLon, 0.01);
      const centerLat = (minLat + maxLat) / 2;
      const centerLon = (minLon + maxLon) / 2;

      geoBounds = {
        minLat,
        maxLat,
        minLon,
        maxLon,
        centerLat,
        centerLon,
        widthKm: haversineKm(centerLat, minLon, centerLat, maxLon),
        heightKm: haversineKm(minLat, centerLon, maxLat, centerLon),
      };

      scored.forEach((item, idx) => {
        if (Number.isFinite(item.lat) && Number.isFinite(item.lon)) {
          item.x = Number((0.12 + ((item.lon - minLon) / spanLon) * 0.76).toFixed(3));
          item.y = Number((0.14 + ((maxLat - item.lat) / spanLat) * 0.72).toFixed(3));
        } else {
          item.x = Number((0.18 + ((idx * 17) % 68) / 100).toFixed(3));
          item.y = Number((0.2 + ((idx * 23) % 60) / 100).toFixed(3));
        }
      });
    } else {
      const xs = validUtm.map((item) => item.utmX);
      const ys = validUtm.map((item) => item.utmY);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const spanX = Math.max(maxX - minX, 1);
      const spanY = Math.max(maxY - minY, 1);

      geoBounds = {
        widthKm: spanX > 500 ? spanX / 1000 : 0,
        heightKm: spanY > 500 ? spanY / 1000 : 0,
      };

      scored.forEach((item, idx) => {
        if (Number.isFinite(item.utmX) && Number.isFinite(item.utmY)) {
          item.x = Number((0.12 + ((item.utmX - minX) / spanX) * 0.76).toFixed(3));
          item.y = Number((0.14 + ((maxY - item.utmY) / spanY) * 0.72).toFixed(3));
        } else {
          item.x = Number((0.18 + ((idx * 17) % 68) / 100).toFixed(3));
          item.y = Number((0.2 + ((idx * 23) % 60) / 100).toFixed(3));
        }
      });
    }

    applyPercentiles(scored);
    const sorted = [...scored].sort((a, b) => b.score - a.score);
    const rankedTargets = sorted.slice(0, 50);
    const topTargets = rankedTargets.slice(0, 10);

    const distinctHotspots = [];
    for (const item of sorted) {
      const tooClose = distinctHotspots.some((h) => Math.hypot(h.x - item.x, h.y - item.y) < 0.14);
      if (!tooClose) {
        distinctHotspots.push(item);
        if (distinctHotspots.length >= 5) break;
      }
    }
    if (distinctHotspots.length < 3) {
      for (const item of sorted) {
        if (!distinctHotspots.includes(item)) {
          distinctHotspots.push(item);
          if (distinctHotspots.length >= 4) break;
        }
      }
    }

    const topHotspots = distinctHotspots.map((item, idx) => ({
      x: item.x,
      y: item.y,
      lat: item.lat,
      lon: item.lon,
      score: item.score,
      geochem: item.geochem,
      risk: item.risk,
      uncertaintyPct: item.uncertaintyPct,
      label: item.id.slice(0, 14) || `Zona ${idx + 1}`,
    }));

    const meshPoints = sorted.slice(0, 260).map((item) => ({
      x: item.x,
      y: item.y,
      lat: item.lat,
      lon: item.lon,
      score: item.score,
      geochem: item.geochem,
      risk: item.risk,
      uncertaintyPct: item.uncertaintyPct,
      id: item.id,
      region: item.region,
    }));

    return {
      ok: true,
      rankedTargets,
      topTargets,
      topHotspots,
      meshPoints,
      strongCount: sorted.filter((item) => item.score >= 80).length,
      totalScored: sorted.length,
      coordinateMode,
      geoBounds,
    };
  }

  function buildDatasetFromApiResponse(apiResponse, sourceRows = []) {
    if (!apiResponse || !Array.isArray(apiResponse.targets) || apiResponse.targets.length === 0) {
      return {
        ok: false,
        reason: "A API não retornou alvos válidos para o dataset enviado.",
        missingColumns: ["latitude", "longitude"],
        detectedHeaders: [],
      };
    }

    const lithologyById = new Map();
    if (Array.isArray(sourceRows)) {
      sourceRows.forEach((row) => {
        if (!row || typeof row !== "object") return;
        const sid = String(row.sample_id ?? row.amostra ?? row.id ?? row.codigo ?? "").trim();
        const lito = String(
          row.unidade_litologica ?? row.litologia ?? row.lithology ?? row.matrix ?? row.substancia ?? "",
        ).trim();
        if (sid && lito) {
          lithologyById.set(sid, lito);
        }
      });
    }

    const scored = apiResponse.targets.map((item, idx) => {
      const lat = Number(item.latitude);
      const lon = Number(item.longitude);
      const score = Number.isFinite(Number(item.score)) ? Number(Number(item.score).toFixed(1)) : 50;
      const risk = Number.isFinite(Number(item.risk)) ? Math.round(Number(item.risk)) : 30;
      const sid = String(item.sample_id || `AM-${String(idx + 1).padStart(3, "0")}`).trim();
      const regionRaw = String(item.region || "Área importada").trim();
      const lithologyRaw = lithologyById.get(sid) || regionRaw || "Não informada";
      const breakdown = Array.isArray(item.shap_breakdown)
        ? item.shap_breakdown.map((entry) => ({
            feature: String(entry.feature || "Fator"),
            contribution: Number(entry.contribution) || 0,
          }))
        : [];
      const factors =
        Array.isArray(item.shap_factors) && item.shap_factors.length > 0
          ? item.shap_factors.slice(0, 3).map((f) => String(f))
          : breakdown.slice(0, 3).map((b) => b.feature);
      const warnings = Array.isArray(item.data_warnings) ? item.data_warnings.map((w) => String(w)) : [];
      const missingChemWarning = warnings.some((w) => /fe\s*e\s*mn\s*zerad|dado\s*ausente|zerad/i.test(w));
      const apiPct = Number(item.percentile ?? item.percentil_mapda);
      const uncertaintyInfo = computeUncertaintyMetrics({
        score,
        risk,
        missingChemWarning,
        rawUncertainty: item.uncertainty,
      });

      return {
        id: sid,
        region: regionRaw.slice(0, 26),
        lithology: lithologyRaw.slice(0, 42),
        score,
        percentile: Number.isFinite(apiPct) ? apiPct : NaN,
        quartile: String(item.quartile || item.quartil_mapda || ""),
        uncertainty: uncertaintyInfo.uncertainty,
        uncertaintyPct: uncertaintyInfo.uncertaintyPct,
        uncertaintyLevel: normalizeUncertaintyLevel(item.uncertainty_level || uncertaintyInfo.uncertaintyLevel),
        confidence: String(item.confidence || (score >= 80 ? "alta" : score >= 65 ? "media" : "baixa")),
        factors: factors.length > 0 ? factors : ["MAPDA", "TreeSHAP"],
        shapBreakdown: breakdown,
        dataWarnings: warnings,
        geologistRationale: String(item.geologist_rationale || ""),
        status: item.status || "pendente",
        lat: Number.isFinite(lat) ? lat : NaN,
        lon: Number.isFinite(lon) ? lon : NaN,
        utmX: NaN,
        utmY: NaN,
        risk,
        riskLevel: String(item.risk_level || (risk >= 55 ? "alto" : risk >= 35 ? "medio" : "baixo")),
        geochem: Math.min(96, Math.max(40, Math.round(score * 0.94 + 4))),
        missingChemWarning,
        distGoldKm: null,
      };
    });

    const validGeo = scored.filter((item) => Number.isFinite(item.lat) && Number.isFinite(item.lon));
    if (validGeo.length === 0) {
      return {
        ok: false,
        reason: "Os alvos retornados pela API não possuem latitude/longitude válidas.",
        missingColumns: ["latitude", "longitude"],
        detectedHeaders: [],
      };
    }

    const lats = validGeo.map((item) => item.lat);
    const lons = validGeo.map((item) => item.lon);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const spanLat = Math.max(maxLat - minLat, 0.01);
    const spanLon = Math.max(maxLon - minLon, 0.01);
    const centerLat = (minLat + maxLat) / 2;
    const centerLon = (minLon + maxLon) / 2;

    const geoBounds = {
      minLat,
      maxLat,
      minLon,
      maxLon,
      centerLat,
      centerLon,
      widthKm: haversineKm(centerLat, minLon, centerLat, maxLon),
      heightKm: haversineKm(minLat, centerLon, maxLat, centerLon),
    };

    scored.forEach((item, idx) => {
      if (Number.isFinite(item.lat) && Number.isFinite(item.lon)) {
        item.x = Number((0.12 + ((item.lon - minLon) / spanLon) * 0.76).toFixed(3));
        item.y = Number((0.14 + ((maxLat - item.lat) / spanLat) * 0.72).toFixed(3));
      } else {
        item.x = Number((0.18 + ((idx * 17) % 68) / 100).toFixed(3));
        item.y = Number((0.2 + ((idx * 23) % 60) / 100).toFixed(3));
      }
    });

    applyPercentiles(scored);
    const sorted = [...scored].sort((a, b) => b.score - a.score);
    const rankedTargets = sorted.slice(0, 50);
    const topTargets = rankedTargets.slice(0, 10);

    const distinctHotspots = [];
    for (const item of sorted) {
      const tooClose = distinctHotspots.some((h) => Math.hypot(h.x - item.x, h.y - item.y) < 0.14);
      if (!tooClose) {
        distinctHotspots.push(item);
        if (distinctHotspots.length >= 5) break;
      }
    }
    if (distinctHotspots.length < 3) {
      for (const item of sorted) {
        if (!distinctHotspots.includes(item)) {
          distinctHotspots.push(item);
          if (distinctHotspots.length >= 4) break;
        }
      }
    }

    const topHotspots = distinctHotspots.map((item, idx) => ({
      x: item.x,
      y: item.y,
      lat: item.lat,
      lon: item.lon,
      score: item.score,
      geochem: item.geochem,
      risk: item.risk,
      uncertaintyPct: item.uncertaintyPct,
      label: item.id.slice(0, 14) || `Zona ${idx + 1}`,
    }));

    const meshPoints = sorted.slice(0, 260).map((item) => ({
      x: item.x,
      y: item.y,
      lat: item.lat,
      lon: item.lon,
      score: item.score,
      geochem: item.geochem,
      risk: item.risk,
      uncertaintyPct: item.uncertaintyPct,
      id: item.id,
      region: item.region,
    }));

    return {
      ok: true,
      rankedTargets,
      topTargets,
      topHotspots,
      meshPoints,
      strongCount:
        apiResponse.cluster_summary && Number.isFinite(Number(apiResponse.cluster_summary.strong_count))
          ? Number(apiResponse.cluster_summary.strong_count)
          : sorted.filter((item) => item.score >= 80).length,
      totalScored: sorted.length,
      coordinateMode: "geographic",
      geoBounds,
      apiMeta: {
        predictionId: apiResponse.prediction_id || null,
        tenantId: apiResponse.tenant_id || null,
        modelVersion: apiResponse.model_version || "orenai_mapda_goias_gold_v1",
        engine: apiResponse.engine || "mapda_api",
        intent: apiResponse.intent || null,
      },
    };
  }

  function extractUniqueLithologies(targetList) {
    if (!Array.isArray(targetList)) return [];
    const unique = new Set();
    targetList.forEach((item) => {
      const value = String(item.lithology || item.region || "").trim();
      if (value) unique.add(value);
    });
    return Array.from(unique).sort((a, b) => a.localeCompare(b, "pt-BR"));
  }

  function filterTargets(targetList, filters = {}) {
    if (!Array.isArray(targetList)) return [];
    const minScore = Number.isFinite(Number(filters.minScore)) ? Number(filters.minScore) : 0;
    const lithology = String(filters.lithology || "all").trim();
    const status = String(filters.status || "all").trim();
    const uncertainty = String(filters.uncertainty || "all").trim().toUpperCase();

    return targetList.filter((target) => {
      if ((Number(target.score) || 0) < minScore) return false;
      if (lithology !== "all") {
        const targetLito = String(target.lithology || target.region || "").trim();
        if (targetLito !== lithology) return false;
      }
      if (status !== "all" && target.status !== status) return false;
      if (uncertainty !== "ALL") {
        if (normalizeUncertaintyLevel(target.uncertaintyLevel) !== uncertainty) return false;
      }
      return true;
    });
  }

  function deriveDatasetQuality(profile) {
    const variableBonus = Math.min(6, Math.floor(profile.variables / 3));
    const samplePenalty = profile.samples < 30 ? 9 : profile.samples < 80 ? 4 : 0;
    const integrity = Math.max(78, Math.min(98, 90 + variableBonus - samplePenalty));
    const outliers = Math.max(3, Math.round(profile.samples * 0.11));
    return { integrity, outliers };
  }

  globalScope.OrenAIDataParser = {
    splitCsvLine,
    parseCsvProfile,
    parseJsonProfile,
    computeUncertaintyMetrics,
    normalizeUncertaintyLevel,
    computeEmpiricalPercentiles,
    quartileForPercentile,
    buildRealTargetsFromRows,
    buildDatasetFromApiResponse,
    extractUniqueLithologies,
    filterTargets,
    deriveDatasetQuality,
  };
})(typeof window !== "undefined" ? window : globalThis);
