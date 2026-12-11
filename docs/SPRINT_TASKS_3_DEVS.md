# Plano de Execução Paralela — OrenAI (3 Devs + Agentes de IA)

Este documento organiza o backlog em **3 Ondas paralelas** para **Cauã**, **Gabryel** e **Rafael** trabalharem simultaneamente sem colidir nos mesmos arquivos.

> **Leia antes de abrir a primeira branch:** [`CONTRIBUTING.md`](../CONTRIBUTING.md)

---

## 1. Alerta de Coordenação (Obrigatório antes da Onda 1)

Três devs gastando tokens em paralelo multiplicam conflitos de merge se mexerem em arquivos compartilhados antes de travar os contratos. Para evitar retrabalho:

1. **Onda 0 (Desbloqueio — 1ª hora):** Cauã publica o contrato de API (`docs/API_CONTRACT.md` + schemas Pydantic) e Gabryel trava o formato de saída dos modelos/CSV antes de Rafael conectar a UI nova.
2. **Regra de Pasta Única no Frontend:** Todo trabalho novo de UI vai exclusivamente em `mvp/` (`mvp/index.html`, `mvp/app.js`, `mvp/subsurface-three.js`). **Não edite manualmente** `Modelo De MVP/extracted_mvp/`.
3. **Branch Protection no GitHub UI (manual):** Os arquivos em `.github/` já definem template de PR e CI, mas **não bloqueiam push direto na `main` sozinhos**. O administrador do repositório precisa ativar em `Settings → Branches → Add branch protection rule (main)`:
   - [x] *Require a pull request before merging* (mínimo `1` approval)
   - [x] *Require status checks to pass before merging* (`validate-code-and-data`)
   - [x] *Do not allow bypassing the above settings* (recomendado após a Onda 0)

---

## 2. Donos de Domínio e Branches

| Dev | Foco Principal | Pastas Exclusivas | Prefixo de Branch |
| :--- | :--- | :--- | :--- |
| **Cauã** | Tech Lead, Backend FastAPI, MAS, PostGIS, Auth/API | `backend/`, `agents/`, `tests/backend/`, `docs/API_CONTRACT.md` | `feat/caua-*`, `fix/caua-*` |
| **Gabryel** | ML / MAPDA, TreeSHAP, Sentinel-2, Active Learning, Colab | `mapda/`, `xai/`, `experiments/`, `tests/ml/` | `ml/gabryel-*`, `fix/gabryel-*` |
| **Rafael** | Frontend, Three.js 3D, Mapa 2D, HITL UX, Relatórios | `mvp/`, `tests/frontend/` | `feat/rafael-*`, `fix/rafael-*` |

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

## 6. Estado Atual — Todas as Ondas Concluídas na `main`

1. **Cauã:** `TASK-C1` a `TASK-C4` concluídas + integração final de `mapda/parsers.py`, `uncertainty` e `percentile` no `backend/` e exportação GIS.
2. **Gabryel:** `TASK-G1` a `TASK-G4` concluídas (PRs #5 e #6).
3. **Rafael:** `TASK-R1` a `TASK-R4` + datasets SGB/CPRM (`data/goias_sgb/`) concluídos (PRs #3, #7, #8, #9, #10).

**Próximo passo fora de código:** validar `docker compose up --build` no PostGIS vivo (quando forem demonstrar em campo) e iniciar prospecção de piloto sob NDA em Crixás/Goiás.

**Regra de Ouro:** ninguém faz `git push origin main` direto e ninguém edita fora das próprias pastas sem combinar no PR antes.
