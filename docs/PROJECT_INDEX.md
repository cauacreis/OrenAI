# OrenAI — Índice Técnico Vivo (`PROJECT_INDEX.md`)

> **Arquivo gerado automaticamente por `python scripts/sync_docs.py`.**  
> Não edite manualmente: altere docstrings, schemas Pydantic ou datasets no código e rode o script.

---

## 1. Módulos Python

| Arquivo | Descrição (Docstring do Módulo) |
| :--- | :--- |
| `backend/__init__.py` | OrenAI Backend package. |
| `backend/auth.py` | Autenticação multi-tenant via API Key e JWT HS256 + rate limit por tenant. |
| `backend/config.py` | Configurações centrais do backend OrenAI. |
| `backend/db.py` | Persistência SQLAlchemy compatível com SQLite (local/CI) e PostgreSQL/PostGIS. |
| `backend/main.py` | Aplicação FastAPI principal da OrenAI. |
| `backend/routers/__init__.py` | Routers FastAPI da API v1. |
| `backend/routers/export.py` | Rotas de exportação GIS (GeoJSON, Shapefile .zip, OGC GeoPackage .gpkg). |
| `backend/routers/feedback.py` | Rotas de revisão humana (HITL) persistidas por tenant. |
| `backend/routers/predict.py` | Rotas de predição MAPDA + orquestração MAS + histórico por tenant. |
| `backend/routers/reports.py` | Rotas de laudo técnico imutável com hash SHA-256 (TASK-C6). |
| `backend/routers/retrain.py` | Rotas de Active Learning (/api/v1/retrain) por tenant. |
| `backend/schemas.py` | Schemas Pydantic v2 correspondentes ao contrato em docs/API_CONTRACT.md. |
| `backend/security.py` | Utilitários de segurança defensiva: path traversal, CSV injection e rate limiting. |
| `backend/services/__init__.py` | Serviços internos do backend OrenAI. |
| `backend/services/gis_export.py` | Geradores de exportação GIS (GeoJSON, Shapefile .zip e OGC GeoPackage .gpkg). |
| `backend/services/predictor.py` | Camada de inferência MAPDA + TreeSHAP desacoplada para a API OrenAI. |
| `backend/services/retrainer.py` | Serviço de Active Learning por tenant usando mapda/active_learning.py (RN-003). |
| `agents/__init__.py` | Sistema Multi-Agente (MAS) da OrenAI. |
| `agents/geologist_agent.py` | Subagente Geólogo: gera justificativas auditáveis estritamente presas ao TreeSHAP. |
| `agents/orchestrator.py` | Agente Gestor Orquestrador (MAS): classificação de intenção e isolamento de silos MoE. |
| `agents/risk_agent.py` | Subagente de Risco: audita lacunas laboratoriais e consistência espacial. |
| `mapda/__init__.py` | Pacote MAPDA (Mineral Anomaly Pattern Detection Algorithm) da OrenAI. |
| `mapda/active_learning.py` | Loop de Active Learning (HITL) com isolamento estrito por commodity (RN-003). |
| `mapda/calibration.py` | Calculo de incerteza do ensemble MAPDA e curva de confiabilidade. |
| `mapda/features.py` | Engenharia de atributos espaciais e geoquimicos para o motor MAPDA. |
| `mapda/inference.py` | Inferencia deterministica do ensemble MAPDA + explicabilidade TreeSHAP. |
| `mapda/metrics.py` | Metricas de validacao prospectiva no formato de mercado (percentil / quartil). |
| `mapda/parsers.py` | Parsers robustos para dados de mineradoras sob NDA (CSV PT-BR, UTM SIRGAS 2000, GeoJSON, GPKG). |
| `mapda/raster_features.py` | Extracao de indices espectrais Sentinel-2 e atributos SRTM com fallback offline. |
| `mapda/spatial_cv.py` | Validacao espacial (Spatial Block CV) e garantias anti-data leakage. |
| `xai/__init__.py` | Pacote XAI (SHAP) da OrenAI. |
| `xai/shap_explainer.py` | Modulo XAI (TreeSHAP) para explicabilidade individual dos alvos MAPDA. |
| `scripts/smoke_pilot_e2e.py` | Smoke test E2E de piloto OrenAI (Docker/PostGIS ou servidor local HTTP). |
| `scripts/sync_docs.py` | Sincroniza documentação técnica viva com o código-fonte real da OrenAI. |
| `scripts/validate_sgb_catalog.py` | Auditoria completa dos 12 datasets SGB/CPRM (`data/goias_sgb/`) e geração de presets validados. |

## 2. Módulos Frontend (`mvp/`)

| Arquivo | Descrição (Cabeçalho JSDoc) |
| :--- | :--- |
| `mvp/app.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/api-client.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/data-parser.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/gis-exporter.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/hitl-store.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/leaflet-map.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/report-exporter.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/modules/ui-helpers.js` | (sem comentário de módulo no cabeçalho) |
| `mvp/subsurface-three.js` | (sem comentário de módulo no cabeçalho) |

## 3. Datasets e Presets CSV

| Grupo | Arquivo | Amostras | Colunas | Cabeçalho (amostra) |
| :--- | :--- | ---: | ---: | :--- |
| Presets do MVP Web | `mvp/demo-data/ipora_oeste_ready.csv` | 112 | 9 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +3 |
| Presets do MVP Web | `mvp/demo-data/orenai-crixas-anm-sgb-real.csv` | 137 | 9 | `sample_id`, `source_dataset`, `empresa_ou_toponimia`, `municipio`, `substancia`, `fase_ou_status`, +3 |
| Presets do MVP Web | `mvp/demo-data/orenai-crixas-modelo-predicoes-real.csv` | 250 | 18 | `sample_id`, `fonte_campanha`, `unidade_litologica`, `latitude`, `longitude`, `cu_mgkg`, +12 |
| Presets do MVP Web | `mvp/demo-data/orenai-crixas-plgb-sedimento-real.csv` | 73 | 17 | `sample_id`, `matrix`, `projeto`, `latitude`, `longitude`, `au_ppb`, +11 |
| Presets do MVP Web | `mvp/demo-data/orenai-demo-samples.csv` | 24 | 12 | `sample_id`, `region`, `x`, `y`, `au_ppb`, `as_ppm`, +6 |
| Presets do MVP Web | `mvp/demo-data/orenai-goias-crixas-belt-real.csv` | 150 | 17 | `sample_id`, `matrix`, `projeto`, `latitude`, `longitude`, `au_ppb`, +11 |
| Presets do MVP Web | `mvp/demo-data/orenai-usgs-soil-real-sample.csv` | 64 | 15 | `sample_id`, `source_dataset`, `source_site_id`, `state`, `latitude`, `longitude`, +9 |
| Presets do MVP Web | `mvp/demo-data/pontalina_bateia_ready.csv` | 282 | 15 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +9 |
| Presets Auditados SGB/Goiás | `data/goias_sgb/processed/ambiental_sedimento_ready.csv` | 99 | 19 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +13 |
| Presets Auditados SGB/Goiás | `data/goias_sgb/processed/ipora_oeste_ready.csv` | 112 | 9 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +3 |
| Presets Auditados SGB/Goiás | `data/goias_sgb/processed/metalogenia_goias_ready.csv` | 1735 | 21 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +15 |
| Presets Auditados SGB/Goiás | `data/goias_sgb/processed/noroeste_goias_ready.csv` | 48 | 8 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +2 |
| Presets Auditados SGB/Goiás | `data/goias_sgb/processed/pontalina_bateia_ready.csv` | 282 | 15 | `sample_id`, `region`, `matrix`, `fonte_campanha`, `latitude`, `longitude`, +9 |

## 4. Suítes de Testes Automatizados

| Camada | Arquivo | Casos |
| :--- | :--- | ---: |
| `backend` | `tests/backend/test_audit_reports.py` | 1 |
| `backend` | `tests/backend/test_auth_security.py` | 3 |
| `backend` | `tests/backend/test_docs_sync.py` | 3 |
| `backend` | `tests/backend/test_gis_export.py` | 3 |
| `backend` | `tests/backend/test_health_and_predict.py` | 4 |
| `backend` | `tests/backend/test_hitl_and_agents.py` | 3 |
| `backend` | `tests/backend/test_retrain_and_projects.py` | 2 |
| `ml` | `tests/ml/test_active_learning.py` | 2 |
| `ml` | `tests/ml/test_mapda_crixas.py` | 6 |
| `ml` | `tests/ml/test_multi_region_benchmark.py` | 2 |
| `ml` | `tests/ml/test_parsers_and_rasters.py` | 5 |
| `ml` | `tests/ml/test_percentile_metrics.py` | 3 |
| `ml` | `tests/ml/test_regional_features_integration.py` | 4 |
| `integration` | `tests/integration/test_sgb_catalog.py` | 5 |
| `e2e` | `tests/e2e/test_docker_pilot_e2e.py` | 5 |
| `frontend` | `tests/frontend/task_r2_smoke.mjs` | 1 |
| `frontend` | `tests/frontend/task_r3_3d_smoke.mjs` | 1 |
| `frontend` | `tests/frontend/task_r4_gis_smoke.mjs` | 1 |
| `frontend` | `tests/frontend/task_r5_smoke.mjs` | 1 |
| `frontend` | `tests/frontend/task_r6_smoke.mjs` | 1 |
| **Total** | — | **56** |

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
