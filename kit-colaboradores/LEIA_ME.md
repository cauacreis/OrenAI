# Kit de Skills e Plugins — Colaboradores OrenAI

Pasta limpa para compartilhar com **Rafael** e **Gabryel** (sem dados pessoais, tokens ou caminhos locais).

---

## 1. O que instalar direto no Marketplace (Plugins)

Não precisa copiar arquivos para estes — basta instalar na aba de Plugins do Antigravity:

- **`chrome-devtools-plugin`** *(Recomendado para Rafael)*: permite ao agente abrir `http://localhost:8787/`, inspecionar erros de console, medir performance/memory leak no Three.js (`Subsolo 3D`) e tirar prints de validação para o PR.
- **`modern-web-guidance-plugin`** *(Recomendado para Rafael)*: boas práticas atuais de HTML/CSS/JS/WebGL para `mvp/`.

---

## 2. Skills incluídas em `skills/` (copiar manualmente)

Copie as pastas desejadas de `skills/` para o seu diretório global de skills:

- **Windows (PowerShell):** `%USERPROFILE%\.gemini\config\skills\`
- **macOS / Linux:** `~/.gemini/config/skills/`

*(Alternativa: se preferir escopo só do projeto, consulte as instruções do seu ambiente para pasta `.agents/skills/`.)*

### Quem usa o quê

| Skill | Indicada para | Uso no OrenAI |
| :--- | :--- | :--- |
| `3d-web-experience` | **Rafael** | Evolução do `mvp/subsurface-three.js` (Three.js, câmera, Cross-Section 3D na `TASK-R3`) |
| `unslop` | **Rafael** | Manter UI do `mvp/` com cara de software técnico profissional, sem estética genérica de IA |
| `frontend-design` | **Rafael** | Organização visual da `Superfície 2D` e `Subsolo 3D` |
| `fullstack-security-guardian` | **Cauã / Backend** | Hardening de API FastAPI, CORS, upload seguro de CSV e isolamento multi-tenant (`TASK-C3`) |
| `security-audit` | **Todos (antes de piloto)** | Checklist defensivo antes de receber dados reais de mineradoras sob NDA |

> **Nota para Gabryel (ML / MAPDA):** não há skill específica de GeoPandas/XGBoost/TreeSHAP neste pacote. O maior ganho de contexto vem de mandar seu agente ler `CONTRIBUTING.md`, `docs/SPRINT_TASKS_3_DEVS.md` e `experiments/train_orenai_goias_gold_model.py` antes de criar qualquer código.

---

## 3. Como começar no repositório OrenAI

1. Atualize a `main`:
   ```bash
   git checkout main
   git pull origin main
   ```
2. Leia `CONTRIBUTING.md` e a sua task em `docs/SPRINT_TASKS_3_DEVS.md`.
3. Crie sua branch da **Onda 0** (`ml/gabryel-mapda-tests` ou `feat/rafael-leaflet-2d-layer`).
4. Na primeira mensagem para o seu agente de IA, envie:
   > *"Leia `CONTRIBUTING.md` e minha task em `docs/SPRINT_TASKS_3_DEVS.md` antes de editar qualquer arquivo."*
