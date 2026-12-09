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

### `TASK-C1` — Scaffold FastAPI + Contrato de API + Endpoint `/api/v1/predict` (Mock/Joblib)
- **Responsável:** Cauã
- **Branch:** `feat/caua-fastapi-contract`
- **Arquivos alvo:**
  - `docs/API_CONTRACT.md`
  - `backend/main.py`, `backend/schemas.py`, `backend/routers/predict.py`, `backend/requirements.txt`
  - `tests/backend/test_health_and_predict.py`
- **Escopo:**
  - Definir contrato JSON fechado para `/health`, `/api/v1/predict` (upload de CSV ou JSON de amostras -> retorna pontos com `score`, `confidence`, `shap_factors`, `cluster_summary`) e `/api/v1/feedback` (HITL confirm/reject).
  - Subir servidor FastAPI servindo `orenai_mapda_goias_gold.joblib` quando disponível (ou fallback controlado com HTTP 422 para payload inválido).
  - Configurar CORS liberando `http://localhost:8787` e `http://localhost:3000`.
- **Critérios de Aceite (DoD):**
  - OpenAPI (`/docs`) responde 200.
  - Upload com CSV válido retorna JSON exatamente no schema de `docs/API_CONTRACT.md`.
  - Upload sem `latitude`/`longitude` retorna `422` com mensagem clara em português.
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/backend/test_health_and_predict.py -v
  ```

### `TASK-G1` — Refatoração do Pipeline MAPDA + Suíte de Testes do Modelo Crixás
- **Responsável:** Gabryel
- **Branch:** `ml/gabryel-mapda-tests`
- **Arquivos alvo:**
  - `mapda/__init__.py`, `mapda/features.py`, `mapda/spatial_cv.py`, `mapda/inference.py`
  - `xai/__init__.py`, `xai/shap_explainer.py`
  - `tests/ml/test_mapda_crixas.py`
- **Escopo:**
  - Extrair a lógica de engenharia de atributos espaciais (distância a falhas, litologia, BIF/Greenstone, geoquímica) de `experiments/train_orenai_goias_gold_model.py` para pacote reutilizável `mapda/` (sem quebrar o script original).
  - Expor função pura `predict_samples(df)` em `mapda/inference.py` que recebe DataFrame com lat/lon/elementos e devolve predições + top 3 fatores TreeSHAP reais.
  - Garantir **zero data leakage**: validação explícita de que nenhum ponto dentro da bounding box de Crixás entra no conjunto de treino no teste de regressão.
- **Critérios de Aceite (DoD):**
  - `predict_samples` roda determinístico no CSV real de Crixás (`mvp/demo-data/orenai-crixas-modelo-predicoes-real.csv` ou amostra de teste) sem erro de NaN/colunas faltantes.
  - Teste unitário verifica explicitamente que a distância de bloqueio espacial (Spatial CV) não vaza alvos de validação para o treino.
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

### `TASK-C2` — Orquestrador Multi-Agente (MAS) + Persistência HITL (SQLite/PostGIS)
- **Responsável:** Cauã
- **Branch:** `feat/caua-mas-hitl-db`
- **Depende de:** `TASK-C1`, `TASK-G1`
- **Arquivos alvo:**
  - `agents/orchestrator.py`, `agents/geologist_agent.py`, `agents/risk_agent.py`
  - `backend/db.py`, `backend/routers/feedback.py`
  - `tests/backend/test_hitl_and_agents.py`
- **Escopo:**
  - Implementar persistência local imediata (SQLite com schema compatível com PostgreSQL/PostGIS via SQLAlchemy) para guardar histórico de predições e decisões HITL (`confirmed`, `rejected`, `notes`, `geologist_id`, `timestamp`).
  - Integrar fluxo MAS onde o Agente Geólogo gera justificativa estruturada baseada nos fatores TreeSHAP reais de `xai/shap_explainer.py` e o Agente de Risco sinaliza lacunas de dados (ex.: amostra sem ensaio de Au/As ou fora da cobertura SGB).
- **Critérios de Aceite (DoD):**
  - `POST /api/v1/feedback` persiste decisão e sobrevive a restart do servidor.
  - Resposta do agente cita apenas fatores presentes no payload TreeSHAP (sem alucinação numérica).
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/backend/ -v
  ```

### `TASK-G2` — Pipeline Sentinel-2 / SRTM + Ingestão de Shapefile/GeoJSON Privado
- **Responsável:** Gabryel
- **Branch:** `ml/gabryel-sentinel2-ingestion`
- **Depende de:** `TASK-G1`
- **Arquivos alvo:**
  - `mapda/raster_features.py`, `mapda/parsers.py`
  - `experiments/OrenAI_Goias_Crixas_Colab.ipynb`
  - `tests/ml/test_parsers_and_rasters.py`
- **Escopo:**
  - Criar parser robusto para formatos reais recebidos de mineradoras sob NDA: CSVs com separador `;`/`,`, vírgula decimal PT-BR, UTM (SIRGAS 2000 22S/23S -> WGS84) e GeoJSON/GPKG de sondagem/títulos.
  - Implementar extração de índices espectrais Sentinel-2 (Óxido de Ferro `B4/B2`, Hidroxila/Argila `B11/B12`, NDVI para máscara de vegetação) via Planetary Computer STAC / rasterio com fallback gracioso quando offline.
  - Atualizar `OrenAI_Goias_Crixas_Colab.ipynb` para consumir `mapda/` diretamente no Google Colab Pro (A100/L4).
- **Critérios de Aceite (DoD):**
  - Conversor UTM SIRGAS 2000 -> WGS84 validado contra coordenadas conhecidas de Crixás (`-14.54`, `-49.96` com erro < 10m).
  - Parser lida com `12,34` (vírgula decimal) e `<5` (abaixo do limite de detecção geoquímico — convertendo para `0.5 * DL` como padrão da indústria).
- **Teste obrigatório no PR:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/ml/ -v
  ```

### `TASK-R2` — Integração Frontend <-> Backend API + Filtros Geoquímicos & Exportação PDF/Briefing
- **Responsável:** Rafael
- **Branch:** `feat/rafael-api-integration-and-export`
- **Depende de:** `TASK-C1` (pode desenvolver com fixture JSON de `docs/API_CONTRACT.md` antes do merge final de `TASK-C2`)
- **Arquivos alvo:**
  - `mvp/app.js`, `mvp/index.html`, `mvp/subsurface-three.js`
- **Escopo:**
  - Conectar botão `Importar CSV` / botão `Rodar Motor MAPDA (API)` ao endpoint `POST /api/v1/predict` com fallback automático para modo estático offline caso a API local (`:8000`) não esteja rodando (exibindo badge discreto `Modo Offline` vs `Motor Conectado`).
  - Persistir confirmações/rejeições HITL via `POST /api/v1/feedback` (e `localStorage` quando offline).
  - Adicionar filtros na tabela de alvos (score mínimo, litologia, status HITL: Pendentes / Confirmados / Rejeitados) e exportação de relatório HTML/Print-to-PDF com mapa + top alvos + explicação TreeSHAP.
- **Critérios de Aceite (DoD):**
  - Funciona tanto com backend ligado (`uvicorn backend.main:app`) quanto apenas com `npx serve ... mvp` (offline).
  - Exportação de relatório gera documento legível pronto para enviar a um geólogo-chefe.
- **Teste obrigatório no PR:**
  - Testar fluxo completo em modo conectado e modo offline com print no PR + `node --check`.

---

## 5. Onda 2 — Qualidade, Active Learning e Pacote Piloto (Paralela)

### `TASK-C3` — Segurança, Auth JWT/API Key para Piloto + Docker Compose Completo
- **Responsável:** Cauã
- **Branch:** `feat/caua-auth-docker-pilot`
- **Arquivos alvo:** `backend/auth.py`, `Dockerfile`, `docker-compose.yml`, `tests/backend/test_auth_security.py`
- **Escopo:** Proteger endpoints com API Key / JWT por tenant (cada mineradora sob NDA vê apenas seus próprios dados e modelos isolados), rate limit básico, validação estrita contra path traversal/CSV injection e `docker-compose up` subindo PostGIS + FastAPI + Frontend numa tacada só.
- **Teste:** `pytest tests/backend/test_auth_security.py` + `docker compose config`.

### `TASK-G3` — Loop de Active Learning (Retreino com HITL) + Curva de Confiabilidade / Incerteza
- **Responsável:** Gabryel
- **Branch:** `ml/gabryel-active-learning-uncertainty`
- **Arquivos alvo:** `mapda/active_learning.py`, `mapda/calibration.py`, `tests/ml/test_active_learning.py`
- **Escopo:** Consumir decisões HITL confirmadas/rejeitadas pelo geólogo para recalibrar pesos do ensemble e gerar coluna `uncertainty` (entropia / variância entre XGBoost, HistGB e RandomForest) destacando exatamente onde o modelo tem alta incerteza (candidatos a amostragem adicional).
- **Teste:** `pytest tests/ml/test_active_learning.py` comprovando melhora ou preservação do Recall@Top20 após simulação de feedback.

### `TASK-R3` — Camada 3D de Incerteza, Satélite no Topo do Bloco 3D, Cross-Section & Modo Apresentação
- **Responsável:** Rafael
- **Branch:** `feat/rafael-3d-cross-section-pitch-mode`
- **Arquivos alvo:** `mvp/subsurface-three.js`, `mvp/app.js`, `mvp/index.html`
- **Escopo:**
  - Projetar textura de mapa/satélite real (alinhada à bounding box WGS84 com proporção geográfica correta) no plano superior (`createSurface()`) do `Subsolo 3D`, conectando visualmente a superfície real às camadas abaixo — mantendo aviso explícito de que as camadas inferiores são projeção de score/incerteza até haver geofísica/sondagem em profundidade.
  - Adicionar plano de corte vertical interativo (`Cross-Section`) no `Subsolo 3D`, toggle de visualização de Incerteza vs Score e modo **Apresentação (tela cheia limpa)** para usar em reuniões em Crixás/investidores.
- **Teste:** Print comparativo do plano de corte 3D + textura de satélite alinhada + teste manual de FPS/interação suave + `node --check`.

---

## 5.1 Onda 2 — Itens vindos do comparativo com a MINML ([`COMPARATIVO_MINML.md`](COMPARATIVO_MINML.md))

### `TASK-C4` — Exportação GIS (GeoPackage / GeoJSON / Shapefile)
- **Responsável:** Cauã | **Branch:** `feat/caua-gis-export` | **Depende de:** `TASK-C1`
- **Arquivos alvo:** `backend/routers/export.py`, `tests/backend/test_gis_export.py`
- **Escopo:** endpoint `GET /api/v1/export?format=gpkg|geojson|shp` com alvos, score, fatores SHAP e status HITL, em WGS84 (EPSG:4326) e opção SIRGAS 2000.
- **DoD:** arquivo abre no QGIS com os atributos corretos.
- **Teste:** `.\.venv\Scripts\python.exe -m pytest tests/backend/test_gis_export.py -v`

### `TASK-G4` — Métrica de validação no formato de mercado (percentil / quartil)
- **Responsável:** Gabryel | **Branch:** `ml/gabryel-percentile-validation` | **Depende de:** `TASK-G1`
- **Arquivos alvo:** `mapda/metrics.py`, `tests/ml/test_percentile_metrics.py`
- **Escopo:** calcular a fração das ocorrências conhecidas que caem no quartil superior e o percentil de cada alvo, no teste cego de Crixás, e gerar a tabela para o pitch.
- **Teste:** `.\.venv\Scripts\python.exe -m pytest tests/ml/test_percentile_metrics.py -v`

### `TASK-R4` — Coordenadas na Tabela, Alerta de Dado Zerado, Exportação KML/GIS & Percentil
- **Responsável:** Rafael | **Branch:** `feat/rafael-gis-export-ui` | **Depende de:** `TASK-C4` e `TASK-G4` (a parte de `.kml` offline + coluna `Lat, Lon` + alerta de dado zerado pode ser feita antes, independente do backend)
- **Arquivos alvo:** `mvp/app.js`, `mvp/modules/data-parser.js`, `mvp/index.html`
- **Escopo:**
  - Exibir `Lat, Lon` com cópia rápida direto na tabela de alvos (`renderTargets`) e no modal de relatório.
  - Mostrar badge de alerta quando uma amostra tiver variáveis geoquímicas zeradas/ausentes (ex.: `Fe = 0.0` e `Mn = 0` em Serra do Cotovelo) para evitar falso senso de certeza.
  - Botão **Exportar KML (Google Earth)** e **Exportar GIS (GeoJSON/GeoPackage)** usando os alvos ativos/filtrados + coluna de percentil quando disponível.
- **DoD:** botão baixa `.kml` (abre no Google Earth) e `.geojson`/`.gpkg` (modo conectado ou fallback offline); `node --check` passa e há print no PR.

---

## 6. Resumo Rápido: O que cada um puxa AGORA

1. **Cauã:** cria `feat/caua-fastapi-contract` -> escreve `docs/API_CONTRACT.md` + `backend/` (`TASK-C1`).
2. **Gabryel:** cria `ml/gabryel-mapda-tests` -> modulariza `mapda/` + `xai/` + testes de regressão Crixás (`TASK-G1`).
3. **Rafael:** `TASK-R1` concluída (PR #3). Próximo passo imediato: puxar a `main` atualizada e escolher entre `TASK-R4` (parte offline: `Lat/Lon` na tabela + alerta de dado zerado + exportar `.kml`/GeoJSON) ou aguardar `TASK-C1` para `TASK-R2`, ou já atacar `TASK-R3` (satélite no topo do `Subsolo 3D` + Cross-Section).

**Regra de Ouro:** ninguém faz `git push origin main` direto e ninguém edita fora das próprias pastas sem combinar no PR antes.
