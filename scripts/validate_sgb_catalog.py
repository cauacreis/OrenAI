"""Auditoria completa dos 12 datasets SGB/CPRM (`data/goias_sgb/`) e geração de presets validados.

Uso:
    python scripts/validate_sgb_catalog.py              # Audita o catálogo SGB e imprime resumo
    python scripts/validate_sgb_catalog.py --generate   # Audita e gera presets + manifest + audit JSON
    python scripts/validate_sgb_catalog.py --check      # Valida raw + reference_maps + processed (exit 1 se violação)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

# Limites geográficos oficiais usados na auditoria (WGS84 / SIRGAS 2000)
BRAZIL_BBOX: tuple[float, float, float, float] = (-34.0, 6.0, -74.0, -34.0)  # lat_min, lat_max, lon_min, lon_max
GOIAS_BBOX: tuple[float, float, float, float] = (-19.6, -12.3, -53.3, -45.8)  # lat_min, lat_max, lon_min, lon_max
FOLHA_IPORA_BBOX: tuple[float, float, float, float] = (-17.0, -16.0, -52.5, -51.0)

MAX_FILE_BYTES: int = 25 * 1024 * 1024  # CI Gate (.github/workflows/ci.yml)

# Expressões regulares para validação de encoding, números e segurança CSV
_MOJIBAKE_RE = re.compile(r"Ã[\x80-\xbf]|Â[\x80-\xbf]|\ufffd")
_CENSORED_RE = re.compile(r"^\s*<\s*([+-]?\d+(?:[.,]\d+)?)\s*$")
_PTBR_THOUSANDS_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d{3})*),(\d+)\s*$")
_SIMPLE_COMMA_RE = re.compile(r"^\s*([+-]?\d+),(\d+)\s*$")
_NUMERIC_STRICT_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")
_FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r", "\n")
_FORMULA_CONTROL_CHARS: tuple[str, ...] = ("\t", "\r", "\n")
_FORMULA_STRIP_CHARS: str = "=+-@\t\r\n "

_MISSING_TOKENS: frozenset[str] = frozenset(
    {
        "",
        "na",
        "nan",
        "null",
        "nd",
        "n/d",
        "-",
        "não detectado",
        "nao detectado",
        "interferência",
        "interferencia",
    }
)

# Catálogo oficial esperado dos 12 arquivos em data/goias_sgb/
EXPECTED_CATALOG_FILES: tuple[str, ...] = (
    "README.md",
    "raw/sgb_goias_ambiental_sedimento_multielem_au.csv",
    "raw/sgb_goias_bambui_pontalina_bateia_au.csv",
    "raw/sgb_goias_folha_ipora_oeste_solo_au.csv",
    "raw/sgb_goias_metalogenia_solo_sed_au.csv",
    "raw/sgb_noroeste_goias_sedimento_au.csv",
    "reference_maps/folha_ipora_se22vb_referencia.json",
    "reference_maps/sgb_distritos_auriferos_br.geojson",
    "reference_maps/sgb_estruturas_falhas_regioes.json",
    "reference_maps/sgb_litologia_estados_regioes.json",
    "reference_maps/sgb_ocorrencias_minerais_go_mt_mg_pa.csv",
    "reference_maps/sgb_provincias_auriferas_br.geojson",
)

RAW_SURVEY_FILES: frozenset[str] = frozenset(p for p in EXPECTED_CATALOG_FILES if p.startswith("raw/"))

REQUIRED_PRESET_BASE_COLS: tuple[str, ...] = (
    "sample_id",
    "region",
    "matrix",
    "fonte_campanha",
    "latitude",
    "longitude",
)

# Rótulos concisos (<= 26 chars) compatíveis com a coluna `region` da UI MVP
_PONTALINA_REGION_MAP: dict[str, str] = {
    "Pontalina": "Pontalina (GO)",
    "Geoquímica do Bambuí - Etapa I - GO": "Bambuí Etapa I (GO)",
    "Geoquímica do Bambuí - Etapa II - GO": "Bambuí Etapa II (GO)",
    "Geoquímica do Bambuí - Etapa II - MG": "Bambuí Etapa II (MG)",
    "Geoquímica do Bambuí - Piloto": "Bambuí Piloto (GO/MG)",
    "Rio das Almas": "Rio das Almas (GO)",
    "Rio Maranhão": "Rio Maranhão (GO)",
}


@dataclass(frozen=True)
class AssayColumnSpec:
    """Especificação de conversão de unidade física para coluna geoquímica real."""

    raw_col: str
    out_col: str
    scale: float = 1.0  # Fator multiplicativo físico exato (ex.: ppm->ppb = 1000, ppb->mgkg = 0.001)
    decimals: int = 4


@dataclass(frozen=True)
class PresetSpec:
    """Contrato de geração de um preset limpo em `data/goias_sgb/processed/`."""

    preset_id: str
    label: str
    description: str
    raw_relpath: str
    output_filename: str
    id_column: str
    project_column: str
    matrix_column: str
    default_region: str | None
    region_map: dict[str, str]
    assays: tuple[AssayColumnSpec, ...]
    units_note: str
    featured_for_ui: bool = False


PRESET_SPECS: tuple[PresetSpec, ...] = (
    PresetSpec(
        preset_id="ipora_oeste",
        label="Iporá Oeste · Solo (SGB)",
        description=(
            "Amostras de solo da Folha Iporá Oeste / corredor oeste de Goiás "
            "(Programa Geoquímica Ambiental SUREG/GO, ICP-MS água régia)."
        ),
        raw_relpath="raw/sgb_goias_folha_ipora_oeste_solo_au.csv",
        output_filename="ipora_oeste_ready.csv",
        id_column="AMOSTRA",
        project_column="PROJETO",
        matrix_column="CLASSE_AMO",
        default_region="Folha Iporá Oeste",
        region_map={},
        assays=(
            AssayColumnSpec("AU", "au_ppb", scale=1.0, decimals=4),
            # Raw UNIDADE='ppb'; Ag convertido exatamente de ppb -> mg/kg (÷1000) para escala MAPDA
            AssayColumnSpec("AG", "ag_mgkg", scale=0.001, decimals=6),
            AssayColumnSpec("HG", "hg_ppb", scale=1.0, decimals=4),
        ),
        units_note="AU e HG em ppb; AG convertido exatamente de ppb para mg/kg (÷1000); censurados <LD -> 0.5*LD.",
        featured_for_ui=True,
    ),
    PresetSpec(
        preset_id="pontalina_bateia",
        label="Pontalina / Bambuí · Bateia (SGB)",
        description=(
            "Concentrados de bateia de Pontalina, Bambuí (GO/MG), Rio das Almas e Rio Maranhão "
            "(278 AA-HBr/Br + 4 OES multielementares)."
        ),
        raw_relpath="raw/sgb_goias_bambui_pontalina_bateia_au.csv",
        output_filename="pontalina_bateia_ready.csv",
        id_column="AMOSTRA",
        project_column="PROJETO",
        matrix_column="CLASSE_AMO",
        default_region=None,
        region_map=_PONTALINA_REGION_MAP,
        assays=(
            # Raw UNIDADE='ppm'; Au convertido exatamente de ppm -> ppb (×1000) conforme contrato OrenAI
            AssayColumnSpec("AU", "au_ppb", scale=1000.0, decimals=3),
            AssayColumnSpec("AG", "ag_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("CU", "cu_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("PB", "pb_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("BA", "ba_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("NI", "ni_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("CR", "cr_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("CO", "co_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("MN", "mn_mgkg", scale=1.0, decimals=4),
        ),
        units_note=(
            "AU convertido exatamente de ppm para ppb (×1000); demais elementos em mg/kg (=ppm) apenas nas 4 amostras OES; "
            "valores 'Não detectado'/'Interferência' preservados como vazio (NaN); censurados <LD -> 0.5*LD."
        ),
        featured_for_ui=True,
    ),
    PresetSpec(
        preset_id="metalogenia_goias",
        label="Metalogenia Goiás · Solo & Sedimento (SGB)",
        description=(
            "Levantamento multielementar Metalogenia das Províncias Minerais do Brasil "
            "no norte de Goiás (1.352 sedimentos de corrente + 383 solos)."
        ),
        raw_relpath="raw/sgb_goias_metalogenia_solo_sed_au.csv",
        output_filename="metalogenia_goias_ready.csv",
        id_column="num_campo",
        project_column="projeto",
        matrix_column="classe",
        default_region="Metalogenia Goiás",
        region_map={},
        assays=(
            AssayColumnSpec("au_ppb", "au_ppb", scale=1.0, decimals=4),
            AssayColumnSpec("as_ppm", "as_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("w_ppm", "w_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("ag_ppm", "ag_mgkg", scale=1.0, decimals=6),
            AssayColumnSpec("te_ppm", "te_mgkg", scale=1.0, decimals=5),
            AssayColumnSpec("hg_ppm", "hg_mgkg", scale=1.0, decimals=5),
            AssayColumnSpec("cu_ppm", "cu_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("zn_ppm", "zn_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("pb_ppm", "pb_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("ba_ppm", "ba_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("ni_ppm", "ni_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("cr_ppm", "cr_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("co_ppm", "co_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("fe_pct", "fe_pct", scale=1.0, decimals=4),
            AssayColumnSpec("mn_ppm", "mn_mgkg", scale=1.0, decimals=4),
        ),
        units_note=(
            "au_ppb em ppb (ATENÇÃO: 100% censurado '<0.1' -> 0.05 ppb); fe_pct em %; demais em mg/kg (=ppm); "
            "censurados <LD -> 0.5*LD."
        ),
        featured_for_ui=False,
    ),
    PresetSpec(
        preset_id="ambiental_sedimento",
        label="Ambiental SUREG/GO · Sedimento (SGB)",
        description=(
            "Sedimentos de corrente multielementares (13 elementos completos) do "
            "Programa Geoquímica Ambiental SUREG/GO na região central/sul de Goiás."
        ),
        raw_relpath="raw/sgb_goias_ambiental_sedimento_multielem_au.csv",
        output_filename="ambiental_sedimento_ready.csv",
        id_column="AMOSTRA",
        project_column="PROJETO",
        matrix_column="CLASSE_AMO",
        default_region="Ambiental SUREG/GO",
        region_map={},
        assays=(
            # Na suíte ICP-MS SUREG/GO Ambiental, Au e Hg são reportados em ppb e Fe em % apesar de UNIDADE='ppm'
            AssayColumnSpec("AU", "au_ppb", scale=1.0, decimals=4),
            AssayColumnSpec("ARSENIO", "as_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("HG", "hg_ppb", scale=1.0, decimals=4),
            AssayColumnSpec("CU", "cu_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("ZN", "zn_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("PB", "pb_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("MO", "mo_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("BA", "ba_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("NI", "ni_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("CR", "cr_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("CO", "co_mgkg", scale=1.0, decimals=4),
            AssayColumnSpec("FE", "fe_pct", scale=1.0, decimals=4),
            AssayColumnSpec("MN", "mn_mgkg", scale=1.0, decimals=4),
        ),
        units_note=(
            "Coluna bruta UNIDADE='ppm' mas protocolo SUREG/GO reporta AU/HG em ppb, FE em % e demais em mg/kg (=ppm); "
            "zeros brutos (0,00) preservados sem imputação."
        ),
        featured_for_ui=False,
    ),
    PresetSpec(
        preset_id="noroeste_goias",
        label="Noroeste de Goiás · Sedimento (SGB)",
        description="Sedimentos de corrente do levantamento Noroeste de Goiás (Au e Ag por ICP água régia).",
        raw_relpath="raw/sgb_noroeste_goias_sedimento_au.csv",
        output_filename="noroeste_goias_ready.csv",
        id_column="AMOSTRA",
        project_column="PROJETO",
        matrix_column="CLASSE_AMO",
        default_region="Noroeste de Goiás",
        region_map={},
        assays=(
            AssayColumnSpec("AU", "au_ppb", scale=1.0, decimals=4),
            AssayColumnSpec("AG", "ag_mgkg", scale=0.001, decimals=6),
        ),
        units_note="AU em ppb; AG convertido exatamente de ppb para mg/kg (÷1000); censurados <LD -> 0.5*LD.",
        featured_for_ui=False,
    ),
)

_RAW_NON_GEOCHEM_COLS: frozenset[str] = frozenset(
    {
        "longitude",
        "latitude",
        "objectid",
        "amostra",
        "numero_cam",
        "projeto",
        "classe_amo",
        "tipo_amost",
        "tipo_solo",
        "horizonte_",
        "pluviosida",
        "grau_intem",
        "metodo",
        "abertura",
        "unidade",
        "consistenc",
        "data",
        "num_campo",
        "classe",
        "tipo",
        "leitura",
        "datum",
        "consistencia",
        "x",
        "y",
    }
)


@dataclass
class FileAuditResult:
    """Resultado estruturado da auditoria de um arquivo individual."""

    relative_path: str
    category: str  # markdown | raw_csv | reference_csv | reference_geojson | reference_json | processed_csv
    exists: bool
    size_bytes: int = 0
    size_mb: float = 0.0
    sha256: str = ""
    utf8_valid: bool = False
    has_utf8_bom: bool = False
    has_null_bytes: bool = False
    mojibake_count: int = 0
    line_endings: dict[str, int] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def in_bbox(lat: float, lon: float, bbox: tuple[float, float, float, float]) -> bool:
    """Verifica se `(lat, lon)` está dentro de `(lat_min, lat_max, lon_min, lon_max)`."""
    lat_min, lat_max, lon_min, lon_max = bbox
    return lat_min <= lat <= lat_max and lon_min <= lon <= lon_max


def parse_geochem_cell(raw: Any) -> tuple[float | None, str]:
    """Interpreta célula geoquímica PT-BR/EN ou censurada (`<LD -> 0.5*LD`).

    Retorna `(valor_float_ou_None, estado)` onde `estado` pertence a:
    `empty`, `missing_token`, `censored`, `numeric`, `unparsed`.
    """
    if raw is None:
        return None, "empty"
    if isinstance(raw, (int, float)):
        if math.isfinite(float(raw)):
            return float(raw), "numeric"
        return None, "empty"

    text = str(raw).strip()
    if not text:
        return None, "empty"
    if text.lower() in _MISSING_TOKENS:
        return None, "missing_token"

    m_cens = _CENSORED_RE.match(text)
    if m_cens:
        dl = float(m_cens.group(1).replace(",", "."))
        return 0.5 * dl, "censored"

    m_simple = _SIMPLE_COMMA_RE.match(text)
    if m_simple:
        return float(f"{m_simple.group(1)}.{m_simple.group(2)}"), "numeric"

    m_pt = _PTBR_THOUSANDS_RE.match(text)
    if m_pt:
        int_part = m_pt.group(1).replace(".", "")
        return float(f"{int_part}.{m_pt.group(2)}"), "numeric"

    try:
        val = float(text)
        return (val, "numeric") if math.isfinite(val) else (None, "unparsed")
    except ValueError:
        return None, "unparsed"


def is_formula_injection_risk(value: str) -> bool:
    """Detecta células textuais iniciadas por prefixos perigosos de planilha (`=`, `+`, `-`, `@`, `\\t`, `\\r`, `\\n`)."""
    if not value:
        return False
    if value[0] in _FORMULA_CONTROL_CHARS:
        return True
    stripped = value.lstrip()
    if not stripped:
        return False
    if stripped[0] in _FORMULA_PREFIXES and not _NUMERIC_STRICT_RE.match(stripped):
        return True
    return False


def sanitize_identifier(raw: str, fallback: str) -> str:
    """Remove espaços nas pontas e garante identificador seguro contra CSV injection."""
    clean = " ".join(str(raw or "").strip().split())
    if not clean:
        clean = fallback
    if is_formula_injection_risk(clean):
        body = clean.lstrip(_FORMULA_STRIP_CHARS)
        clean = f"ID_{body}" if body else fallback
    return clean


def sanitize_text_field(raw: str, fallback: str) -> str:
    """Normaliza campo textual mantendo acentuação UTF-8 e bloqueando prefixos de fórmula."""
    clean = " ".join(str(raw or "").strip().split())
    if not clean:
        clean = fallback
    if is_formula_injection_risk(clean):
        clean = clean.lstrip(_FORMULA_STRIP_CHARS).strip() or fallback
    return clean


def _normalize_matrix(raw: str) -> str:
    clean = sanitize_text_field(raw, "Não informada")
    lowered = clean.lower()
    if lowered == "sedimento de corrente":
        return "Sedimento de corrente"
    if lowered == "concentrado de bateia":
        return "Concentrado de bateia"
    if lowered == "solo":
        return "Solo"
    return clean


def _format_float(val: float, decimals: int) -> str:
    rounded = round(val, decimals)
    if rounded == 0.0:
        rounded = 0.0  # Evita "-0.0"
    formatted = f"{rounded:.{decimals}f}".rstrip("0").rstrip(".")
    if "." not in formatted:
        formatted = f"{formatted}.0"
    return formatted


def _collect_geojson_coords(node: Any, out: list[tuple[float, float]]) -> None:
    """Extrai recursivamente pares `(lat, lon)` de arrays GeoJSON `[lon, lat]`."""
    if isinstance(node, (list, tuple)):
        if len(node) >= 2 and isinstance(node[0], (int, float)) and isinstance(node[1], (int, float)):
            out.append((float(node[1]), float(node[0])))
        else:
            for child in node:
                _collect_geojson_coords(child, out)


def _audit_base_file(path: Path, relpath: str, category: str) -> tuple[FileAuditResult, str | None]:
    """Executa verificações comuns de existência, tamanho, SHA-256, UTF-8, BOM, NUL e mojibake."""
    res = FileAuditResult(relative_path=relpath, category=category, exists=path.exists())
    if not path.exists():
        res.errors.append(f"Arquivo ausente: {relpath}")
        return res, None

    raw = path.read_bytes()
    canonical_raw = raw.replace(b"\r\n", b"\n")
    res.size_bytes = len(canonical_raw)
    res.size_mb = round(len(canonical_raw) / (1024 * 1024), 4)
    res.sha256 = hashlib.sha256(canonical_raw).hexdigest()

    if len(raw) == 0:
        res.errors.append("Arquivo vazio (0 bytes).")
        return res, None
    if len(raw) >= MAX_FILE_BYTES:
        res.errors.append(
            f"Arquivo excede o limite de 25 MB do CI ({len(raw) / (1024 * 1024):.2f} MB)."
        )

    res.has_utf8_bom = raw.startswith(b"\xef\xbb\xbf")
    if res.has_utf8_bom:
        res.errors.append("Arquivo contém UTF-8 BOM (esperado UTF-8 sem BOM).")

    res.has_null_bytes = b"\x00" in raw
    if res.has_null_bytes:
        res.errors.append("Arquivo contém bytes nulos (\\x00).")

    try:
        text = raw.decode("utf-8")
        res.utf8_valid = True
    except UnicodeDecodeError as exc:
        res.utf8_valid = False
        res.errors.append(f"Falha ao decodificar como UTF-8 estrito: {exc}")
        return res, None

    crlf_count = raw.count(b"\r\n")
    lf_only_count = raw.count(b"\n") - crlf_count
    res.line_endings = {"crlf": crlf_count, "lf": lf_only_count}

    mojibake_matches = _MOJIBAKE_RE.findall(text)
    res.mojibake_count = len(mojibake_matches)
    if res.mojibake_count > 0:
        res.errors.append(f"Possível mojibake/encoding corrompido detectado ({res.mojibake_count} ocorrências).")

    return res, text


def audit_csv_file(
    path: Path,
    relpath: str,
    category: str,
    *,
    enforce_goias_bbox: bool,
    strict_processed_mode: bool = False,
) -> FileAuditResult:
    """Audita arquivo CSV (bruto, referência ou preset processado)."""
    res, text = _audit_base_file(path, relpath, category)
    if text is None:
        return res

    if strict_processed_mode and res.line_endings.get("crlf", 0) > 0:
        res.errors.append(f"Preset processado deve usar fim de linha LF; encontrados {res.line_endings['crlf']} CRLF.")

    lines = text.splitlines()
    if len(lines) < 2:
        res.errors.append("CSV possui menos de 2 linhas (cabeçalho + dados obrigatórios).")
        return res

    first_line = lines[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    if strict_processed_mode and delimiter != ",":
        res.errors.append(f"Preset processado deve usar vírgula como delimitador, encontrado {delimiter!r}.")

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    raw_header = next(reader, [])
    header = [h.strip() for h in raw_header]
    if not header or any(not h for h in header):
        res.errors.append("Cabeçalho CSV vazio ou com nomes de coluna em branco.")
        return res
    if len(set(header)) != len(header):
        dup_cols = [c for c, cnt in Counter(header).items() if cnt > 1]
        res.errors.append(f"Colunas duplicadas no cabeçalho: {dup_cols}")

    raw_rows = list(reader)
    ragged_lines = [idx for idx, row in enumerate(raw_rows, start=2) if len(row) != len(header)]
    if ragged_lines:
        res.errors.append(
            f"Detectadas {len(ragged_lines)} linhas desalinhadas/corrompidas (ex.: linhas {ragged_lines[:5]})."
        )
        res.metrics["ragged_row_count"] = len(ragged_lines)
        return res

    row_dicts = [dict(zip(header, row)) for row in raw_rows]
    row_count = len(row_dicts)
    if row_count == 0:
        res.errors.append("CSV não contém linhas de dados.")
        return res

    # Duplicatas exatas de linha
    exact_dup_count = row_count - len(set(tuple(r) for r in raw_rows))
    if exact_dup_count > 0:
        msg = f"Encontradas {exact_dup_count} linhas exatamente duplicadas."
        if strict_processed_mode:
            res.errors.append(msg)
        else:
            res.warnings.append(msg)

    # Coordenadas
    lat_col = next((c for c in header if c.lower() in {"latitude", "lat"}), None)
    lon_col = next((c for c in header if c.lower() in {"longitude", "lon"}), None)
    if not lat_col or not lon_col:
        res.errors.append(f"Colunas obrigatórias de latitude/longitude ausentes. Cabeçalho: {header}")
        return res

    lats: list[float] = []
    lons: list[float] = []
    invalid_coord_rows: list[int] = []
    out_brazil_rows: list[int] = []
    out_goias_rows: list[int] = []
    coord_keys: list[tuple[float, float]] = []

    for row_idx, row in enumerate(row_dicts, start=2):
        lat_val, lat_state = parse_geochem_cell(row.get(lat_col))
        lon_val, lon_state = parse_geochem_cell(row.get(lon_col))
        if (
            lat_val is None
            or lon_val is None
            or lat_state != "numeric"
            or lon_state != "numeric"
            or not (-90.0 <= lat_val <= 90.0)
            or not (-180.0 <= lon_val <= 180.0)
        ):
            invalid_coord_rows.append(row_idx)
            continue
        lats.append(lat_val)
        lons.append(lon_val)
        coord_keys.append((round(lat_val, 6), round(lon_val, 6)))
        if not in_bbox(lat_val, lon_val, BRAZIL_BBOX):
            out_brazil_rows.append(row_idx)
        if not in_bbox(lat_val, lon_val, GOIAS_BBOX):
            out_goias_rows.append(row_idx)

    if invalid_coord_rows:
        res.errors.append(
            f"Coordenadas inválidas/ausentes em {len(invalid_coord_rows)} linhas (ex.: {invalid_coord_rows[:5]})."
        )
    if out_brazil_rows:
        res.errors.append(
            f"{len(out_brazil_rows)} linhas fora da bounding box do Brasil (ex.: linhas {out_brazil_rows[:5]})."
        )
    if enforce_goias_bbox and out_goias_rows:
        res.errors.append(
            f"{len(out_goias_rows)} linhas fora da bounding box de Goiás (ex.: linhas {out_goias_rows[:5]})."
        )

    coord_counter = Counter(coord_keys)
    coord_dup_pairs = sum(1 for cnt in coord_counter.values() if cnt > 1)
    coord_dup_extra_rows = sum(cnt - 1 for cnt in coord_counter.values() if cnt > 1)
    if coord_dup_extra_rows > 0:
        res.warnings.append(
            f"Coordenadas repetidas (duplicatas de campo/estação): {coord_dup_extra_rows} linhas extras em "
            f"{coord_dup_pairs} pontos únicos."
        )

    # Identificadores, espaços e risco de CSV formula injection
    id_metrics: dict[str, dict[str, int]] = {}
    for id_col in ("sample_id", "OBJECTID", "AMOSTRA", "NUMERO_CAM", "num_campo"):
        if id_col not in header:
            continue
        raw_vals = [row[id_col] for row in row_dicts]
        trimmed = [v.strip() for v in raw_vals]
        empty_cnt = sum(1 for v in trimmed if not v)
        padded_cnt = sum(1 for raw_v, tr_v in zip(raw_vals, trimmed) if raw_v != tr_v)
        non_empty = [v for v in trimmed if v]
        dup_extra = len(non_empty) - len(set(non_empty))
        id_metrics[id_col] = {
            "unique": len(set(non_empty)),
            "empty": empty_cnt,
            "duplicate_extra_rows": dup_extra,
            "whitespace_padded": padded_cnt,
        }
        is_primary = id_col in {"sample_id", "OBJECTID", "AMOSTRA", "num_campo"}
        if is_primary and (empty_cnt > 0 or dup_extra > 0):
            res.errors.append(
                f"Coluna identificadora primária '{id_col}' inválida: empty={empty_cnt}, duplicates={dup_extra}."
            )
        elif not is_primary and dup_extra > 0:
            res.warnings.append(f"Coluna secundária '{id_col}' possui {dup_extra} códigos repetidos entre amostras.")
        if strict_processed_mode and padded_cnt > 0:
            res.errors.append(f"Coluna '{id_col}' possui {padded_cnt} valores com espaços nas extremidades.")

    whitespace_only_cells = sum(1 for row in row_dicts for val in row.values() if val and not val.strip())
    formula_risk_cells = [
        (row_idx, col, row[col])
        for row_idx, row in enumerate(row_dicts, start=2)
        for col in header
        if is_formula_injection_risk(row[col])
    ]
    if formula_risk_cells:
        msg = f"Risco de CSV formula injection em {len(formula_risk_cells)} células (ex.: {formula_risk_cells[:3]})."
        if strict_processed_mode:
            res.errors.append(msg)
        else:
            res.warnings.append(msg)

    if whitespace_only_cells > 0:
        if strict_processed_mode:
            res.errors.append(f"Preset processado contém {whitespace_only_cells} células apenas com espaços.")
        else:
            res.warnings.append(
                f"CSV bruto contém {whitespace_only_cells} células preenchidas com espaço (' ') em vez de vazio."
            )

    # Auditoria geoquímica (raw ou processed)
    geochem_summary: dict[str, dict[str, Any]] = {}
    if category == "raw_csv":
        chem_cols = [c for c in header if c.lower() not in _RAW_NON_GEOCHEM_COLS]
    elif category == "processed_csv":
        chem_cols = [c for c in header if c not in REQUIRED_PRESET_BASE_COLS]
    else:
        chem_cols = []

    if strict_processed_mode:
        missing_base = [c for c in REQUIRED_PRESET_BASE_COLS if c not in header]
        if missing_base:
            res.errors.append(f"Colunas base obrigatórias ausentes no preset: {missing_base}")
        if not chem_cols:
            res.errors.append("Preset processado não possui colunas geoquímicas.")

    for col in chem_cols:
        non_empty = 0
        censored = 0
        zeros = 0
        negatives = 0
        missing_tokens = 0
        unparsed_samples: list[str] = []
        numeric_vals: list[float] = []

        for row in row_dicts:
            raw_cell = row[col]
            val, state = parse_geochem_cell(raw_cell)
            if state == "empty":
                continue
            if state == "missing_token":
                missing_tokens += 1
                if strict_processed_mode:
                    unparsed_samples.append(raw_cell)
                continue
            if state == "unparsed":
                unparsed_samples.append(raw_cell)
                continue
            assert val is not None
            non_empty += 1
            if state == "censored":
                censored += 1
                if strict_processed_mode:
                    unparsed_samples.append(raw_cell)
            if strict_processed_mode and "," in raw_cell:
                unparsed_samples.append(raw_cell)
            if val == 0.0:
                zeros += 1
            if val < 0.0:
                negatives += 1
            numeric_vals.append(val)

        if strict_processed_mode and unparsed_samples:
            res.errors.append(
                f"Coluna '{col}' no preset possui valores não normalizados/não numéricos "
                f"({len(unparsed_samples)}x, ex.: {unparsed_samples[:3]})."
            )
        elif unparsed_samples:
            res.warnings.append(
                f"Coluna '{col}' possui {len(unparsed_samples)} valores não numéricos (ex.: {unparsed_samples[:3]})."
            )

        geochem_summary[col] = {
            "non_empty": non_empty,
            "empty": row_count - non_empty,
            "censored": censored,
            "zero": zeros,
            "negative": negatives,
            "missing_token": missing_tokens,
            "min": round(min(numeric_vals), 6) if numeric_vals else None,
            "median": round(statistics.median(numeric_vals), 6) if numeric_vals else None,
            "max": round(max(numeric_vals), 6) if numeric_vals else None,
        }

    # Alertas científicos específicos de domínio (raw e reference CSVs)
    if category == "raw_csv":
        populated_elems = [k for k, v in geochem_summary.items() if v["non_empty"] > 0]
        if relpath.endswith("sgb_goias_metalogenia_solo_sed_au.csv"):
            au_stats = geochem_summary.get("au_ppb", {})
            if au_stats.get("non_empty", 0) > 0 and au_stats.get("censored") == au_stats.get("non_empty"):
                res.warnings.append(
                    "100% das amostras de au_ppb estão censuradas ('<0.1'); não usar au_ppb como rótulo de ouro."
                )
        if relpath.endswith("sgb_goias_bambui_pontalina_bateia_au.csv"):
            mg_count = sum(1 for r in row_dicts if "MG" in r.get("PROJETO", "").upper())
            if mg_count > 0:
                res.warnings.append(
                    f"Dataset inclui {mg_count}/{row_count} amostras de projeto fronteiriço de MG "
                    "(Geoquímica do Bambuí - Etapa II - MG), embora todas caiam na bbox retangular de Goiás."
                )
            high_dl = sum(1 for r in row_dicts if r.get("AU", "").strip() in {"<10,00", "<10.00"})
            if high_dl > 0:
                res.warnings.append(
                    f"{high_dl} amostras OES semiquantitativas têm AU='<10,00' ppm (LD 200x maior que AA '<0,05' ppm)."
                )
        if relpath.endswith("sgb_goias_ambiental_sedimento_multielem_au.csv"):
            res.warnings.append(
                "Coluna UNIDADE indica 'ppm', mas FE está em % (0.39–12.56) e AU/HG estão em ppb "
                "(AU: 0–151.1, com 19 zeros; HG: 0–167.0, com 37 zeros)."
            )
        if relpath.endswith("sgb_goias_folha_ipora_oeste_solo_au.csv"):
            in_sheet = sum(1 for lat, lon in zip(lats, lons) if in_bbox(lat, lon, FOLHA_IPORA_BBOX))
            res.warnings.append(
                f"Apenas {in_sheet}/{row_count} amostras caem estritamente na Folha SE.22-V-B (-17..-16, -52.5..-51.0); "
                f"apenas {len(populated_elems)} elementos populados ({', '.join(populated_elems)}) em ppb."
            )
        if relpath.endswith("sgb_noroeste_goias_sedimento_au.csv"):
            res.warnings.append(
                f"Apenas {len(populated_elems)} elementos populados ({', '.join(populated_elems)}) em ppb."
            )

    if relpath.endswith("sgb_ocorrencias_minerais_go_mt_mg_pa.csv"):
        uf_counts = dict(Counter(r.get("UF", "").strip() for r in row_dicts))
        if "AP" in uf_counts:
            res.warnings.append(
                f"Arquivo nomeado 'go_mt_mg_pa' também contém {uf_counts['AP']} ocorrências do Amapá (AP)."
            )
        res.metrics["uf_counts"] = uf_counts
        res.metrics["gold_count"] = sum(1 for r in row_dicts if r.get("is_gold", "").strip() == "1")
        res.metrics["gold_companion_count"] = sum(
            1 for r in row_dicts if r.get("is_gold_companion", "").strip() == "1"
        )

    res.metrics.update(
        {
            "delimiter": delimiter,
            "row_count": row_count,
            "column_count": len(header),
            "columns": header,
            "ragged_row_count": 0,
            "exact_duplicate_rows": exact_dup_count,
            "invalid_coord_rows": len(invalid_coord_rows),
            "out_of_brazil_rows": len(out_brazil_rows),
            "out_of_goias_rows": len(out_goias_rows),
            "coordinate_duplicate_pairs": coord_dup_pairs,
            "coordinate_duplicate_extra_rows": coord_dup_extra_rows,
            "whitespace_only_cells": whitespace_only_cells,
            "formula_risk_cells": len(formula_risk_cells),
            "bbox": {
                "lat_min": round(min(lats), 6) if lats else None,
                "lat_max": round(max(lats), 6) if lats else None,
                "lon_min": round(min(lons), 6) if lons else None,
                "lon_max": round(max(lons), 6) if lons else None,
            },
            "identifiers": id_metrics,
        }
    )
    if geochem_summary:
        res.metrics["populated_geochem_columns"] = [k for k, v in geochem_summary.items() if v["non_empty"] > 0]
        res.metrics["empty_geochem_columns"] = [k for k, v in geochem_summary.items() if v["non_empty"] == 0]
        res.metrics["geochem_summary"] = geochem_summary

    return res


def audit_json_reference_file(path: Path, relpath: str) -> FileAuditResult:
    """Audita mapas de referência JSON / GeoJSON quanto a sintaxe, estrutura e bounds Brasil."""
    category = "reference_geojson" if path.suffix.lower() == ".geojson" else "reference_json"
    res, text = _audit_base_file(path, relpath, category)
    if text is None:
        return res

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        res.errors.append(f"JSON inválido: {exc}")
        return res

    if not data:
        res.errors.append("Estrutura JSON vazia.")
        return res

    pts: list[tuple[float, float]] = []

    if category == "reference_geojson":
        if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
            res.errors.append("GeoJSON deve ser um objeto 'FeatureCollection'.")
            return res
        features = data.get("features")
        if not isinstance(features, list) or len(features) == 0:
            res.errors.append("GeoJSON sem features.")
            return res

        geom_types: Counter[str] = Counter()
        empty_geoms = 0
        for feat in features:
            geom = feat.get("geometry") if isinstance(feat, dict) else None
            if not isinstance(geom, dict) or not geom.get("type"):
                empty_geoms += 1
                continue
            geom_types[str(geom["type"])] += 1
            fpts: list[tuple[float, float]] = []
            _collect_geojson_coords(geom.get("coordinates"), fpts)
            if not fpts:
                empty_geoms += 1
            pts.extend(fpts)

        if empty_geoms > 0:
            res.errors.append(f"GeoJSON contém {empty_geoms} features com geometria nula ou vazia.")
        res.metrics["feature_count"] = len(features)
        res.metrics["geometry_types"] = dict(geom_types)

    elif isinstance(data, list):
        first = data[0]
        if not isinstance(first, dict):
            res.errors.append("Lista JSON de referência não contém objetos.")
            return res

        if "paths" in first:
            empty_geoms = 0
            fids: list[str] = []
            for rec in data:
                fids.append(str(rec.get("fid", "")).strip())
                rpts: list[tuple[float, float]] = []
                _collect_geojson_coords(rec.get("paths"), rpts)
                if not rpts:
                    empty_geoms += 1
                pts.extend(rpts)
            if empty_geoms > 0:
                res.errors.append(f"JSON de estruturas possui {empty_geoms} registros sem 'paths'.")
            res.metrics["record_count"] = len(data)
            res.metrics["unique_fid_count"] = len(set(f for f in fids if f))
            res.metrics["geometry_field"] = "paths"

        elif "ring" in first:
            empty_geoms = 0
            unclosed_rings = 0
            uf_counts: Counter[str] = Counter()
            oids: list[str] = []
            for rec in data:
                uf_counts[str(rec.get("uf", "")).strip()] += 1
                oids.append(str(rec.get("oid", "")).strip())
                ring = rec.get("ring")
                if not isinstance(ring, list) or len(ring) < 3:
                    empty_geoms += 1
                    continue
                if ring[0] != ring[-1]:
                    unclosed_rings += 1
                _collect_geojson_coords(ring, pts)
            if empty_geoms > 0:
                res.errors.append(f"JSON de litologia possui {empty_geoms} registros com 'ring' vazio/inválido.")
            if unclosed_rings > 0:
                res.warnings.append(f"JSON de litologia possui {unclosed_rings} anéis não fechados.")
            res.metrics["record_count"] = len(data)
            res.metrics["unique_oid_count"] = len(set(o for o in oids if o))
            res.metrics["uf_counts"] = dict(uf_counts)
            res.metrics["geometry_field"] = "ring"
        else:
            res.metrics["record_count"] = len(data)

    elif isinstance(data, dict):
        res.metrics["keys"] = list(data.keys())
        bbox_obj = data.get("bbox_wgs84")
        if isinstance(bbox_obj, dict):
            try:
                lat_min = float(bbox_obj["lat_min"])
                lat_max = float(bbox_obj["lat_max"])
                lon_min = float(bbox_obj["lon_min"])
                lon_max = float(bbox_obj["lon_max"])
            except (KeyError, TypeError, ValueError) as exc:
                res.errors.append(f"bbox_wgs84 inválida: {exc}")
                return res
            if not (lat_min < lat_max and lon_min < lon_max):
                res.errors.append(f"bbox_wgs84 invertida: {bbox_obj}")
            pts.extend([(lat_min, lon_min), (lat_max, lon_max)])
            if not (in_bbox(lat_min, lon_min, GOIAS_BBOX) and in_bbox(lat_max, lon_max, GOIAS_BBOX)):
                res.errors.append(f"bbox_wgs84 fora de Goiás: {bbox_obj}")
        unidades = data.get("unidades_metalogeneticas_chave")
        if isinstance(unidades, list):
            res.metrics["unidades_metalogeneticas_count"] = len(unidades)

    if pts:
        lats = [p[0] for p in pts]
        lons = [p[1] for p in pts]
        out_br = sum(1 for lat, lon in pts if not in_bbox(lat, lon, BRAZIL_BBOX))
        if out_br > 0:
            res.errors.append(f"{out_br}/{len(pts)} vértices fora da bounding box do Brasil.")
        res.metrics["vertex_count"] = len(pts)
        res.metrics["out_of_brazil_vertices"] = out_br
        res.metrics["bbox"] = {
            "lat_min": round(min(lats), 6),
            "lat_max": round(max(lats), 6),
            "lon_min": round(min(lons), 6),
            "lon_max": round(max(lons), 6),
        }

    return res


def audit_markdown_file(path: Path, relpath: str) -> FileAuditResult:
    """Audita README.md do catálogo SGB."""
    res, text = _audit_base_file(path, relpath, "markdown")
    if text is None:
        return res
    lines = text.splitlines()
    res.metrics["line_count"] = len(lines)
    res.metrics["char_count"] = len(text)
    if not any(line.strip().startswith("#") for line in lines):
        res.warnings.append("README.md sem título Markdown (#).")
    return res


def audit_catalog(data_dir: Path) -> list[FileAuditResult]:
    """Executa auditoria completa sobre todos os 12 arquivos esperados em `data/goias_sgb/`."""
    results: list[FileAuditResult] = []
    for relpath in EXPECTED_CATALOG_FILES:
        full_path = data_dir / relpath
        if relpath == "README.md":
            results.append(audit_markdown_file(full_path, relpath))
        elif relpath in RAW_SURVEY_FILES:
            results.append(audit_csv_file(full_path, relpath, "raw_csv", enforce_goias_bbox=True))
        elif relpath.endswith(".csv"):
            results.append(audit_csv_file(full_path, relpath, "reference_csv", enforce_goias_bbox=False))
        else:
            results.append(audit_json_reference_file(full_path, relpath))
    return results


def _resolve_region(spec: PresetSpec, project_value: str) -> str:
    if spec.default_region is not None:
        return spec.default_region
    if project_value in spec.region_map:
        return spec.region_map[project_value]
    return sanitize_text_field(project_value, spec.preset_id)[:26]


def generate_preset_csv(data_dir: Path, spec: PresetSpec) -> dict[str, Any]:
    """Gera um CSV limpo e validado em `data/goias_sgb/processed/` a partir de um raw CSV SGB."""
    raw_path = data_dir / spec.raw_relpath
    out_dir = data_dir / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / spec.output_filename

    text = raw_path.read_text(encoding="utf-8")
    reader = csv.DictReader(io.StringIO(text))
    raw_rows = list(reader)

    headers = list(REQUIRED_PRESET_BASE_COLS) + [a.out_col for a in spec.assays]
    cleaned_rows: list[list[str]] = []
    seen_ids: set[str] = set()
    dropped_invalid_coords = 0
    dropped_out_of_goias = 0
    censored_counts: Counter[str] = Counter()
    populated_counts: Counter[str] = Counter()
    lats: list[float] = []
    lons: list[float] = []
    regions_seen: Counter[str] = Counter()
    matrices_seen: Counter[str] = Counter()

    for idx, row in enumerate(raw_rows, start=1):
        lat_val, lat_state = parse_geochem_cell(row.get("latitude"))
        lon_val, lon_state = parse_geochem_cell(row.get("longitude"))
        if lat_val is None or lon_val is None or lat_state != "numeric" or lon_state != "numeric":
            dropped_invalid_coords += 1
            continue
        if not in_bbox(lat_val, lon_val, GOIAS_BBOX):
            dropped_out_of_goias += 1
            continue

        base_id = sanitize_identifier(row.get(spec.id_column, ""), f"{spec.preset_id.upper()}-{idx:04d}")
        sample_id = base_id
        suffix = 2
        while sample_id in seen_ids:
            sample_id = f"{base_id}_{suffix}"
            suffix += 1
        seen_ids.add(sample_id)

        project_clean = sanitize_text_field(row.get(spec.project_column, ""), spec.label)
        region_clean = _resolve_region(spec, project_clean)
        matrix_clean = _normalize_matrix(row.get(spec.matrix_column, ""))

        lat_rounded = round(lat_val, 6)
        lon_rounded = round(lon_val, 6)
        lats.append(lat_rounded)
        lons.append(lon_rounded)
        regions_seen[region_clean] += 1
        matrices_seen[matrix_clean] += 1

        record = [
            sample_id,
            region_clean,
            matrix_clean,
            project_clean,
            f"{lat_rounded:.6f}",
            f"{lon_rounded:.6f}",
        ]

        for assay in spec.assays:
            raw_cell = row.get(assay.raw_col, "")
            val, state = parse_geochem_cell(raw_cell)
            if val is None or state not in {"numeric", "censored"}:
                record.append("")
                continue
            if state == "censored":
                censored_counts[assay.out_col] += 1
            scaled = val * assay.scale
            populated_counts[assay.out_col] += 1
            record.append(_format_float(scaled, assay.decimals))

        cleaned_rows.append(record)

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=",", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers)
    writer.writerows(cleaned_rows)
    out_bytes = buf.getvalue().encode("utf-8")
    out_path.write_bytes(out_bytes)

    return {
        "preset_id": spec.preset_id,
        "label": spec.label,
        "description": spec.description,
        "featured_for_ui": spec.featured_for_ui,
        "file": f"processed/{spec.output_filename}",
        "filename": spec.output_filename,
        "source_raw_file": spec.raw_relpath,
        "row_count": len(cleaned_rows),
        "source_row_count": len(raw_rows),
        "dropped_invalid_coords": dropped_invalid_coords,
        "dropped_out_of_goias": dropped_out_of_goias,
        "size_bytes": len(out_bytes),
        "sha256": hashlib.sha256(out_bytes).hexdigest(),
        "columns": headers,
        "assay_columns": [a.out_col for a in spec.assays],
        "assay_populated_counts": {a.out_col: populated_counts[a.out_col] for a in spec.assays},
        "assay_censored_counts": {a.out_col: censored_counts[a.out_col] for a in spec.assays},
        "units_note": spec.units_note,
        "regions": dict(regions_seen),
        "matrices": dict(matrices_seen),
        "bbox": {
            "lat_min": min(lats) if lats else None,
            "lat_max": max(lats) if lats else None,
            "lon_min": min(lons) if lons else None,
            "lon_max": max(lons) if lons else None,
        },
    }


def audit_processed_presets(data_dir: Path) -> tuple[list[FileAuditResult], list[str]]:
    """Audita todos os arquivos em `data/goias_sgb/processed/` contra contratos rígidos."""
    processed_dir = data_dir / "processed"
    results: list[FileAuditResult] = []
    contract_errors: list[str] = []

    if not processed_dir.exists():
        return results, ["Diretório data/goias_sgb/processed/ não encontrado. Execute com --generate."]

    manifest_path = processed_dir / "presets_manifest.json"
    manifest_data: dict[str, Any] | None = None
    manifest_by_filename: dict[str, dict[str, Any]] = {}

    if not manifest_path.exists():
        contract_errors.append("Arquivo processed/presets_manifest.json ausente.")
    else:
        m_res, m_text = _audit_base_file(manifest_path, "processed/presets_manifest.json", "processed_json")
        if m_text is not None:
            try:
                manifest_data = json.loads(m_text)
                presets_list = manifest_data.get("presets") if isinstance(manifest_data, dict) else None
                if not isinstance(presets_list, list) or len(presets_list) != len(PRESET_SPECS):
                    m_res.errors.append(
                        f"presets_manifest.json deve listar {len(PRESET_SPECS)} presets válidos."
                    )
                else:
                    for item in presets_list:
                        manifest_by_filename[str(item.get("filename", ""))] = item
            except json.JSONDecodeError as exc:
                m_res.errors.append(f"presets_manifest.json inválido: {exc}")
        results.append(m_res)
        contract_errors.extend(m_res.errors)

    audit_json_path = processed_dir / "sgb_catalog_audit.json"
    if not audit_json_path.exists():
        contract_errors.append("Arquivo processed/sgb_catalog_audit.json ausente.")
    else:
        a_res, a_text = _audit_base_file(audit_json_path, "processed/sgb_catalog_audit.json", "processed_json")
        if a_text is not None:
            try:
                audit_obj = json.loads(a_text)
                if not isinstance(audit_obj, dict) or audit_obj.get("status") != "ok":
                    a_res.errors.append("sgb_catalog_audit.json não possui status='ok'.")
                if audit_obj.get("catalog_file_count") != len(EXPECTED_CATALOG_FILES):
                    a_res.errors.append(
                        f"sgb_catalog_audit.json esperava {len(EXPECTED_CATALOG_FILES)} arquivos auditados."
                    )
            except json.JSONDecodeError as exc:
                a_res.errors.append(f"sgb_catalog_audit.json inválido: {exc}")
        results.append(a_res)
        contract_errors.extend(a_res.errors)

    for spec in PRESET_SPECS:
        relpath = f"processed/{spec.output_filename}"
        full_path = processed_dir / spec.output_filename
        p_res = audit_csv_file(
            full_path,
            relpath,
            "processed_csv",
            enforce_goias_bbox=True,
            strict_processed_mode=True,
        )
        m_entry = manifest_by_filename.get(spec.output_filename)
        if m_entry is not None and p_res.exists:
            if m_entry.get("sha256") != p_res.sha256:
                p_res.errors.append(
                    f"SHA-256 de {relpath} diverge do presets_manifest.json (reexecute --generate)."
                )
            if m_entry.get("row_count") != p_res.metrics.get("row_count"):
                p_res.errors.append(
                    f"Contagem de linhas de {relpath} diverge do presets_manifest.json."
                )
        elif p_res.exists:
            p_res.errors.append(
                f"Preset '{spec.output_filename}' ausente em presets_manifest.json."
            )
        results.append(p_res)
        contract_errors.extend(p_res.errors)

    return results, contract_errors


def build_audit_payload(
    catalog_results: list[FileAuditResult],
    processed_results: list[FileAuditResult],
) -> dict[str, Any]:
    """Monta documento JSON determinístico de auditoria do catálogo SGB."""
    all_errors = [
        {"file": r.relative_path, "error": err}
        for r in (*catalog_results, *processed_results)
        for err in r.errors
    ]
    all_warnings = [
        {"file": r.relative_path, "warning": warn}
        for r in (*catalog_results, *processed_results)
        for warn in r.warnings
    ]
    total_raw_rows = sum(
        int(r.metrics.get("row_count", 0)) for r in catalog_results if r.category == "raw_csv"
    )
    total_processed_rows = sum(
        int(r.metrics.get("row_count", 0)) for r in processed_results if r.category == "processed_csv"
    )

    return {
        "schema_version": "1.0.0",
        "status": "ok" if not all_errors else "failed",
        "ci_max_file_bytes": MAX_FILE_BYTES,
        "bounds": {
            "brazil_wgs84": {
                "lat_min": BRAZIL_BBOX[0],
                "lat_max": BRAZIL_BBOX[1],
                "lon_min": BRAZIL_BBOX[2],
                "lon_max": BRAZIL_BBOX[3],
            },
            "goias_wgs84": {
                "lat_min": GOIAS_BBOX[0],
                "lat_max": GOIAS_BBOX[1],
                "lon_min": GOIAS_BBOX[2],
                "lon_max": GOIAS_BBOX[3],
            },
        },
        "catalog_file_count": len(catalog_results),
        "processed_preset_count": sum(1 for r in processed_results if r.category == "processed_csv"),
        "total_raw_samples": total_raw_rows,
        "total_processed_samples": total_processed_rows,
        "error_count": len(all_errors),
        "warning_count": len(all_warnings),
        "errors": all_errors,
        "warnings": all_warnings,
        "catalog_files": [asdict(r) for r in catalog_results],
        "processed_files": [asdict(r) for r in processed_results],
    }


def run_generate(data_dir: Path) -> tuple[dict[str, Any], int]:
    """Audita o catálogo bruto, gera os presets limpos, manifest e relatório de auditoria."""
    catalog_results = audit_catalog(data_dir)
    catalog_errors = [err for r in catalog_results for err in r.errors]
    if catalog_errors:
        payload = build_audit_payload(catalog_results, [])
        return payload, 1

    manifest_entries = [generate_preset_csv(data_dir, spec) for spec in PRESET_SPECS]
    processed_dir = data_dir / "processed"

    manifest_payload = {
        "schema_version": "1.0.0",
        "description": "Presets SGB/CPRM de Goiás validados para ingestão direta no motor MAPDA e na UI MVP.",
        "preset_count": len(manifest_entries),
        "featured_preset_ids": [p["preset_id"] for p in manifest_entries if p["featured_for_ui"]],
        "presets": manifest_entries,
    }
    manifest_bytes = (json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    (processed_dir / "presets_manifest.json").write_bytes(manifest_bytes)

    # Audita os 5 CSVs recém-gerados antes de persistir sgb_catalog_audit.json
    processed_csv_results = [
        audit_csv_file(
            processed_dir / spec.output_filename,
            f"processed/{spec.output_filename}",
            "processed_csv",
            enforce_goias_bbox=True,
            strict_processed_mode=True,
        )
        for spec in PRESET_SPECS
    ]
    audit_payload = build_audit_payload(catalog_results, processed_csv_results)
    audit_bytes = (json.dumps(audit_payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    (processed_dir / "sgb_catalog_audit.json").write_bytes(audit_bytes)

    # Verificação final ponta a ponta (incluindo SHA-256 contra manifest e audit JSON)
    _, check_errors = audit_processed_presets(data_dir)
    exit_code = 0 if (audit_payload["error_count"] == 0 and not check_errors) else 1
    return audit_payload, exit_code


def run_check(data_dir: Path) -> tuple[dict[str, Any], int]:
    """Valida catálogo completo (12 arquivos) + presets processados + manifest + audit JSON."""
    catalog_results = audit_catalog(data_dir)
    processed_results, contract_errors = audit_processed_presets(data_dir)
    payload = build_audit_payload(catalog_results, processed_results)
    if contract_errors:
        for err in contract_errors:
            if not any(e["error"] == err for e in payload["errors"]):
                payload["errors"].append({"file": "processed/", "error": err})
        payload["error_count"] = len(payload["errors"])
        payload["status"] = "failed"
    return payload, (0 if payload["error_count"] == 0 else 1)


def run_audit_only(data_dir: Path) -> tuple[dict[str, Any], int]:
    """Audita os 12 arquivos do catálogo SGB (e reporta presets se já existirem)."""
    catalog_results = audit_catalog(data_dir)
    processed_dir = data_dir / "processed"
    processed_results: list[FileAuditResult] = []
    if processed_dir.exists():
        for spec in PRESET_SPECS:
            p = processed_dir / spec.output_filename
            if p.exists():
                processed_results.append(
                    audit_csv_file(
                        p,
                        f"processed/{spec.output_filename}",
                        "processed_csv",
                        enforce_goias_bbox=True,
                        strict_processed_mode=True,
                    )
                )
    payload = build_audit_payload(catalog_results, processed_results)
    return payload, (0 if payload["error_count"] == 0 else 1)


def format_text_report(payload: dict[str, Any]) -> str:
    """Formata resumo legível da auditoria para terminal/CI."""
    lines = [
        "=== OrenAI — Auditoria do Catálogo SGB/CPRM (data/goias_sgb) ===",
        f"Status: {payload['status'].upper()} | Arquivos catálogo: {payload['catalog_file_count']}/12 "
        f"| Presets processados: {payload['processed_preset_count']}/{len(PRESET_SPECS)}",
        f"Amostras brutas (GO): {payload['total_raw_samples']} | Amostras presets: {payload['total_processed_samples']} "
        f"| Erros: {payload['error_count']} | Alertas: {payload['warning_count']}",
        "",
        "-- Catálogo SGB (12 arquivos) --",
    ]
    for item in payload["catalog_files"]:
        mark = "OK" if not item["errors"] else "FAIL"
        m = item["metrics"]
        detail = ""
        if "row_count" in m:
            detail = f"rows={m['row_count']} cols={m['column_count']} out_br={m['out_of_brazil_rows']} out_go={m['out_of_goias_rows']}"
        elif "feature_count" in m:
            detail = f"features={m['feature_count']} vertices={m.get('vertex_count', 0)}"
        elif "record_count" in m:
            detail = f"records={m['record_count']} vertices={m.get('vertex_count', 0)}"
        elif "line_count" in m:
            detail = f"lines={m['line_count']}"
        else:
            detail = f"keys={len(m.get('keys', []))}"
        lines.append(f"  [{mark}] {item['relative_path']} ({item['size_mb']:.3f} MB) | {detail}")

    if payload["processed_files"]:
        lines.append("")
        lines.append("-- Presets Processados --")
        for item in payload["processed_files"]:
            mark = "OK" if not item["errors"] else "FAIL"
            m = item["metrics"]
            detail = (
                f"rows={m['row_count']} cols={m['column_count']}"
                if "row_count" in m
                else f"bytes={item['size_bytes']}"
            )
            lines.append(f"  [{mark}] {item['relative_path']} ({item['size_mb']:.3f} MB) | {detail}")

    if payload["warnings"]:
        lines.append("")
        lines.append("-- Alertas de Qualidade de Dados --")
        for w in payload["warnings"]:
            lines.append(f"  [WARN] {w['file']}: {w['warning']}")

    if payload["errors"]:
        lines.append("")
        lines.append("-- Erros Críticos --")
        for e in payload["errors"]:
            lines.append(f"  [ERR]  {e['file']}: {e['error']}")

    return "\n".join(lines)


def default_data_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "goias_sgb"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audita os 12 datasets SGB/CPRM em data/goias_sgb/ e gera presets validados."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--generate",
        action="store_true",
        help="Audita o catálogo e gera/atualiza presets limpos, manifest e sgb_catalog_audit.json.",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Valida raw + reference_maps + processed e retorna código 1 em caso de violação.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=default_data_dir(),
        help="Caminho alternativo para o diretório data/goias_sgb (padrão: repositório atual).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime o relatório completo em JSON no stdout.",
    )
    args = parser.parse_args(argv)

    if args.generate:
        payload, code = run_generate(args.data_dir)
    elif args.check:
        payload, code = run_check(args.data_dir)
    else:
        payload, code = run_audit_only(args.data_dir)

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(format_text_report(payload))
    return code


if __name__ == "__main__":
    sys.exit(main())
