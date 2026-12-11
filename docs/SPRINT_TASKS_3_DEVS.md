# Plano de Execução Paralela — OrenAI (4 Devs + Agentes de IA)

Este documento organiza o backlog em ondas paralelas para **Cauã**, **Gabryel**, **Rafael** e **Alerrandro** trabalharem simultaneamente sem colidir nos mesmos arquivos.

> **Leia antes de abrir a primeira branch:** [`CONTRIBUTING.md`](../CONTRIBUTING.md)

---

## 1. Alerta de Coordenação (Obrigatório antes de iniciar a Onda 3)

Quatro devs gastando tokens em paralelo multiplicam conflitos de merge se mexerem em arquivos compartilhados antes de travar os contratos. Para evitar retrabalho:

1. **Regra de Pasta Única no Frontend:** Todo trabalho novo de UI vai exclusivamente em `mvp/` (`mvp/index.html`, `mvp/app.js`, `mvp/subsurface-three.js`, `mvp/modules/`). **Não edite manualmente** `Modelo De MVP/extracted_mvp/`.
2. **Alerrandro entra sem colidir:** assume **`tests/e2e/`**, **`tests/integration/`**, **`data/`**, **`scripts/`** e **`infra/`** (Docker/PostGIS + validação dos 12 datasets SGB + QA ponta a ponta), sem precisar editar `mvp/` ou `backend/routers/`.
3. **Contrato travado:** qualquer campo novo no JSON da API (`POST /api/v1/retrain`, `POST /api/v1/reports/{id}`) precisa entrar em [`docs/API_CONTRACT.md`](API_CONTRACT.md) antes do frontend consumir.
4. **Branch Protection no GitHub UI:** manter ativo em `Settings → Branches (main)` exigindo PR + 1 aprovação + check `validate-code-and-data`.

---

## 2. Donos de Domínio e Branches

| Dev | Foco Principal | Pastas Exclusivas | Prefixo de Branch |
| :--- | :--- | :--- | :--- |
| **Cauã** | Tech Lead, Backend FastAPI, MAS, PostGIS, Auth/API | `backend/`, `agents/`, `tests/backend/`, `docs/API_CONTRACT.md` | `feat/caua-*`, `fix/caua-*` |
| **Gabryel** | ML / MAPDA, TreeSHAP, Sentinel-2, Active Learning, Colab | `mapda/`, `xai/`, `experiments/`, `tests/ml/` | `ml/gabryel-*`, `fix/gabryel-*` |
| **Rafael** | Frontend, Three.js 3D, Mapa 2D, HITL UX, Relatórios | `mvp/`, `tests/frontend/` | `feat/rafael-*`, `fix/rafael-*` |
| **Alerrandro** | QA E2E, Dados Regionais SGB, Scripts & Infra Docker/PostGIS | `tests/e2e/`, `tests/integration/`, `data/`, `scripts/`, `infra/` | `qa/alerrandro-*`, `data/alerrandro-*`, `infra/alerrandro-*` |

---

## 3. Onda 0 — Desbloqueio e Fundação (Paralela, Dia 1)

Objetivo: criar a base de backend, testes unitários iniciais e desacoplar o frontend em módulos sem quebrar o MVP atual da porta `8787`.

### `TASK-C1` — Scaffold FastAPI + Contrato de API + Endpoint `/api/v1/predict` (Joblib + TreeSHAP) ✅ CONCLUÍDA
- **Responsável:** Cauã
- **Entregue:** [`docs/API_CONTRACT.md`](API_CONTRACT.md), `backend/main.py`, `backend/config.py`, `backend/schemas.py`, `backend/routers/predict.py`, `backend/services/predictor.py`, `backend/requirements.txt`, `tests/backend/test_health_and_predict.py`.
- **Observação:** roda o bundle real `experiments/models/orenai_mapda_goias_gold.joblib` + `shap.TreeExplainer` e integra automaticamente com `mapda.inference.predict_samples` quando a `TASK-G1` entrar.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/backend/test_health_and_predict.py -v
  ```

### `TASK-G1` — Refatoração do Pipeline MAPDA + Suíte de Testes do Modelo Crixás ✅ CONCLUÍDA (PR #5)
- **Responsável:** Gabryel (`gabryelrodr7gues`)
- **Status:** Mergeada na `main` em `452af8d` (commit `ca89cf8`), já integrada ao `backend/services/predictor.py`.
- **Entregue:** `mapda/__init__.py`, `mapda/features.py`, `mapda/spatial_cv.py`, `mapda/inference.py`, `xai/__init__.py`, `xai/shap_explainer.py`, `tests/ml/test_mapda_crixas.py`.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ml/test_mapda_crixas.py -v
  ```

### `TASK-R1` — Modularização da UI MVP + Camada 2D de Mapa Geográfico Real (Leaflet/OSM) ✅ CONCLUÍDA (PR #3)
- **Responsável:** Rafael (`DevFarias11`)
- **Status:** Mergeada na `main` em `3c91afa` (commit `48bf041`).
- **Entregue:** `mvp/modules/ui-helpers.js`, `mvp/modules/data-parser.js`, `mvp/modules/leaflet-map.js`, `mvp/assets/leaflet/`, alternância `Tático 2D` / `Mapa Geográfico` (OSM e Satélite Esri), escala métrica, popups com `Lat, Lon` (5 casas) e estado vazio amigável.

---

## 4. Onda 1 — Core Inteligente & Integração Ponta a Ponta (Paralela, Após Merge da Onda 0)

Objetivo: conectar Frontend -> Backend FastAPI -> Motor MAPDA + Agentes MAS + Persistência real das validações HITL.

### `TASK-C2` — Orquestrador Multi-Agente (MAS) + Persistência HITL (SQLite/PostGIS) ✅ CONCLUÍDA
- **Responsável:** Cauã
- **Entregue:** `agents/orchestrator.py`, `agents/geologist_agent.py`, `agents/risk_agent.py`, `backend/db.py`, `backend/routers/feedback.py`, `tests/backend/test_hitl_and_agents.py`.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/backend/ -v
  ```

### `TASK-G2` — Pipeline Sentinel-2 / SRTM + Ingestão de Shapefile/GeoJSON Privado ✅ CONCLUÍDA (PR #6)
- **Responsável:** Gabryel (`gabryelrodr7gues`)
- **Status:** Mergeada na `main` em `bec593a` (commit `cfee649`) e integrada ao `/api/v1/predict` (`mapda/parsers.py`).
- **Entregue:** `mapda/parsers.py`, `mapda/raster_features.py`, `experiments/OrenAI_Goias_Crixas_Colab.ipynb`, `tests/ml/test_parsers_and_rasters.py`.

### `TASK-R2` — Integração Frontend <-> Backend API + Filtros Geoquímicos & Exportação PDF/Briefing ✅ CONCLUÍDA (PR #7)
- **Responsável:** Rafael (`DevFarias11`)
- **Status:** Mergeada na `main` em `a166cb6` (commit `c658f1c`).
- **Entregue:** `mvp/modules/api-client.js`, `mvp/modules/hitl-store.js`, `mvp/modules/report-exporter.js`, filtros por score/litologia/HITL e `tests/frontend/task_r2_smoke.mjs`.

---

## 5. Onda 2 — Qualidade, Active Learning e Pacote Piloto (Paralela)

### `TASK-C3` — Segurança, Auth JWT/API Key para Piloto + Docker Compose Completo ✅ CONCLUÍDA
- **Responsável:** Cauã
- **Entregue:** `backend/auth.py`, `backend/security.py`, `Dockerfile`, `docker-compose.yml`, `tests/backend/test_auth_security.py`.
- **Teste:** `pytest tests/backend/test_auth_security.py` + `docker compose config`.

### `TASK-G3` — Loop de Active Learning (Retreino com HITL) + Curva de Confiabilidade / Incerteza ✅ CONCLUÍDA (PR #6)
- **Responsável:** Gabryel (`gabryelrodr7gues`)
- **Status:** Mergeada na `main` em `bec593a` (commit `cfee649`) e exposta via `uncertainty`/`uncertainty_level` na API.
- **Entregue:** `mapda/active_learning.py`, `mapda/calibration.py`, `tests/ml/test_active_learning.py`.

### `TASK-R3` — Camada 3D de Incerteza, Satélite no Topo do Bloco 3D, Cross-Section & Modo Apresentação ✅ CONCLUÍDA (PR #10)
- **Responsável:** Rafael (`DevFarias11`)
- **Status:** Mergeada na `main` em `409081d` (commit `bb78d9d`).
- **Entregue:** `mvp/subsurface-three.js` (Satélite Esri/OSM no topo 3D, plano de corte Cross-Section, camada de incerteza, Modo Apresentação) e `tests/frontend/task_r3_3d_smoke.mjs`.

---

## 5.1 Onda 2 — Itens vindos do comparativo com a MINML ([`COMPARATIVO_MINML.md`](COMPARATIVO_MINML.md))

### `TASK-C4` — Exportação GIS (GeoPackage / GeoJSON / Shapefile) ✅ CONCLUÍDA
- **Responsável:** Cauã
- **Entregue:** `backend/services/gis_export.py`, `backend/routers/export.py`, `tests/backend/test_gis_export.py` (GeoJSON, Shapefile `.zip` com `.prj` e OGC GeoPackage `.gpkg` em WGS84 e SIRGAS 2000).
- **Teste:** `.\.venv\Scripts\python.exe -m pytest tests/backend/test_gis_export.py -v`

### `TASK-G4` — Métrica de validação no formato de mercado (percentil / quartil) ✅ CONCLUÍDA (PR #6)
- **Responsável:** Gabryel (`gabryelrodr7gues`)
- **Status:** Mergeada na `main` em `bec593a` (commit `cfee649`) e integrada à API + exportação GIS.
- **Entregue:** `mapda/metrics.py`, `tests/ml/test_percentile_metrics.py`.

### `TASK-R4` — Coordenadas na Tabela, Alerta de Dado Zerado, Exportação KML/GIS & Percentil ✅ CONCLUÍDA (PR #9)
- **Responsável:** Rafael (`DevFarias11`)
- **Status:** Mergeada na `main` em `1085849` (commit `69b8fde`).
- **Entregue:** `mvp/modules/gis-exporter.js` (KML 2.2 + GeoJSON + chamada API `/api/v1/export`), percentil empírico, cópia `Lat/Lon` e `tests/frontend/task_r4_gis_smoke.mjs`.

---

## 6. Onda 3 — Piloto Pago, Multi-Região & Hardening (4 Devs: Cauã, Gabryel, Rafael e Alerrandro)

*As Ondas 0, 1 e 2 já estão concluídas na `main`. A Onda 3 fecha os ganhos reais que ainda estão desconectados: validação ao vivo no Docker/PostGIS, auditoria dos datasets SGB de `data/goias_sgb/`, plug do Active Learning + Sentinel-2 na API/UI e laudo técnico verificável com SHA-256.*

### Alerrandro (QA E2E, Dados SGB & Infra Docker/PostGIS)

#### `TASK-A1` — Subida Real Docker + PostGIS + Teste E2E de Piloto
- **Responsável:** Alerrandro
- **Branch:** `infra/alerrandro-docker-postgis-e2e`
- **Arquivos alvo:** `scripts/smoke_pilot_e2e.py`, `tests/e2e/test_docker_pilot_e2e.py`, `infra/RUNBOOK_DOCKER_PILOTO.md`
- **Escopo:**
  - Subir o stack completo com `docker compose up --build` contra o container `postgis/postgis:16-3.4-alpine` real, validando healthchecks de `db`, `backend` (`:8000`) e `frontend` (`:8787`).
  - Criar script `scripts/smoke_pilot_e2e.py` que autentica via `X-API-Key` / JWT, envia CSV PT-BR/UTM no `POST /api/v1/predict`, registra `POST /api/v1/feedback`, baixa `.gpkg` via `GET /api/v1/export` (validando integridade SQLite OGC) e confirma persistência após reiniciar o container `backend`.
  - Documentar passos de deploy/troubleshooting no runbook `infra/RUNBOOK_DOCKER_PILOTO.md`.
- **Teste obrigatório no PR:**
  ```powershell
  docker compose config -q; .\.venv\Scripts\python.exe scripts/smoke_pilot_e2e.py
  ```

#### `TASK-A2` — Auditoria dos 12 Datasets SGB (`data/goias_sgb/`) + Presets Validados
- **Responsável:** Alerrandro
- **Branch:** `data/alerrandro-sgb-presets-qa`
- **Arquivos alvo:** `scripts/validate_sgb_catalog.py`, `data/goias_sgb/processed/`, `tests/integration/test_sgb_catalog.py`
- **Escopo:**
  - Auditar os 12 arquivos em `data/goias_sgb/` (encoding UTF-8, coordenadas válidas no Brasil/Goiás, detecção de linhas corrompidas ou duplicadas).
  - Gerar recortes limpos prontos para demo em `data/goias_sgb/processed/` (ex.: `ipora_oeste_ready.csv` e `pontalina_bateia_ready.csv`) respeitando o limite <25 MB do CI.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/integration/test_sgb_catalog.py -v
  ```

---

### Cauã (Backend Active Learning, Projetos & Laudo SHA-256)

#### `TASK-C5` — Endpoint `/api/v1/retrain` (Active Learning com HITL) + Campanhas por Projeto
- **Responsável:** Cauã
- **Branch:** `feat/caua-active-learning-endpoint`
- **Depende de:** `mapda/active_learning.py` (já na `main`)
- **Arquivos alvo:** `backend/routers/retrain.py`, `backend/services/retrainer.py`, `backend/schemas.py`, `docs/API_CONTRACT.md`, `tests/backend/test_retrain_and_projects.py`
- **Escopo:**
  - Criar `POST /api/v1/retrain` (restrito por tenant e `role`) lendo decisões `confirmado`/`rejeitado` de `HitlFeedback` e executando `mapda/active_learning.py` para gerar recalibração isolada por tenant e commodity (Regra `RN-003`).
  - Adicionar campo opcional `project_name` nas execuções de `PredictionRun` para organizar múltiplas campanhas da mesma mineradora.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/backend/test_retrain_and_projects.py -v
  ```

#### `TASK-C6` — Laudo Técnico Imutável com Hash SHA-256 (`POST /api/v1/reports/{prediction_id}`)
- **Responsável:** Cauã
- **Branch:** `feat/caua-audit-report-sha256`
- **Arquivos alvo:** `backend/db.py`, `backend/routers/reports.py`, `backend/schemas.py`, `docs/API_CONTRACT.md`, `tests/backend/test_audit_reports.py`
- **Escopo:**
  - Implementar tabela `ReportArtifact` prevista em `docs/ARCHITECTURE.md` e endpoint `POST /api/v1/reports/{prediction_id}` congelando alvos revisados, métricas de quartil/incerteza e resumo TreeSHAP com assinatura **hash SHA-256** verificável (`GET /api/v1/reports/{report_id}/verify`).
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/backend/test_audit_reports.py -v
  ```

---

### Gabryel (Geologia Espacial Portátil + Benchmark Multi-Região Goiás)

#### `TASK-G5` — Índices Espaciais SGB Portáteis (`data/goias_sgb/`) + Sentinel-2 no `predict_samples`
- **Responsável:** Gabryel
- **Branch:** `ml/gabryel-regional-features-and-s2`
- **Depende de:** `TASK-A2` (ou leitura direta de `data/goias_sgb/reference_maps/`)
- **Arquivos alvo:** `mapda/features.py`, `mapda/inference.py`, `tests/ml/test_regional_features_integration.py`
- **Escopo:**
  - Fazer `mapda/features.py` usar `data/goias_sgb/reference_maps/` (`sgb_estruturas_falhas_regioes.json`, `sgb_litologia_estados_regioes.json`) automaticamente quando `scratch/` completo não existir no container Docker.
  - Expor flag opcional `enrich_sentinel2=False` em `predict_samples` plugando `mapda/raster_features.py` com cache local e fallback seguro.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ml/test_regional_features_integration.py -v
  ```

#### `TASK-G6` — Benchmark Espacial Multi-Região em Goiás (`Iporá`, `Pontalina`, `Metalogenia`)
- **Responsável:** Gabryel
- **Branch:** `ml/gabryel-multi-region-benchmark`
- **Arquivos alvo:** `experiments/benchmark_goias_regions.py`, `experiments/benchmark_goias_regions.json`, `tests/ml/test_multi_region_benchmark.py`
- **Escopo:**
  - Executar validação *leave-one-region-out* usando os levantamentos reais de `data/goias_sgb/raw/` + ocorrências minerais reais, registrando `ROC-AUC`, `PR-AUC`, `Lift@Top20` e fração no quartil superior (`Q4`) para provar generalização fora de Crixás.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ml/test_multi_region_benchmark.py -v
  ```

---

### Rafael (UX de Incerteza, Novos Presets SGB, Selo SHA-256 & Responsividade)

#### `TASK-R5` — Coluna Incerteza na Tabela + Botão Retreinar HITL + Presets SGB
- **Responsável:** Rafael
- **Branch:** `feat/rafael-uncertainty-col-and-sgb-presets`
- **Depende de:** `TASK-C5` (pode desenvolver o botão com mock/fallback até o merge de `C5`) e `TASK-A2`
- **Arquivos alvo:** `mvp/index.html`, `mvp/app.js`, `mvp/styles.css`, `tests/frontend/task_r5_smoke.mjs`
- **Escopo:**
  - Adicionar coluna/badge de **Incerteza (`ALTA`/`MEDIA`/`BAIXA`)** e filtro por faixa de incerteza direto na tabela `Alvos prioritários por amostra` (hoje aparece só no mapa/3D).
  - Adicionar seletor discreto para os novos datasets validados de Goiás (`Iporá`, `Pontalina`) e botão **"Recalibrar com HITL"** conectado ao `POST /api/v1/retrain`.
- **Teste obrigatório no PR:**
  ```powershell
  node --check mvp/app.js; node tests/frontend/task_r5_smoke.mjs
  ```

#### `TASK-R6` — Selo SHA-256 no Relatório + Polimento Mobile (`<= 720px`)
- **Responsável:** Rafael
- **Branch:** `feat/rafael-audit-badge-and-mobile`
- **Depende de:** `TASK-C6`
- **Arquivos alvo:** `mvp/modules/report-exporter.js`, `mvp/modules/api-client.js`, `mvp/styles.css`, `tests/frontend/task_r6_smoke.mjs`
- **Escopo:**
  - Incluir o hash **SHA-256** emitido por `POST /api/v1/reports/{prediction_id}` no relatório HTML/PDF exportado (com fallback explicativo se gerado offline).
  - Ajustar layout mobile (`<= 720px`) da legenda retrátil, filtros de tabela e barra do Modo Apresentação.
- **Teste obrigatório no PR:**
  ```powershell
  node --check mvp/app.js; node tests/frontend/task_r6_smoke.mjs
  ```

---

## 7. Resumo Rápido — O que cada um puxa AGORA na Onda 3

1. **Alerrandro:** `infra/alerrandro-docker-postgis-e2e` (`TASK-A1` Docker/PostGIS + smoke E2E) e depois `data/alerrandro-sgb-presets-qa` (`TASK-A2` auditoria de `data/goias_sgb/`).
2. **Cauã:** `feat/caua-active-learning-endpoint` (`TASK-C5` `/api/v1/retrain`) e `feat/caua-audit-report-sha256` (`TASK-C6` laudos imutáveis).
3. **Gabryel:** `ml/gabryel-regional-features-and-s2` (`TASK-G5` referência SGB sem `scratch/`) e `ml/gabryel-multi-region-benchmark` (`TASK-G6`).
4. **Rafael:** `feat/rafael-uncertainty-col-and-sgb-presets` (`TASK-R5`) e `feat/rafael-audit-badge-and-mobile` (`TASK-R6`).

**Regra de Ouro:** ninguém faz `git push origin main` direto e ninguém edita fora das próprias pastas sem combinar no PR antes.

**Regra de Ouro:** ninguém faz `git push origin main` direto e ninguém edita fora das próprias pastas sem combinar no PR antes.
