# OrenAI — Guia Prático de Demonstração (Crixás/GO), Resultados do Modelo e Próximos Passos

Este documento consolida o guia operacional para rodar o protótipo web com dados reais de **Crixás (GO)**, o roteiro de apresentação comercial para mineradoras e investidores, as métricas reais obtidas na validação espacial cega e o plano de próximos passos.

---

## 1. Como Rodar e Testar o MVP no Navegador

O protótipo web ([`mvp/`](../mvp/)) é estático e roda localmente sem alterar outras portas em uso (como a porta `3000`):

```powershell
# Na raiz do repositório OrenAI:
npx serve --no-port-switching -l 8787 mvp
```

*(Alternativa via Python: `python -m http.server 8787 --directory mvp`)*

### Links de Acesso
- **Painel Principal (2D, Tabela HITL e Drivers):** `http://localhost:8787/`
- **Visualização 3D Direta do Subsolo:** `http://localhost:8787/#subsurface`

### Roteiro Rápido de Teste na Tela
1. Clique em **`Modelo Crixás (MAPDA)`** no canto superior direito para carregar as 250 principais predições geradas pelo modelo multimodal em Crixás ([`orenai-crixas-modelo-predicoes-real.csv`](../mvp/demo-data/orenai-crixas-modelo-predicoes-real.csv)):
   - Os alvos `40300114` (`Rio Vermelho`, `91%`) e `40300115` (`Rio Vermelho`, `91%`) aparecem no topo com fatores **TreeSHAP** (`has_bif_ferro / Arqueano / Greenstone`).
2. Clique em **`Subsolo 3D`** (ou acesse `#subsurface`) e use o mouse para girar e dar zoom:
   - Observe os 2 aglomerados espaciais distintos, os anéis de projeção na superfície, a malha completa de pontos do levantamento, os badges sem sobreposição e a escala de profundidade (`0 m` a `-450 m`).
3. Alterne as camadas entre **`Score`**, **`Geoquimica`** e **`Risco`**.
4. Na tabela **Alvos prioritários por amostra**, clique em confirmar (✔️), rejeitar (❌) ou pendente (⏱️) para testar o fluxo **Human-in-the-Loop (HITL)** (as cores dos marcadores no 2D e 3D atualizam em tempo real).
5. Clique em **`Crixás ANM/SGB`** ([`orenai-crixas-anm-sgb-real.csv`](../mvp/demo-data/orenai-crixas-anm-sgb-real.csv)) para visualizar os títulos minerários reais da ANM e ocorrências do SGB em Crixás (*Mineração Serra Grande S/A*, *Pilar de Goiás Desenvolvimento Mineral*, *Mina Inglesa*, *Meia Pataca*, *Mina III*).
6. Clique em **`Faixa Goiás (SGB)`** ([`orenai-goias-crixas-belt-real.csv`](../mvp/demo-data/orenai-goias-crixas-belt-real.csv)) para explorar amostras geoquímicas multielementares de rocha, sedimento e concentrado de bateia da faixa adjacente (*Rio das Almas* / *Oeste de Goiás*).

---

## 2. Resultados Reais Medidos (Auditoria Sem Vazamento)

O pipeline em [`experiments/train_orenai_goias_gold_model.py`](../experiments/train_orenai_goias_gold_model.py) integra dados oficiais e públicos do **SGB/CPRM (`sig_goias.zip`)** e **ANM SIGMINE (`GO.zip`)**:
- **27.347 amostras geoquímicas reais** em Goiás (`4.078` a ≤5 km de ocorrências/lavras de Ouro), sendo **2.753 amostras dentro de Crixás** (`384` positivas, taxa base de `13,9%`).
- **6.695 polígonos litológicos** (`goias_lito.shp`) + **7.111 falhas e zonas de cisalhamento** (`goias _estrut.shp`).
- **51 features multimodais:** geoquímica normalizada por campanha (`FONTE`) e por classe litológica + distância a falhas, zonas de cisalhamento e Greenstone Belts + densidade estrutural + éon geológico e presença de BIF/xisto/metavulcânica.

### Protocolo 1 — Validação Espacial Cega em Crixás
*(Treino com `24.594` amostras **fora** de Crixás; teste **100% cego** nas `2.753` amostras de Crixás)*

| Modelo | ROC-AUC | PR-AUC | Top 20 (Lift) | Top 50 (Lift) | Top 100 (Lift) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **MAPDA Stacking Ensemble** *(XGB + HistGB + RF)* | **0,6681** | **0,2840** | **17 / 20** (`85%` · **6,09x**) | **38 / 50** (`76%` · **5,45x**) | **50 / 100** (`50%` · **3,58x**) |
| **HistGradientBoosting** | 0,6535 | 0,2754 | **18 / 20** (`90%` · **6,45x**) | **39 / 50** (`78%` · **5,59x**) | **51 / 100** (`51%` · **3,66x**) |
| **XGBoost Regularizado** | 0,6613 | 0,2733 | 16 / 20 (`80%` · 5,74x) | 35 / 50 (`70%` · 5,02x) | 45 / 100 (`45%` · 3,23x) |
| **RandomForest Balanceado** | **0,7228** | 0,2620 | 6 / 20 (`30%` · 2,15x) | 13 / 50 (`26%` · 1,86x) | 26 / 100 (`26%` · 1,86x) |

- **Validação estadual (`Spatial Block 5-Fold CV` em Goiás, `n = 27.347`):** `ROC-AUC = 0,6740` | `PR-AUC = 0,2147`.
- **Re-descoberta real no Top 10 cego de Crixás:** **7 dos Top 10** ficam a menos de 5 km de minas/ocorrências reais de ouro (`40300115` a **0,22 km**, `CX-S-AJ-100` a **0,46 km**, `40300114` a **0,73 km**).
- **Achado de integridade científica (`poc_06_goias_crixas_real.py`):** splits aleatórios ingênuos em geoquímica regional inflam o ROC-AUC (ex.: `0,8931`) por vazamento de limite de detecção (`<LD`) entre campanhas; a normalização por campanha/litologia e o split espacial cego eliminam essa ilusão.

---

## 3. Roteiro Executivo de 3 Minutos (Crixás e Investidores)

1. **Dor Real e Custo de Capital (30s):**
   > *"Exploração greenfield queima mais de US$ 12 bilhões ao ano no mundo com quase 99% de furos estéreis, cada um custando acima de US$ 100 mil. Softwares tradicionais não ranqueiam alvos antes da sonda, e IAs comuns viram caixa-preta que nenhum geólogo assina."*
2. **Prova Cega com Dados Reais de Goiás e Crixás (60s):**
   > *"Treinamos o motor multimodal da OrenAI (`XGBoost + HistGradientBoosting + RandomForest`) em 24.594 amostras fora de Crixás, integrando geoquímica, 6.695 polígonos litológicos e 7.111 falhas estruturais — sem mostrar uma única amostra de Crixás no treino. No teste 100% cego sobre 2.753 pontos de Crixás, o modelo acertou **17 dos Top 20 alvos (85% — 6,09x melhor que o acaso)**, cravando pontos a **0,22 km**, **0,46 km** e **0,73 km** de minas e ocorrências reais de ouro."*
3. **Explicabilidade TreeSHAP + Soberania Humana HITL (45s):**
   > *(Mostrar a tela `Modelo Crixás (MAPDA)` e `Subsolo 3D`)*  
   > *"O modelo não cospe um número mágico: o TreeSHAP mostra exatamente os fatores que explicam cada alvo (`has_bif_ferro / Arqueano / Greenstone` na unidade Rio Vermelho) e separa zonas candidatas como Serra do Cotovelo para o geólogo validar ou rejeitar na fila HITL."*
4. **Proposta de Piloto Sob NDA (45s):**
   > *"Com dados públicos regionais de escala 1:500.000 já provamos 6x de ganho de priorização. O próximo passo do piloto é rodar esse mesmo motor nos dados privados de detalhe de vocês — malha de solo em `ppb`, testemunhos de sondagem e aerogeofísica local — sob NDA e dentro da infraestrutura segura do cliente."*

---

## 4. Como Ingerir Novos Dados ou Usar o Google Colab Pro

- **Teste visual rápido no navegador:** basta clicar em **`Importar CSV`** no MVP ([`http://localhost:8787/`](http://localhost:8787/)) com qualquer CSV contendo `latitude`, `longitude` e colunas geoquímicas (`au_ppb`, `as_mgkg`, `cu_mgkg`, `zn_mgkg`, `pb_mgkg`, `ni_mgkg`, `co_mgkg`, `fe_pct`, `mn_mgkg`). O sistema projeta automaticamente no 2D e 3D.
- **Re-treinamento na nuvem (Colab Pro):** abra [`experiments/OrenAI_Goias_Crixas_Colab.ipynb`](../experiments/OrenAI_Goias_Crixas_Colab.ipynb) no Google Colab:
  - **CPU padrão:** suficiente para todo o pipeline tabular + espacial (`STRtree`), executando em menos de 1 minuto sem consumir *Compute Units* de GPU.
  - **GPU `L4` / `A100 High-RAM` (~53–83+ GiB RAM):** reservar estritamente para quando acoplar rasters pesados (`Sentinel-2` multiespectral e GeoTIFFs aerogeofísicos de alta resolução) na camada espacial CNN/U-Net.

---

## 5. Próximos Passos Priorizados (Roadmap Imediato)

### Curto Prazo (Comercial & Piloto)
- [ ] **Preparar pacote de abordagem para mineradoras da região de Crixás/GO** (com base nos títulos reais mapeados na ANM: *Mineração Serra Grande*, *Pilar de Goiás*, *3D Minerals*, *Amarillo* e *Nexa*).
- [ ] **Estruturar proposta de Piloto sob NDA (30–60 dias):** definir formato de entrega de CSV de solo (`ppb`) + malha aerogeofísica do parceiro para recalibrar o modelo em escala de detalhe (`1:10.000` / `1:25.000`).
- [ ] **Coletar feedback de pelo menos 2 geólogos de exploração** sobre o painel HITL, leitura dos fatores TreeSHAP e utilidade da visualização 3D.

### Médio Prazo (Engenharia — 5º Período)
- [ ] **Acoplar camada espacial (CNN / U-Net):** baixar e processar bandas SWIR/VNIR do *Sentinel-2* e grids aerogeofísicos (magnetometria e gamaespectrometria K/Th/U) sobre o Greenstone Belt de Crixás no Colab Pro.
- [ ] **Backend FastAPI + Orquestrador Multi-Agentes real:** servir o modelo [`orenai_mapda_goias_gold.joblib`](../experiments/models/orenai_mapda_goias_gold.joblib) via endpoint `POST /analyze` consumido diretamente pelo frontend (substituindo a carga estática de CSV no MVP).
- [ ] **Persistência PostgreSQL 16 + PostGIS & Active Learning:** salvar decisões `confirmado`/`rejeitado` dos geólogos em banco relacional 3FN para fechar o ciclo de retreinamento incremental.
- [ ] **Expandir Subagente Especialista Cobre (`Cu`):** replicar o pipeline multimodal na Província Mineral de Carajás (PA) e Arco Magmático de Goiás (Mara Rosa / Chapada).
