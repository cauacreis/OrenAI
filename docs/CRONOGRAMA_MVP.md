# Cronograma e Plano de Execução — OrenAI MVP

> **Nota de transparência:** as estimativas em horas abaixo são **projeções práticas para um time de 4 devs usando agentes de IA** (não medições históricas de entregas anteriores). Com agentes, a geração de código leva minutos, mas o tempo real concentra-se em **revisão de PR, alinhamento de contratos, limpeza de dados geográficos/CSV e testes reais no navegador/QGIS**.

---

## 1. Situação Atual (Linha de Base — Marcos 1 e 2 Concluídos)

| Dev | Concluído na `main` | Próximo Foco Crítico (Onda 3 — Piloto Pago) |
| :--- | :--- | :--- |
| **Cauã** | `TASK-C1` a `C6` concluídas (`/retrain` Active Learning, `project_name`, laudos SHA-256 e integração `mapda`) | Revisar PRs da Onda 3 (`A1/A2`, `G5/G6`, `R5/R6`) e liderar piloto sob NDA |
| **Rafael** | `TASK-R1` a `R4` + datasets SGB/CPRM concluídos: API `:8000`, KML/GIS, Satélite 3D, Cross-Section, Incerteza e Modo Apresentação | `TASK-R5` (coluna Incerteza + presets SGB + Retreinar) e `TASK-R6` (selo SHA-256 + mobile) |
| **Gabryel** | `TASK-G1` a `G4` concluídas: `mapda/`, `xai/`, parser PT-BR/UTM, Sentinel-2, Active Learning, incerteza e métricas percentil/quartil | `TASK-G5` (features espaciais portáteis sem `scratch/`) e `TASK-G6` (benchmark multi-região GO) |
| **Alerrandro** | `TASK-A1` (PR #13) e `TASK-A2` (PR #12) concluídas (`smoke_pilot_e2e.py`, runbook Docker/PostGIS e 5 presets limpos em `data/goias_sgb/processed/`) | Rodar `ORENAI_RUN_LIVE_DOCKER_E2E=1` contra containers PostGIS ao vivo e apoiar testes dos novos PRs |

---

## 2. Resumo dos Marcos de Entrega

| Marco | Escopo Real | Esforço Restante (Time) | Ritmo normal (2–4h/dia) | Ritmo intensivo (fim de semana) |
| :--- | :--- | :---: | :---: | :---: |
| **Marco 1 — MVP Funcional Ponta a Ponta** | Upload CSV real (inclusive UTM/PT-BR) → API + `mapda/` + TreeSHAP → Mapa 2D/3D → HITL persistido → Exportar QGIS/Google Earth/Relatório | **~13h a 19h** *(já descontando `G1` pronta)* | **3 a 4 dias** | **1,5 dia** |
| **Marco 2 — MVP Polido / Comercial** | Bloco 3D com satélite + camadas geológicas em corte + Cross-Section + Incerteza + Active Learning + Sentinel-2 | **~11h a 16h extras** | **+3 a 4 dias** | **+1,5 dia** |

---

## 3. Marco 1 — MVP Funcional (Caminho Crítico para Piloto)

*Corte objetivo: entrega tudo funcionando ponta a ponta com dados reais sem bloquear o piloto por rasters pesados ou 3D avançado.*

### Fase 1 (Dias 1 e 2) — Integração Backend ↔ `mapda/` ↔ Frontend
| Dev | Task | Escopo resumido | Código c/ IA | Debug / Teste / PR | Total estimado |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Gabryel + Cauã** | **Merge `TASK-G1` + Plug API** | Mergear `ml/gabryel-mapda-tests` na `main` e adaptar `predictor.py` para consumir o `DataFrame` de `mapda.inference.predict_samples` | ~0,5h | ~1h *(pytest integrado)* | **1,5h** |
| **Rafael** | **`TASK-R2`** | Conectar `mvp/` na API `:8000` (`API_CONTRACT.md`, `X-API-Key`) com fallback offline + filtros na tabela + exportar relatório | ~1,5h | ~1,5h a 2,5h *(browser online/offline)* | **3h – 4h** |
| **Cauã** | **Docker & Review** | Rodar `docker compose up --build` no PostGIS vivo + revisar PR de `TASK-R2` | ~0,5h | ~1,5h a 2h | **2h – 2,5h** |

**Entrega da Fase 1:** subir CSV pelo MVP no navegador, processar via API Python com `mapda/` real e persistir revisões HITL no banco.

### Fase 2 (Dias 3 e 4) — Dados Reais de Mineradora + Entrega GIS + Métrica de Mercado
| Dev | Task | Escopo resumido | Código c/ IA | Debug / Teste / PR | Total estimado |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Gabryel** | **`TASK-G2` (Parte 1) + `TASK-G4`** | Parser PT-BR (`;`, vírgula decimal, `<5`), conversor **UTM SIRGAS 2000 → WGS84** e métrica **quartil/percentil** *(Sentinel-2 fica para Marco 2)* | ~1,5h | ~2,5h a 3,5h *(validação UTM < 10m + pytest)* | **4h – 5h** |
| **Rafael** | **`TASK-R4`** | Botão **Exportar GIS** (`.geojson`/`.gpkg`/`.shp` da API) + **Exportar `.kml`** offline + coluna de percentil e alerta na tabela | ~1h | ~1,5h a 2h *(validar no QGIS / Google Earth)* | **2,5h – 3h** |
| **Cauã** | **Teste E2E** | Fluxo completo real com API + PostGIS + CSV de Crixás + abertura dos artefatos GIS no QGIS | ~0,5h | ~1,5h a 2h | **2h – 2,5h** |

**Entrega da Fase 2 (Dia 4):** **MVP Funcional pronto para demonstração e piloto sob NDA.**

---

## 4. Marco 2 — MVP Polido / Nível Comercial (Dias 5 a 8)

*Executar somente após o Marco 1 fechado e estável na `main`.*

| Dev | Task | Escopo | Estimativa real | Principal ponto de atrito |
| :--- | :--- | :--- | :---: | :--- |
| **Rafael** | **`TASK-R3`** | Bloco-diagrama 3D com **satélite no topo + camadas em corte nas laterais**, plano `Cross-Section` e **Modo Apresentação** | **4h – 6h** | CORS de tiles no `CanvasTexture` e manter FPS fluido ao orbitar |
| **Gabryel** | **`TASK-G2` (Parte 2) + `TASK-G3`** | Ingestão **Sentinel-2 / SRTM** (STAC) + **Active Learning** com HITL + coluna de **Incerteza** por alvo | **5h – 7h** | Dependências de raster no Windows/Colab e fallback offline |
| **Cauã** | **Integração Final** | Expor coluna `uncertainty` em `docs/API_CONTRACT.md`, `backend/schemas.py` e exportação GIS + revisão de segurança | **2h – 3h** | Retrocompatibilidade com dados antigos sem `uncertainty` |

---

## 5. Onda 3 — Piloto Pago, Multi-Região & Hardening (4 Devs)

*Marcos 1 e 2 já foram concluídos na `main`. A Onda 3 fecha a distância entre protótipo local e produto pronto para rodar piloto pago sob NDA.*

| Dev | Tasks | Escopo resumido | Código c/ IA | Debug / Teste / PR | Total estimado |
| :--- | :--- | :--- | :---: | :---: | :---: |
| **Alerrandro** | **`TASK-A1` + `TASK-A2`** | Subida real `docker compose up --build` no PostGIS + script E2E `smoke_pilot_e2e.py` + auditoria e limpeza dos 12 arquivos em `data/goias_sgb/` | ~1,5h | ~3h a 4h *(containers, CRS e limpeza SGB)* | **4,5h – 5,5h** |
| **Cauã** | **`TASK-C5` + `TASK-C6`** | Endpoint `POST /api/v1/retrain` (Active Learning HITL por tenant) + projetos + laudo imutável SHA-256 (`POST /api/v1/reports/{id}`) | ~1,5h | ~2h a 3h *(pytest + isolamento tenant)* | **3,5h – 4,5h** |
| **Gabryel** | **`TASK-G5` + `TASK-G6`** | Índices espaciais SGB portáteis em `mapda/features.py` sem `scratch/` + benchmark *leave-one-region-out* em Iporá/Pontalina/GO | ~1,5h | ~2,5h a 3,5h *(shapefiles/JSONs reais + pytest)* | **4h – 5h** |
| **Rafael** | **`TASK-R5` + `TASK-R6`** | Coluna/filtro Incerteza na tabela + botão Retreinar + presets Iporá/Pontalina + selo SHA-256 no laudo + responsivo mobile (`<= 720px`) | ~1,5h | ~2h a 3h *(smoke `.mjs` + browser desktop/mobile)* | **3,5h – 4,5h** |

**Prazo realista da Onda 3 (4 devs em paralelo):** **~15,5h a 19,5h totais** (~**2 a 3 dias** no ritmo de 2–4h/dia, ou **1 sábado/domingo focado**).

---

## 6. Regras para Manter o Prazo
1. **1 task por branch/PR**, sempre dentro das pastas do dono ([`CONTRIBUTING.md`](../CONTRIBUTING.md)).
2. **Nunca abrir PR sem rodar o teste local antes** (`pytest` para Python/ML/E2E, `node --check` + `tests/frontend/*.mjs` + print do navegador para UI).
3. **Prioridade comercial acima de feature cosmética:** mesmo durante a Onda 3, a demo com dados reais já está funcional na `main` — não bloqueie conversas com mineradoras esperando a Onda 3 acabar.
