# Guia de Contribuição e Fluxo de Trabalho — OrenAI

Este repositório é mantido por **3 desenvolvedores principais** atuando em paralelo (inclusive com apoio de agentes de IA). Para evitar conflitos de merge, regressões visuais e retrabalho, **todas as regras abaixo são obrigatórias**.

---

## 1. Modelo de Branches (GitHub Flow)

Não usamos branch `develop` intermediária. Todo trabalho sai da **`main`** e volta para a **`main`** exclusivamente via **Pull Request (PR)**.

- **`main`**: Branch protegida e sempre executável/demonstrável. **Proibido fazer push direto na `main`** para features ou correções de código.
- **Branches de trabalho (curtas, 1 task por branch):**
  - `feat/<dono>-<escopo>` — Nova funcionalidade (ex.: `feat/caua-api-contract`, `feat/rafael-shap-drawer`)
  - `ml/<dono>-<escopo>` — Experimentos, treino ou calibração de modelos (ex.: `ml/gabryel-cobre-carajas`)
  - `fix/<dono>-<escopo>` — Correção de bug (ex.: `fix/rafael-3d-raycaster`)
  - `docs/<dono>-<escopo>` — Documentação (ex.: `docs/caua-api-specs`)

### Fluxo Padrão de uma Task
```bash
git checkout main
git pull origin main
git checkout -b feat/<seu-nome>-<nome-da-task>

# ... implementar e rodar todos os testes obrigatórios ...

git fetch origin
git rebase origin/main   # resolve conflitos localmente antes de abrir PR
git push -u origin feat/<seu-nome>-<nome-da-task>
```
Depois, abra o **Pull Request** no GitHub preenchendo o template padrão e solicite **1 aprovação** de outro integrante da equipe.

---

## 2. Divisão de Diretórios (Regra Anti-Conflito)

Para que os 4 trabalhem em paralelo sem sobrescrever o código um do outro:

| Responsável | Áreas / Pastas Sob Sua Responsabilidade | Prefixo de Branch | Arquivos Compartilhados (Avisar Antes) |
| :--- | :--- | :--- | :--- |
| **Cauã Felype** *(Tech Lead / Backend / MAS)* | `backend/`, `agents/`, `tests/backend/`, `.github/`, `docs/ARCHITECTURE.md` | `feat/caua-*`, `fix/caua-*` | `README.md`, `docs/API_CONTRACT.md` |
| **Gabryel Rodrigues** *(ML / MAPDA / XAI)* | `experiments/`, `mapda/`, `xai/`, `tests/ml/`, `notebooks/` | `ml/gabryel-*`, `fix/gabryel-*` | `mvp/demo-data/*.csv`, `data/goias_sgb/` |
| **Rafael Farias** *(Frontend / 2D & 3D / HITL)* | `mvp/`, `frontend/`, `tests/frontend/` | `feat/rafael-*`, `fix/rafael-*` | `docs/API_CONTRACT.md` |
| **Alerrandro** *(QA E2E / Dados SGB / Infra Docker)* | `tests/e2e/`, `tests/integration/`, `data/`, `scripts/`, `infra/` | `qa/alerrandro-*`, `data/alerrandro-*`, `infra/alerrandro-*` | `docker-compose.yml`, `.github/workflows/ci.yml` |

> **Regra da Fonte Única no Protótipo:** A pasta oficial de desenvolvimento web do protótipo é **`mvp/`**. **Não edite manualmente `Modelo De MVP/extracted_mvp/`** durante a sprint — a sincronização da pasta de envio só é feita no fechamento de marco/release.

---

## 3. Padrão de Commits

Use **Conventional Commits** em português ou inglês, curtos e descritivos:
- `feat(backend): adiciona endpoint /api/v1/analyze com validacao Pydantic`
- `ml(mapda): treina subagente cobre com dados CPRM e TreeSHAP`
- `ui(3d): implementa selecao de alvo via Raycaster no Three.js`
- `fix(mvp): corrige sobreposicao de rotulos no mapa 2D`
- `test(xai): adiciona testes unitarios do modulo SHAP`
- `docs(sprint): atualiza contrato de API e criterios de aceite`

---

## 4. Regras de Teste Obrigatórias Antes de Abrir PR

Nenhum PR deve ser aprovado se não cumprir os testes correspondentes à área alterada:

### A. Backend / Python / Machine Learning (`backend/`, `agents/`, `experiments/`, `mapda/`)
1. **Compilação / Sintaxe:** `python -m compileall -q backend experiments` (zero erros).
2. **Testes Automatizados (`pytest`):** rodar `pytest` na raiz e anexar o resultado no PR.
3. **Integridade Científica (ML):**
   - Proibido usar split aleatório simples em dados geoespaciais sem validação espacial (*Spatial Block CV* ou *GroupKFold* por campanha).
   - Toda métrica reportada no PR (`ROC-AUC`, `PR-AUC`, `Top-20`) deve indicar claramente o dataset, o número de amostras e a taxa base.
   - Proibido misturar pesos ou bases de treino entre commodities (Regra de Ouro `RN-003`).

### B. Frontend / MVP Web (`mvp/`, `frontend/`)
1. **Sintaxe JS:** `node --check mvp/app.js` e `node --check mvp/subsurface-three.js` (zero erros).
2. **Teste Visual Real no Navegador:**
   - Subir localmente (`npx serve --no-port-switching -l 8787 mvp`).
   - Testar os presets (`Modelo Crixás (MAPDA)`, `Crixás ANM/SGB`, `Faixa Goiás (SGB)`) e o fluxo **`Importar CSV`**.
   - Validar ambas as vistas (**`Superficie 2D`** e **`Subsolo 3D`**) e interação **HITL** (confirmar/rejeitar alvo).
   - Confirmar **0 erros no Console do navegador** e anexar **print de tela** no PR sempre que houver mudança visual.

### C. Segurança e Limpeza do Repositório
- **Zero segredos:** nunca commitar `.env`, chaves de API, senhas ou dados privados de mineradoras sob NDA.
- **Zero arquivos brutos pesados:** shapefiles/ZIPs/PDFs brutos de cache devem ficar em `scratch/` (ignorado pelo `.gitignore`). Não subir arquivos individuais >25 MB.

---

## 5. Critérios de Revisão de PR (Code Review)

1. O PR resolve **1 única task** (PRs gigantes com 20+ arquivos sem necessidade devem ser divididos).
2. O template do PR está 100% preenchido, com comandos de teste e evidências (logs ou screenshots).
3. O CI automático do GitHub Actions (`.github/workflows/ci.yml`) passou verde.
4. Pelo menos **1 outro membro da equipe** revisou e aprovou o PR.
