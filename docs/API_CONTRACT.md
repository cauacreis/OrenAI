# OrenAI — Contrato da API Backend (v1)

Este documento trava o contrato JSON e HTTP entre **Frontend (`mvp/`)**, **Backend FastAPI (`backend/`)**, **Agentes MAS (`agents/`)** e **Motor MAPDA/XAI (`mapda/`, `xai/`)**.

> **Base URL local:** `http://localhost:8000`  
> **Origens CORS liberadas por padrão:** `http://localhost:8787`, `http://localhost:3000`, `http://127.0.0.1:8787`

---

## 1. Autenticação e Multi-Tenancy

Quando `ORENAI_AUTH_REQUIRED=true` (padrão seguro), toda rota `/api/v1/*` exige um dos cabeçalhos abaixo:

- **API Key por tenant:** `X-API-Key: <chave-do-tenant>`
- **Bearer JWT (HS256):** `Authorization: Bearer <token>` (emitido via `POST /api/v1/auth/token`)

Chaves de desenvolvimento pré-configuradas (para testes locais):
- Tenant `crixas-pilot`: `X-API-Key: orenai-dev-crixas-key` (`role: geologist`)
- Tenant `goias-partner`: `X-API-Key: orenai-dev-goias-key` (`role: geologist`)

Cada tenant enxerga **apenas** suas próprias execuções (`prediction_id`), decisões HITL e exportações GIS.

---

## 2. Endpoints

### `GET /health`
Pública (sem autenticação). Verifica saúde do serviço, banco e disponibilidade do modelo.

**Resposta `200 OK`:**
```json
{
  "status": "ok",
  "service": "orenai-api",
  "version": "1.0.0",
  "model_loaded": true,
  "mapda_package_available": false,
  "auth_required": true
}
```

### `POST /api/v1/auth/token`
Emite um JWT HS256 curto para uso pelo frontend após validar `X-API-Key`.

**Request (`200 OK`):** header `X-API-Key: orenai-dev-crixas-key`  
**Response:**
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "tenant_id": "crixas-pilot",
  "role": "geologist",
  "expires_in": 3600
}
```

### `POST /api/v1/predict`
Executa predição de prospectividade, explicabilidade TreeSHAP e análise multi-agente.

Aceita **dois formatos**:
1. **`application/json`**:
```json
{
  "dataset_name": "amostras_crixas.csv",
  "intent": "Exploração de ouro orogênico em Crixás",
  "samples": [
    {
      "sample_id": "AM-001",
      "region": "Rio Vermelho",
      "latitude": -14.59179,
      "longitude": -49.96068,
      "cu_mgkg": 40,
      "zn_mgkg": 60,
      "pb_mgkg": 24,
      "fe_pct": 4.6,
      "mn_mgkg": 3200
    }
  ]
}
```
2. **`multipart/form-data`**: campo `file` (`.csv`) + campos opcionais `dataset_name`, `intent`.

**Erro de validação `422 Unprocessable Entity`** (ex.: CSV sem colunas `latitude` / `longitude`):
```json
{
  "detail": "Colunas obrigatórias ausentes: informe 'latitude' e 'longitude' numéricas válidas."
}
```

**Resposta `200 OK`:**
```json
{
  "prediction_id": "pred_8f1c2d...",
  "tenant_id": "crixas-pilot",
  "dataset_name": "amostras_crixas.csv",
  "model_version": "orenai_mapda_goias_gold_v1",
  "engine": "mapda_joblib_ensemble",
  "intent": {
    "commodity": "ouro",
    "specialist_active": "subagent_ouro_orogenico",
    "silo_isolated": true,
    "warning": null
  },
  "sample_count": 1,
  "cluster_summary": {
    "top_score": 88.4,
    "strong_count": 1,
    "bbox": {
      "min_lat": -14.59179,
      "max_lat": -14.59179,
      "min_lon": -49.96068,
      "max_lon": -49.96068
    }
  },
  "targets": [
    {
      "sample_id": "AM-001",
      "region": "Rio Vermelho",
      "latitude": -14.59179,
      "longitude": -49.96068,
      "score": 88.4,
      "percentile": 100.0,
      "quartile": "Q4",
      "uncertainty": 0.214,
      "uncertainty_level": "BAIXA",
      "confidence": "alta",
      "risk": 22,
      "risk_level": "baixo",
      "shap_factors": ["has_bif_ferro", "Arqueano", "Cu(lito)"],
      "shap_breakdown": [
        { "feature": "has_bif_ferro", "contribution": 0.41 }
      ],
      "data_warnings": [],
      "geologist_rationale": "Alvo AM-001 (Rio Vermelho) ranqueado com 88.4% pelos fatores: has_bif_ferro, Arqueano, Cu(lito).",
      "status": "pendente"
    }
  ]
}
```

### `POST /api/v1/feedback`
Registra decisão soberana do geólogo (HITL) e persiste em banco (SQLite local / PostGIS em produção).

**Request:**
```json
{
  "prediction_id": "pred_8f1c2d...",
  "sample_id": "AM-001",
  "status": "confirmado",
  "notes": "Veio de quartzo com sulfetos confirmado em campo",
  "geologist_id": "geo_rafael"
}
```
Valores aceitos para `status`: `"confirmado"`, `"rejeitado"`, `"pendente"`.

**Resposta `200 OK`:**
```json
{
  "id": 1,
  "prediction_id": "pred_8f1c2d...",
  "tenant_id": "crixas-pilot",
  "sample_id": "AM-001",
  "status": "confirmado",
  "notes": "Veio de quartzo com sulfetos confirmado em campo",
  "geologist_id": "geo_rafael",
  "created_at": "2026-12-10T14:45:00Z"
}
```

### `GET /api/v1/feedback`
Lista histórico HITL do tenant ativo (filtro opcional `?prediction_id=...`).

### `POST /api/v1/retrain`
Recalibra os pesos do ensemble (`w_xgb`, `w_hgb`, `w_rf`) exclusivamente para o tenant autenticado usando as decisões HITL (`confirmado`/`rejeitado`) persistidas no banco (`mapda/active_learning.py`, com isolamento estrito `RN-003`). Restrito a papéis `geologist` ou `manager`.

**Request (`200 OK`):**
```json
{
  "commodity": "ouro",
  "project_name": "crixas_2026",
  "top_k": 20
}
```

### `GET /api/v1/retrain/history`
Lista as recalibrações salvas para o tenant ativo.

### `POST /api/v1/reports/{prediction_id}`
Congela o snapshot canônico dos alvos, métricas e decisões HITL daquela predição e grava um laudo técnico com hash **SHA-256** verificável.

### `GET /api/v1/reports/{report_id}` e `GET /api/v1/reports/{report_id}/verify`
Recupera o laudo congelado ou recalcula o SHA-256 canônico para comprovar integridade (`valid: true | false`).

### `GET /api/v1/export`
Exporta alvos do tenant para softwares GIS (QGIS / ArcGIS).

**Query params:**
- `format`: `geojson` (padrão) | `gpkg` | `shp`
- `crs`: `epsg4326` (WGS84, padrão) | `sirgas2000` (EPSG:4674)
- `prediction_id` (opcional): filtra para uma execução específica
- `status` (opcional): `confirmado` | `rejeitado` | `pendente`

**Retorno:**
- `geojson`: `application/geo+json`
- `gpkg`: `application/geopackage+sqlite3` (arquivo `.gpkg` padrão OGC)
- `shp`: `application/zip` contendo `.shp`, `.shx`, `.dbf` e `.prj`

---

<!-- AUTO-SYNC:OPENAPI:START -->
## 3. Referência Viva OpenAPI (Gerada Automaticamente)

> **Não edite manualmente este bloco.** Alterações em rotas, tags ou schemas em `backend/` devem ser refletidas executando `python scripts/sync_docs.py`.

### Endpoints Registrados

| Método | Rota | Tags | Autenticação | Resumo |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/token` | `auth` | `X-API-Key / Bearer` | Issue Token |
| `GET` | `/api/v1/export` | `export` | `X-API-Key / Bearer` | Export Gis |
| `GET` | `/api/v1/feedback` | `feedback` | `X-API-Key / Bearer` | List Feedback |
| `POST` | `/api/v1/feedback` | `feedback` | `X-API-Key / Bearer` | Submit Feedback |
| `POST` | `/api/v1/predict` | `predict` | `X-API-Key / Bearer` | Predict Prospectivity |
| `GET` | `/api/v1/predictions` | `predict` | `X-API-Key / Bearer` | List Predictions |
| `GET` | `/api/v1/predictions/{prediction_id}` | `predict` | `X-API-Key / Bearer` | Get Prediction Detail |
| `POST` | `/api/v1/reports/{prediction_id}` | `reports` | `X-API-Key / Bearer` | Create Immutable Report |
| `GET` | `/api/v1/reports/{report_id}` | `reports` | `X-API-Key / Bearer` | Get Immutable Report |
| `GET` | `/api/v1/reports/{report_id}/verify` | `reports` | `X-API-Key / Bearer` | Verify Report Integrity |
| `POST` | `/api/v1/retrain` | `retrain` | `X-API-Key / Bearer` | Retrain From Hitl |
| `GET` | `/api/v1/retrain/history` | `retrain` | `X-API-Key / Bearer` | List Retrain History |
| `GET` | `/health` | `health` | `Pública` | Health Check |

### Schemas Pydantic

| Schema | Campos Principais |
| :--- | :--- |
| `BboxSummary` | `min_lat*`, `max_lat*`, `min_lon*`, `max_lon*` |
| `Body_predict_prospectivity_api_v1_predict_post` | `file`, `dataset_name`, `project_name`, `intent` |
| `ClusterSummary` | `top_score*`, `strong_count*`, `bbox*` |
| `FeedbackCreateRequest` | `prediction_id*`, `sample_id*`, `status*`, `notes`, `geologist_id` |
| `FeedbackResponse` | `id*`, `prediction_id*`, `tenant_id*`, `sample_id*`, `status*`, `notes*`, `geologist_id*`, `created_at*` |
| `HTTPValidationError` | `detail` |
| `HealthResponse` | `status`, `service`, `version`, `model_loaded*`, `mapda_package_available*`, `auth_required*` |
| `IntentSummary` | `commodity*`, `specialist_active*`, `silo_isolated`, `warning` |
| `PredictResponse` | `prediction_id*`, `tenant_id*`, `project_name`, `dataset_name*`, `model_version*`, `engine*`, `intent*`, `sample_count*`, +2 |
| `PredictionSummaryItem` | `prediction_id*`, `tenant_id*`, `project_name`, `dataset_name*`, `model_version*`, `engine*`, `sample_count*`, `created_at*` |
| `ReportResponse` | `report_id*`, `prediction_id*`, `tenant_id*`, `project_name*`, `sha256_hash*`, `generated_by*`, `summary*`, `targets*`, +1 |
| `ReportSummaryStats` | `total_targets*`, `confirmed_count*`, `rejected_count*`, `pending_count*`, `top_score*`, `q4_count*`, `high_uncertainty_count*` |
| `ReportVerifyResponse` | `report_id*`, `prediction_id*`, `tenant_id*`, `valid*`, `sha256_hash*`, `expected_hash*` |
| `RetrainRequest` | `commodity`, `project_name`, `top_k` |
| `RetrainResponse` | `calibration_id*`, `tenant_id*`, `project_name*`, `commodity*`, `weights*`, `recall_at_top20_before*`, `recall_at_top20_after*`, `n_feedback_samples*`, +3 |
| `ShapContribution` | `feature*`, `contribution*` |
| `TargetPrediction` | `sample_id*`, `region*`, `latitude*`, `longitude*`, `score*`, `percentile`, `quartile`, `uncertainty`, +9 |
| `TokenResponse` | `access_token*`, `token_type`, `tenant_id*`, `role*`, `expires_in*` |
| `ValidationError` | `loc*`, `msg*`, `type*`, `input`, `ctx` |
<!-- AUTO-SYNC:OPENAPI:END -->
