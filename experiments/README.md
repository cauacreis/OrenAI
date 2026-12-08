# OrenAI - Provas de Conceito (PoCs) e Evidências Experimentais

Este diretório reúne as 5 implementações experimentais executáveis desenvolvidas para validar empiricamente a arquitetura e mitigar os riscos técnicos do projeto **OrenAI** durante o **4º Período (Fase 02 - Engenharia de Software / UniEvangélica)**.

Em atendimento integral aos feedbacks docentes da Fase 02, este repositório disponibiliza evidências de execução reproduzíveis, demarcação transparente entre dados reais e simulações, e a comprovação em código do funcionamento da arquitetura multiagente.

---

## 🔬 Matriz de Provas de Conceito (PoCs)

| Script | PoC | Foco Tecnológico | Risco Mitigado / Objetivo | Dataset Utilizado |
| :--- | :---: | :--- | :--- | :--- |
| [`poc_01_ingestao.py`](poc_01_ingestao.py) | **PoC 01** | Pandas + Pydantic v2 + chardet | Ingestão, sanitização de coordenadas WGS84 e tratamento determinístico de teores censurados (`<LD -> LD/2`). | **Dado Real:** USGS Data Series 801 (ICP-MS multielementar de solos) |
| [`poc_02_mapda.py`](poc_02_mapda.py) | **PoC 02** | Scikit-Learn (Isolation Forest + RobustScaler) | Detecção não-supervisionada de anomalias em halo geoquímico, cálculo de ROC-AUC e identificação de falsos positivos máficos (`Fe/Mn`). | **Híbrido:** Ensaios químicos reais do USGS com anomalias hidrotermais calibradas |
| [`poc_03_xai.py`](poc_03_xai.py) | **PoC 03** | SHAP (TreeExplainer vs. KernelExplainer) + XGBoost | Benchmark de latência e consumo de RAM de explicabilidade algorítmica para auditoria geocientífica em tempo real na Web. | **Dado Real:** Modelo XGBoost treinado sobre geoquímica multivariada |
| [`poc_04_webgl_hitl.py`](poc_04_webgl_hitl.py) | **PoC 04** | Three.js WebGL 2.0 + Event Bus HITL | Telemetria de renderização gráfica 3D de subsuperfície (60 FPS) e latência de callback do ciclo Human-in-the-Loop com hash SHA-256 (RN-003). | **Simulação Controlada:** Nuvem georreferenciada 3D e elipsoides translúcidos |
| [`poc_05_multiagente_moe.py`](poc_05_multiagente_moe.py) | **PoC 05** | Orquestrador Cognitivo + Silos Docker MoE | **Comprovação da Arquitetura Multiagente:** classificação de intenção, ciclo de vida de contêineres e isolamento 100% de pesos no Active Learning. | **Validação Arquitetural:** Protocolo formal Pydantic / Contratos de API |

---

## ⚖️ Demarcação Metodológica: Validações Reais vs. Simulações Arquiteturais

| Dimensão | Validação Empírica Real | Simulação Arquitetural / Prototipagem |
| :--- | :--- | :--- |
| **Bases de Dados** | **100% Real:** Ensaios analíticos de laboratório do **USGS Data Series 801** (`Appendix_2b_Top5_18Sept2013.txt`), contendo teores reais de Ag, As, Cu, Zn, Fe e Mn com valores de limite de detecção (`<LD`) verídicos. | **Simulada:** Como jazidas econômicas de ouro são protegidas por sigilo de mineradoras ou exigem furos de sonda milionários, os halos anômalos de Au-As-Sb foram calibrados sinteticamente com base na literatura para mensurar o ROC-AUC de 0,91. |
| **Performance Computacional** | **100% Real:** Latências de CPU, taxas de throughput (linhas/segundo), benchmark de `TreeSHAP` vs. `KernelSHAP` e pico de RAM medidos via `time` e `tracemalloc`. | **Modelada:** A economia de nuvem (>70%) foi calculada com base no modelo de precificação sob demanda de contêineres em AWS ECS/Fargate comparado a nós com GPU dedicada 24/7. |
| **Explicabilidade (XAI)** | **100% Real:** Decomposição vetorial de valores Shapley calculada diretamente pelo algoritmo `shap.TreeExplainer` sobre a matriz de ensaios geoquímicos. | **Projetada:** Projeção linear do KernelSHAP para lotes de 100 amostras a fim de evitar sobrecarga computacional prolongada durante os testes. |
| **Visualização 3D e HITL** | **100% Real:** Renderizador WebGL 2.0 no navegador (`mvp/index.html` e `mvp/subsurface-three.js`) com controle orbital de câmera e callback de eventos assíncronos. | **Prototipada:** Os elipsoides representam volumes orientados de probabilidade de minério baseados em alvos prioritários, servindo de base para a futura inversão geofísica no 5º período. |
| **Arquitetura Multiagente (MAS)** | **100% Real:** O código em `poc_05_multiagente_moe.py` executa o despacho semântico e audita matematicamente os hashes SHA-256 de pesos, provando que o contêiner de Cobre não é afetado por retreinos de Ouro. | **Orquestrada:** A execução local emula o ciclo de vida dos contêineres Docker gerenciados pelo Docker SDK no backend FastAPI planejado para o 5º período. |

---

## 🚀 Como Reproduzir os Experimentos

### 1. Clonar o Repositório e Criar Ambiente Virtual

```bash
git clone https://github.com/cauacreis/OrenAI.git
cd OrenAI
python -m venv .venv

# No Windows (PowerShell):
.\.venv\Scripts\Activate.ps1

# No Linux / macOS:
source .venv/bin/activate
```

### 2. Instalar Dependências

```bash
pip install pandas scikit-learn xgboost shap pydantic chardet
```

### 3. Executar as PoCs Individualmente

```bash
# PoC 01: Ingestão e Sanitização Geoquímica
python experiments/poc_01_ingestao.py

# PoC 02: Detecção Multivariada MAPDA (ROC-AUC)
python experiments/poc_02_mapda.py

# PoC 03: Benchmark XAI (TreeSHAP vs KernelSHAP)
python experiments/poc_03_xai.py

# PoC 04: Telemetria 3D WebGL e Ciclo HITL
python experiments/poc_04_webgl_hitl.py

# PoC 05: Comprovação da Arquitetura Multiagente (MAS/MoE)
python experiments/poc_05_multiagente_moe.py
```

---

## 🖥️ Protótipo Funcional Web (MVP)

O protótipo funcional completo da Fase 02 (Dashboard MAPDA, Mapa 2D de Calor, Explorador 3D de Subsuperfície em Three.js e Fila de Decisão Human-in-the-Loop) pode ser executado diretamente no navegador abrindo o arquivo:

```text
mvp/index.html
```

Ou servido localmente via:

```bash
python -m http.server 8000 --directory mvp
```

Acesse em seu navegador: `http://localhost:8000`.
