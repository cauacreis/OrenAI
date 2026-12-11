---
description: Diretrizes permanentes da OrenAI para comentários no código, sincronização automática de documentação e travas técnicas.
---

# AGENTS.md — Regras Permanentes de Engenharia (OrenAI)

Este arquivo é lido automaticamente por agentes de IA (Antigravity, Codex, Cursor, Windsurf, Copilot e Claude Code) antes de qualquer alteração neste repositório. **Execute todas as regras abaixo sem esperar o usuário pedir.**

---

## 1. Documentação e Comentários Automáticos (Obrigatório em Toda Tarefa)

Sempre que criar ou modificar código neste projeto:

1. **Comentários no código explicam o *porquê* (nunca repetem o *quê*):**
   - **Python (`backend/`, `agents/`, `mapda/`, `xai/`, `scripts/`):** toda nova função, classe ou método público deve ter docstring concisa descrevendo responsabilidade, entradas/saídas relevantes e efeitos colaterais. Preserve docstrings e comentários existentes não relacionados à sua mudança.
   - **JavaScript (`mvp/app.js`, `mvp/subsurface-three.js`, `mvp/modules/*.js`):** toda função exportada ou fluxo não trivial deve ter comentário/JSDoc curto com contrato de parâmetros/retorno.
   - **Invariantes e regras críticas:** sempre comente *por quê* uma trava existe (ex.: isolamento `RN-003`, prevenção de vazamento espacial no *Spatial Block CV*, tratamento de `<LD`, escaping XSS/CSV, limites de CRS/UTM).

2. **Sincronização automática da documentação técnica (`scripts/sync_docs.py`):**
   - Antes de finalizar qualquer tarefa que crie/altere **endpoints FastAPI**, **schemas Pydantic**, **módulos Python/JS**, **presets CSV** (`mvp/demo-data/`, `data/goias_sgb/processed/`) ou **arquivos de teste** (`tests/`), execute:
     ```powershell
     .\.venv\Scripts\python.exe scripts/sync_docs.py
     ```
     *(Em Linux/macOS ou CI: `python scripts/sync_docs.py`)*
   - Isso atualiza automaticamente:
     - O bloco `<!-- AUTO-SYNC:OPENAPI:START --> ... <!-- AUTO-SYNC:OPENAPI:END -->` em `docs/API_CONTRACT.md` a partir de `create_app().openapi()`.
     - O arquivo `docs/PROJECT_INDEX.md` com o inventário vivo de endpoints, schemas, módulos (usando a 1ª linha da docstring/cabeçalho de cada arquivo), presets e suítes de teste.
   - Nunca edite manualmente dentro de blocos `<!-- AUTO-SYNC:... -->`; altere a docstring/schema no código-fonte e rode `scripts/sync_docs.py`.

3. **Documentação conceitual manual quando aplicável:**
   - Mudou regras de negócio, variáveis de ambiente, arquitetura ou status de sprint? Atualize no mesmo PR a seção humana correspondente em `docs/API_CONTRACT.md`, `docs/ARCHITECTURE.md`, `docs/SPRINT_TASKS_3_DEVS.md` ou `CONTRIBUTING.md`.

4. **Check obrigatório antes de commitar / abrir PR:**
   - Rode e garanta saída zero em:
     ```powershell
     .\.venv\Scripts\python.exe scripts/sync_docs.py --check
     ```
   - O CI (`.github/workflows/ci.yml`) bloqueia PRs cujo código divergiu da documentação gerada.

---

## 2. Travas Invioláveis da OrenAI

- **GitHub Flow (`CONTRIBUTING.md`):** proibido `push` direto na `main`. Trabalhe sempre em branch própria (`feat/<dono>-*`, `ml/<dono>-*`, `fix/<dono>-*`, `qa/<dono>-*`, `docs/<dono>-*`).
- **Frontend único em `mvp/`:** toda alteração de UI vai em `mvp/`. **Nunca edite manualmente** `Modelo De MVP/extracted_mvp/`.
- **ML & Regras de Ouro:**
  - `RN-001` (HITL): a IA ranqueia e explica; o geólogo humano decide.
  - `RN-002` (XAI): toda predição precisa de explicabilidade (`TreeSHAP`).
  - `RN-003` (Silos): nunca misturar pesos ou amostras de treino entre commodities diferentes.
  - **Anti-leakage:** proibido split aleatório em dados geoespaciais; usar *Spatial Block CV* / *GroupKFold*.
- **Transparência & UI (`mvp/`):** otimizações técnicas (hashes, cache, compressão, sanitização) acontecem nos bastidores sem jargão exibido ao usuário final.
- **Segurança & tamanho:** nunca commitar `.env`, chaves reais, dados privados sob NDA ou arquivos > 25 MB (caches pesados ficam em `scratch/`).

---

## 3. Verificação Padrão Antes de Concluir

- **Python / Backend / ML / Scripts:** `.\.venv\Scripts\pytest.exe -v` e `python -m compileall -q backend agents mapda xai scripts tests`.
- **Frontend (`mvp/`):** `node --check` nos JS modificados + `node tests/frontend/task_r2_smoke.mjs` até `task_r6_smoke.mjs`.
- **Documentação:** `.\.venv\Scripts\python.exe scripts/sync_docs.py --check`.
