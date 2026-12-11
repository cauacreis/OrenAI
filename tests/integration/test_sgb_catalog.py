"""Testes de integração da TASK-A2: auditoria dos 12 datasets SGB + presets validados."""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import math
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.db import configure_database, dispose_database
from backend.main import create_app
from backend.security import rate_limiter
from mapda.parsers import parse_nda_csv

REPO_ROOT = Path(__file__).resolve().parents[2]
SGB_DATA_DIR = REPO_ROOT / "data" / "goias_sgb"
PROCESSED_DIR = SGB_DATA_DIR / "processed"
VALIDATOR_SCRIPT = REPO_ROOT / "scripts" / "validate_sgb_catalog.py"

DEV_HEADERS_CRIXAS = {"X-API-Key": "orenai-dev-crixas-key"}

EXPECTED_12_FILES = (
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

EXPECTED_PRESETS = {
    "ipora_oeste_ready.csv": 112,
    "pontalina_bateia_ready.csv": 282,
    "metalogenia_goias_ready.csv": 1735,
    "ambiental_sedimento_ready.csv": 99,
    "noroeste_goias_ready.csv": 48,
}

MAX_FILE_BYTES = 25 * 1024 * 1024
GOIAS_LAT_RANGE = (-19.6, -12.3)
GOIAS_LON_RANGE = (-53.3, -45.8)


def _load_validator_module() -> Any:
    spec = importlib.util.spec_from_file_location("validate_sgb_catalog", VALIDATOR_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Client FastAPI isolado em SQLite temporário para testes ponta a ponta."""
    db_file = tmp_path / "orenai_sgb_integration.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ORENAI_AUTH_REQUIRED", "true")
    monkeypatch.setenv("ORENAI_RATE_LIMIT_PER_MIN", "120")
    monkeypatch.delenv("ORENAI_API_KEYS_JSON", raising=False)
    rate_limiter.reset()
    dispose_database()
    configure_database(db_url)
    app = create_app()
    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        dispose_database()
        rate_limiter.reset()


def test_all_12_sgb_catalog_files_audited_cleanly() -> None:
    validator = _load_validator_module()
    results = validator.audit_catalog(SGB_DATA_DIR)

    assert len(results) == 12
    audited_relpaths = tuple(r.relative_path for r in results)
    assert audited_relpaths == EXPECTED_12_FILES

    for res in results:
        assert res.exists is True, f"Arquivo ausente: {res.relative_path}"
        assert 0 < res.size_bytes < MAX_FILE_BYTES, f"Tamanho inválido: {res.relative_path}"
        assert res.utf8_valid is True, f"UTF-8 inválido: {res.relative_path}"
        assert res.has_utf8_bom is False, f"BOM inesperado: {res.relative_path}"
        assert res.has_null_bytes is False, f"Byte nulo: {res.relative_path}"
        assert res.mojibake_count == 0, f"Mojibake detectado: {res.relative_path}"
        assert res.errors == [], f"Erros críticos em {res.relative_path}: {res.errors}"

    # Verifica totais reais das 5 pesquisas brutas de Goiás e das ocorrências minerais
    by_path = {r.relative_path: r for r in results}
    total_raw = sum(by_path[p].metrics["row_count"] for p in EXPECTED_12_FILES if p.startswith("raw/"))
    assert total_raw == 2276
    assert by_path["reference_maps/sgb_ocorrencias_minerais_go_mt_mg_pa.csv"].metrics["row_count"] == 13235
    assert by_path["reference_maps/sgb_distritos_auriferos_br.geojson"].metrics["feature_count"] == 94
    assert by_path["reference_maps/sgb_provincias_auriferas_br.geojson"].metrics["feature_count"] == 20
    assert by_path["reference_maps/sgb_estruturas_falhas_regioes.json"].metrics["record_count"] == 4001
    assert by_path["reference_maps/sgb_litologia_estados_regioes.json"].metrics["record_count"] == 7183


def test_processed_presets_and_manifests_meet_strict_contracts() -> None:
    validator = _load_validator_module()
    manifest_path = PROCESSED_DIR / "presets_manifest.json"
    audit_path = PROCESSED_DIR / "sgb_catalog_audit.json"
    assert manifest_path.exists()
    assert audit_path.exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    assert manifest["preset_count"] == len(EXPECTED_PRESETS)
    assert set(manifest["featured_preset_ids"]) == {"ipora_oeste", "pontalina_bateia"}
    assert audit["status"] == "ok"
    assert audit["catalog_file_count"] == 12
    assert audit["error_count"] == 0

    for filename, expected_rows in EXPECTED_PRESETS.items():
        preset_path = PROCESSED_DIR / filename
        assert preset_path.exists(), f"Preset ausente: {filename}"

        raw_bytes = preset_path.read_bytes()
        assert 0 < len(raw_bytes) < MAX_FILE_BYTES
        assert not raw_bytes.startswith(b"\xef\xbb\xbf"), f"BOM em {filename}"
        assert b"\x00" not in raw_bytes, f"NUL em {filename}"
        assert b"\r\n" not in raw_bytes, f"CRLF em {filename}; esperado LF"

        text = raw_bytes.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text), delimiter=",")
        assert reader.fieldnames is not None
        assert {"sample_id", "region", "matrix", "fonte_campanha", "latitude", "longitude"}.issubset(reader.fieldnames)

        rows = list(reader)
        assert len(rows) == expected_rows

        seen_ids: set[str] = set()
        assay_cols = [c for c in reader.fieldnames if c not in {"sample_id", "region", "matrix", "fonte_campanha", "latitude", "longitude"}]
        assert len(assay_cols) >= 1

        for row in rows:
            sid = row["sample_id"]
            assert sid and sid == sid.strip(), f"sample_id inválido em {filename}: {sid!r}"
            assert sid not in seen_ids, f"sample_id duplicado em {filename}: {sid}"
            seen_ids.add(sid)

            for col_name, cell_val in row.items():
                assert not validator.is_formula_injection_risk(cell_val), (
                    f"Risco de formula injection em {filename} ({col_name}={cell_val!r})"
                )

            lat = float(row["latitude"])
            lon = float(row["longitude"])
            assert GOIAS_LAT_RANGE[0] <= lat <= GOIAS_LAT_RANGE[1], f"lat fora de Goiás em {filename}: {lat}"
            assert GOIAS_LON_RANGE[0] <= lon <= GOIAS_LON_RANGE[1], f"lon fora de Goiás em {filename}: {lon}"

            for col in assay_cols:
                cell = row[col]
                if cell == "":
                    continue
                assert "," not in cell and not cell.startswith("<"), f"Valor não normalizado em {filename}:{col}={cell!r}"
                num = float(cell)
                assert math.isfinite(num)

    # Verifica fidelidade física: valores ausentes em Pontalina permanecem NaN (não imputados como 0.0)
    df_pontalina = pd.read_csv(PROCESSED_DIR / "pontalina_bateia_ready.csv")
    assert df_pontalina["au_ppb"].notna().all()
    assert df_pontalina["au_ppb"].min() == pytest.approx(25.0)
    assert df_pontalina["au_ppb"].max() == pytest.approx(500000.0)
    assert df_pontalina["cu_mgkg"].isna().sum() == 279  # 282 - 3 valores numéricos reais (1 era 'Interferência')
    assert df_pontalina["mn_mgkg"].isna().sum() == 278

    # Verifica conversão exata ppb -> mg/kg em Iporá Oeste (AG bruto 1..58 ppb -> 0.001..0.058 mg/kg)
    df_ipora = pd.read_csv(PROCESSED_DIR / "ipora_oeste_ready.csv")
    assert df_ipora["ag_mgkg"].min() == pytest.approx(0.001)
    assert df_ipora["ag_mgkg"].max() == pytest.approx(0.058)


@pytest.mark.parametrize(
    ("filename", "expected_rows"),
    [
        ("ipora_oeste_ready.csv", 112),
        ("pontalina_bateia_ready.csv", 282),
    ],
)
def test_presets_end_to_end_mapda_parser_and_fastapi_predict(
    api_client: TestClient,
    filename: str,
    expected_rows: int,
) -> None:
    preset_path = PROCESSED_DIR / filename

    # 1. Ingestão direta no parser oficial MAPDA
    parsed_df = parse_nda_csv(preset_path)
    assert len(parsed_df) == expected_rows
    assert {"sample_id", "region", "latitude", "longitude", "au_ppb"}.issubset(parsed_df.columns)
    assert parsed_df["latitude"].notna().all()
    assert parsed_df["longitude"].notna().all()
    assert parsed_df["au_ppb"].notna().all()

    # 2. Fluxo HTTP ponta a ponta em POST /api/v1/predict (multipart CSV)
    resp = api_client.post(
        "/api/v1/predict",
        files={"file": (filename, preset_path.read_bytes(), "text/csv")},
        data={"project_name": f"sgb_{preset_path.stem}", "intent": "Exploração de ouro em Goiás"},
        headers=DEV_HEADERS_CRIXAS,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["prediction_id"].startswith("pred_")
    assert body["sample_count"] == expected_rows
    assert body["engine"] in {"mapda_package_ensemble", "mapda_joblib_ensemble"}
    assert len(body["targets"]) == expected_rows

    quartiles_seen: set[str] = set()
    for target in body["targets"]:
        assert GOIAS_LAT_RANGE[0] <= target["latitude"] <= GOIAS_LAT_RANGE[1]
        assert GOIAS_LON_RANGE[0] <= target["longitude"] <= GOIAS_LON_RANGE[1]
        assert 0.0 <= target["percentile"] <= 100.0
        assert target["quartile"] in {"Q1", "Q2", "Q3", "Q4"}
        quartiles_seen.add(target["quartile"])
        assert 0.0 <= target["uncertainty"] <= 1.0
        assert target["uncertainty_level"] in {"BAIXA", "MEDIA", "ALTA"}
        assert isinstance(target["shap_factors"], list) and len(target["shap_factors"]) > 0
        assert isinstance(target["shap_breakdown"], list) and len(target["shap_breakdown"]) > 0

    assert "Q4" in quartiles_seen


def test_validate_sgb_catalog_cli_check_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR_SCRIPT), "--check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "Status: OK" in proc.stdout
    assert "Arquivos catálogo: 12/12" in proc.stdout
    assert "Presets processados: 5/5" in proc.stdout


def test_validator_detects_corrupted_preset_and_fails(tmp_path: Path) -> None:
    """Garante que o validador falha diante de violações reais de contrato."""
    validator = _load_validator_module()

    bad_csv = tmp_path / "broken_preset.csv"
    bad_csv.write_text(
        "sample_id,region,matrix,fonte_campanha,latitude,longitude,au_ppb\n"
        '=CMD(),Iporá,Solo,SGB,10.000000,-50.000000,"<0,20"\n'
        "DUP-1,Iporá,Solo,SGB,-16.400000,-51.200000,1.2\n"
        "DUP-1,Iporá,Solo,SGB,-16.410000,-51.210000,1.5\n",
        encoding="utf-8",
        newline="\n",
    )
    res = validator.audit_csv_file(
        bad_csv,
        "processed/broken_preset.csv",
        "processed_csv",
        enforce_goias_bbox=True,
        strict_processed_mode=True,
    )
    assert res.ok is False
    joined_errors = " ".join(res.errors)
    assert "Brasil" in joined_errors
    assert "Goiás" in joined_errors
    assert "sample_id" in joined_errors
    assert "formula injection" in joined_errors.lower()
    assert "não normalizados" in joined_errors.lower()

    ragged_csv = tmp_path / "ragged.csv"
    ragged_csv.write_text(
        "sample_id,latitude,longitude\nA-1,-16.4,-51.2,EXTRA_COL\n",
        encoding="utf-8",
        newline="\n",
    )
    ragged_res = validator.audit_csv_file(ragged_csv, "raw/ragged.csv", "raw_csv", enforce_goias_bbox=True)
    assert ragged_res.ok is False
    assert any("desalinhadas" in err.lower() for err in ragged_res.errors)

    bad_json = tmp_path / "broken.geojson"
    bad_json.write_text("{invalid json", encoding="utf-8", newline="\n")
    json_res = validator.audit_json_reference_file(bad_json, "reference_maps/broken.geojson")
    assert json_res.ok is False
    assert any("json inválido" in err.lower() for err in json_res.errors)
