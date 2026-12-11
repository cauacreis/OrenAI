# Cronograma e Plano de Execução — OrenAI MVP

> **Nota de transparência:** as estimativas em horas abaixo são **projeções práticas para um time de 3 devs usando agentes de IA** (não medições históricas de entregas anteriores). Com agentes, a geração de código leva minutos, mas o tempo real concentra-se em **revisão de PR, alinhamento de contratos, limpeza de dados geográficos/CSV e testes reais no navegador/QGIS**.

---

## 1. Situação Atual (Linha de Base)

| Dev | Concluído na `main` | Próximo Foco (Piloto) |
| :--- | :--- | :--- |
| **Cauã** | `TASK-C1` a `C4` concluídas (PR #4) + integração final de `mapda/parsers.py`, `uncertainty` e `percentile` no `backend/` e exportação GIS | Subir `docker compose up --build` quando quiser validar PostGIS ao vivo e liderar piloto sob NDA |
| **Rafael** | `TASK-R1` a `R4` + datasets SGB/CPRM concluídos (PRs #3, #7, #8, #9, #10): API `:8000`, KML/GIS, Satélite 3D, Cross-Section, Incerteza e Modo Apresentação | Ajustes finos de campo pós-piloto |
| **Gabryel** | `TASK-G1` a `G4` concluídas (PRs #5 e #6): `mapda/`, `xai/`, parser PT-BR/UTM, Sentinel-2, Active Learning, incerteza e métricas percentil/quartil | Treinar/adaptar modelo nos dados privados sob NDA assim que o piloto fechar |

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

## 5. Regras para Manter o Prazo
1. **1 task por branch/PR**, sempre dentro das pastas do dono ([`CONTRIBUTING.md`](../CONTRIBUTING.md)).
2. **Nunca abrir PR sem rodar o teste local antes** (`pytest` para Python/ML, `node --check` + print do navegador para UI).
3. **Prioridade comercial acima de feature cosmética:** assim que o **Marco 1** fechar, o foco principal passa a ser rodar piloto com dados reais de uma mineradora em Goiás/Crixás.
