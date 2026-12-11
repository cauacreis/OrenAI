(function initOrenAIGisExporter(globalScope) {
  "use strict";

  const XML_ESCAPE_MAP = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&apos;",
  };

  function escapeXml(value) {
    if (value === null || value === undefined) return "";
    return String(value).replace(/[&<>"']/g, (ch) => XML_ESCAPE_MAP[ch]);
  }

  function slugify(value) {
    return (
      String(value || "orenai-alvos")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-+|-+$/g, "")
        .slice(0, 48) || "orenai-alvos"
    );
  }

  function filterGeoTargets(targetList) {
    if (!Array.isArray(targetList)) return [];
    return targetList.filter((t) => t && Number.isFinite(t.lat) && Number.isFinite(t.lon));
  }

  function formatPercentile(target) {
    if (target && Number.isFinite(Number(target.percentile))) {
      const pct = Number(target.percentile).toFixed(1);
      const q = target.quartile ? ` (${target.quartile})` : "";
      return `P${pct}${q}`;
    }
    return "N/D";
  }

  function buildKmlDocument(targetList, meta = {}) {
    const geoTargets = filterGeoTargets(targetList);
    const docName = meta.datasetTitle || meta.datasetName || "OrenAI MAPDA — Alvos Priorizados";
    const generatedAt = new Date().toISOString();

    const placemarks = geoTargets
      .map((t) => {
        const status = t.status === "confirmado" || t.status === "rejeitado" ? t.status : "pendente";
        const styleUrl = `#hitl-${status}`;
        const factors = Array.isArray(t.factors) && t.factors.length ? t.factors.join(", ") : "N/D";
        const warnings =
          Array.isArray(t.dataWarnings) && t.dataWarnings.length
            ? t.dataWarnings.join(" | ")
            : t.missingChemWarning
              ? "Fe e Mn zerados — validar ensaio laboratorial"
              : "Nenhum alerta";
        const descLines = [
          `Amostra: ${t.id}`,
          `Litologia / Região: ${t.lithology || t.region || "N/D"}`,
          `Score MAPDA: ${t.score}%`,
          `Percentil: ${formatPercentile(t)}`,
          `Risco: ${t.risk ?? "N/D"}%`,
          `Status HITL: ${status}`,
          `Fatores SHAP: ${factors}`,
          `Alertas de dado: ${warnings}`,
          t.geologistRationale ? `Parecer: ${t.geologistRationale}` : null,
        ]
          .filter(Boolean)
          .join("\n");

        return [
          "    <Placemark>",
          `      <name>${escapeXml(`${t.id} (${t.score}%)`)}</name>`,
          `      <styleUrl>${styleUrl}</styleUrl>`,
          `      <description>${escapeXml(descLines)}</description>`,
          "      <ExtendedData>",
          `        <Data name="sample_id"><value>${escapeXml(t.id)}</value></Data>`,
          `        <Data name="lithology"><value>${escapeXml(t.lithology || t.region || "")}</value></Data>`,
          `        <Data name="score"><value>${escapeXml(t.score)}</value></Data>`,
          `        <Data name="percentile"><value>${escapeXml(Number.isFinite(Number(t.percentile)) ? Number(t.percentile).toFixed(1) : "")}</value></Data>`,
          `        <Data name="quartile"><value>${escapeXml(t.quartile || "")}</value></Data>`,
          `        <Data name="status_hitl"><value>${escapeXml(status)}</value></Data>`,
          "      </ExtendedData>",
          "      <Point>",
          `        <coordinates>${t.lon.toFixed(6)},${t.lat.toFixed(6)},0</coordinates>`,
          "      </Point>",
          "    </Placemark>",
        ].join("\n");
      })
      .join("\n");

    return [
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<kml xmlns="http://www.opengis.net/kml/2.2">',
      "  <Document>",
      `    <name>${escapeXml(docName)}</name>`,
      `    <description>${escapeXml(`Exportado pela OrenAI MAPDA em ${generatedAt}. Alvos: ${geoTargets.length}.`)}</description>`,
      '    <Style id="hitl-confirmado">',
      "      <IconStyle><color>ff609b2b</color><scale>1.2</scale></IconStyle>",
      "    </Style>",
      '    <Style id="hitl-pendente">',
      "      <IconStyle><color>ff7f7e11</color><scale>1.1</scale></IconStyle>",
      "    </Style>",
      '    <Style id="hitl-rejeitado">',
      "      <IconStyle><color>ff374bd9</color><scale>1.0</scale></IconStyle>",
      "    </Style>",
      placemarks,
      "  </Document>",
      "</kml>",
    ].join("\n");
  }

  function buildGeoJsonFeatureCollection(targetList, meta = {}) {
    const geoTargets = filterGeoTargets(targetList);
    const datasetLabel = meta.datasetTitle || meta.datasetName || "OrenAI MAPDA";

    return {
      type: "FeatureCollection",
      name: slugify(datasetLabel),
      crs: {
        type: "name",
        properties: {
          name: meta.crs === "sirgas2000" ? "urn:ogc:def:crs:EPSG::4674" : "urn:ogc:def:crs:OGC:1.3:CRS84",
        },
      },
      features: geoTargets.map((t) => ({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [Number(t.lon.toFixed(6)), Number(t.lat.toFixed(6))],
        },
        properties: {
          sample_id: String(t.id),
          region: String(t.region || ""),
          lithology: String(t.lithology || t.region || ""),
          score: Number(t.score),
          percentile: Number.isFinite(Number(t.percentile)) ? Number(Number(t.percentile).toFixed(1)) : null,
          quartile: t.quartile || null,
          risk: Number.isFinite(Number(t.risk)) ? Number(t.risk) : null,
          status: String(t.status || "pendente"),
          shap_factors: Array.isArray(t.factors) ? t.factors : [],
          data_warnings: Array.isArray(t.dataWarnings) ? t.dataWarnings : [],
          missing_chem_warning: Boolean(t.missingChemWarning),
          geologist_rationale: String(t.geologistRationale || ""),
          dataset: datasetLabel,
        },
      })),
    };
  }

  function triggerBlobDownload(blob, fileName) {
    if (typeof document === "undefined" || typeof URL === "undefined") return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
    globalScope.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportKml(targetList, meta = {}) {
    const geoTargets = filterGeoTargets(targetList);
    if (geoTargets.length === 0) {
      return {
        ok: false,
        count: 0,
        reason: "Nenhum alvo ativo possui coordenadas geográficas (WGS84) válidas para exportar KML.",
      };
    }

    const xml = buildKmlDocument(geoTargets, meta);
    const fileName = `orenai-alvos-${slugify(meta.datasetTitle || meta.datasetName)}.kml`;
    const blob = new Blob([xml], { type: "application/vnd.google-earth.kml+xml;charset=utf-8" });
    triggerBlobDownload(blob, fileName);
    return { ok: true, count: geoTargets.length, fileName, format: "kml" };
  }

  async function exportGis({
    format = "geojson",
    crs = "epsg4326",
    apiClient,
    isOnline = false,
    predictionId = null,
    statusFilter = "all",
    targets = [],
    meta = {},
  } = {}) {
    const cleanFormat = ["geojson", "gpkg", "shp"].includes(format) ? format : "geojson";
    const apiStatus = ["confirmado", "rejeitado", "pendente"].includes(statusFilter) ? statusFilter : null;

    if (isOnline && predictionId && apiClient && typeof apiClient.exportGis === "function") {
      const apiRes = await apiClient.exportGis({
        format: cleanFormat,
        crs,
        predictionId,
        status: apiStatus,
      });

      if (apiRes.ok && apiRes.blob) {
        const ext = cleanFormat === "shp" ? "zip" : cleanFormat;
        const fallbackName = `orenai-${slugify(meta.datasetTitle || predictionId)}.${ext}`;
        const fileName = apiRes.fileName || fallbackName;
        triggerBlobDownload(apiRes.blob, fileName);
        return {
          ok: true,
          source: "api",
          format: cleanFormat,
          actualFormat: cleanFormat,
          fileName,
          count: targets.length,
        };
      }

      if (!apiRes.isNetworkError && apiRes.status && apiRes.status !== 404) {
        return {
          ok: false,
          source: "api",
          reason: apiRes.detail || `Erro HTTP ${apiRes.status} ao exportar GIS pela API.`,
        };
      }
    }

    // Offline / local fallback: export RFC 7946 GeoJSON directly in the browser.
    const geoTargets = filterGeoTargets(targets);
    if (geoTargets.length === 0) {
      return {
        ok: false,
        source: "local_fallback",
        reason: "Nenhum alvo ativo possui coordenadas geográficas (WGS84) válidas para exportar GIS.",
      };
    }

    const fc = buildGeoJsonFeatureCollection(geoTargets, { ...meta, crs });
    const fileName = `orenai-alvos-${slugify(meta.datasetTitle || meta.datasetName)}.geojson`;
    const blob = new Blob([JSON.stringify(fc, null, 2)], { type: "application/geo+json;charset=utf-8" });
    triggerBlobDownload(blob, fileName);
    return {
      ok: true,
      source: "local_fallback",
      requestedFormat: cleanFormat,
      actualFormat: "geojson",
      fileName,
      count: geoTargets.length,
    };
  }

  globalScope.OrenAIGisExporter = {
    escapeXml,
    buildKmlDocument,
    buildGeoJsonFeatureCollection,
    exportKml,
    exportGis,
  };
})(typeof window !== "undefined" ? window : globalThis);
