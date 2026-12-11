# Runbook de Operação — Stack Docker + PostGIS (Piloto OrenAI)

Guia operacional oficial para subir, validar ponta a ponta (E2E), fazer backup e diagnosticar o stack containerizado da **OrenAI** (`PostGIS 16 + FastAPI/MAPDA + Nginx MVP`) em ambientes de homologação e piloto comercial sob NDA.

---

## 1. Arquitetura do Stack

```text
  [Geólogo / Navegador]
           │
           ├── HTTP :8787 ──► frontend (nginx:alpine)
           │                    └─ mount RO: ./mvp -> /usr/share/nginx/html
           │
           └── HTTP :8000 ──► backend (python:3.11-slim + uvicorn + MAPDA/TreeSHAP)
                                └─ SQLAlchemy (psycopg2) -> db:5432
                                                              │
                                                              ▼
                                                      db (postgis/postgis:16-3.4-alpine)
                                                        └─ volume persistente: pgdata
```

| Serviço | Imagem / Build | Porta Host → Container | Persistência / Volume | Healthcheck |
| :--- | :--- | :--- | :--- | :--- |
| **`db`** | `postgis/postgis:16-3.4-alpine` | `5432:5432` | Volume nomeado `pgdata` → `/var/lib/postgresql/data` | `pg_isready -U ${POSTGRES_USER:-orenai} -d ${POSTGRES_DB:-orenai_db}` (10s / 5 retries) |
| **`backend`** | `Dockerfile` (`python:3.11-slim`, usuário não-root `orenai`) | `8000:8000` | Dados persistidos em `db` (`DATABASE_URL`); modelo em `/app/experiments/models/` | `GET http://127.0.0.1:8000/health` (30s / start-period 15s) |
| **`frontend`** | `nginx:alpine` | `8787:80` | Bind mount read-only `./mvp:/usr/share/nginx/html:ro` | Validação HTTP `GET http://127.0.0.1:8787/` (espera `200 OK` com marca `OrenAI`) |

---

## 2. Pré-requisitos e Checklist Pré-Piloto (NDA)

### Requisitos de Host
- **Docker Engine** `>= 24.0` (Linux) ou **Docker Desktop** com **WSL 2** (Windows) e **Docker Compose v2** (`docker compose version`).
- **Hardware mínimo recomendado:** 4 vCPUs, 4 GB RAM livres (XGBoost + TreeSHAP + PostGIS) e 5 GB livres em disco.
- **Portas livres no host:** `5432` (PostgreSQL/PostGIS), `8000` (API FastAPI) e `8787` (Frontend Nginx).
- **Python 3.11+** com ambiente virtual `.venv` (para executar `scripts/smoke_pilot_e2e.py` e `pytest`).

### Variáveis de Ambiente (`.env` — NUNCA commitar)

> **ALERTA CRÍTICO DE SEGURANÇA (Achado #7):** no estado atual do repositório, **`.env` e `docker-compose.override.yml` NÃO estão listados no `.gitignore`** (`git check-ignore` retorna saída `1`). **Antes** de criar qualquer arquivo com credenciais reais de piloto NDA:
> 1. Mantenha o `.env` **fora do diretório Git** e passe `docker compose --env-file /caminho/seguro/orenai-piloto.env up -d --build`, **ou**
> 2. Registre `.env` e `docker-compose.override.yml` localmente em `.git/info/exclude` até que o `.gitignore` seja atualizado via PR dedicado.

Exemplo de arquivo de variáveis para piloto real:

```dotenv
# Banco PostgreSQL / PostGIS
POSTGRES_USER=orenai_piloto
POSTGRES_PASSWORD=<SENHA_FORTE_32_CHARS_ALEATORIA>
POSTGRES_DB=orenai_piloto_db

# Autenticação obrigatória da API
ORENAI_AUTH_REQUIRED=true
ORENAI_JWT_SECRET=<SEGREDO_HS256_MINIMO_64_CHARS_HEX>

# Chaves de API dedicadas por cliente sob NDA (JSON válido em linha única)
ORENAI_API_KEYS_JSON={"<CHAVE_CLIENTE_NDA>":{"tenant_id":"cliente-piloto-01","subject":"geo_cliente","role":"geologist"}}

# Origens permitidas no navegador (ajustar para o domínio/IP do piloto)
ORENAI_CORS_ORIGINS=http://localhost:8787,http://127.0.0.1:8787
```

> **REGRA OBRIGATÓRIA PARA PILOTO NDA:**
> - **NUNCA** deixe `ORENAI_JWT_SECRET=change-this-secret-in-production` nem `POSTGRES_PASSWORD=orenai_dev_pass` em produção/piloto.
> - **NUNCA** use as chaves de desenvolvimento (`orenai-dev-crixas-key` / `orenai-dev-goias-key`) em ambiente com dados de mineradora sob NDA.
> - **ATENÇÃO (Achado de Auditoria #3):** no `docker-compose.yml` atual, a variável `ORENAI_API_KEYS_JSON` ainda não está mapeada em `services.backend.environment`. Antes de um piloto real sob NDA, verifique a Seção 6 (Item 3) para aplicar o repasse via `docker-compose.override.yml` ou PR de infraestrutura.

---

## 3. Subida Passo a Passo e Validação de Healthchecks

### 3.1 Validar sintaxe do Compose

```powershell
docker compose config -q
```

*(Código de saída `0` sem mensagens indica YAML e interpolações válidos.)*

### 3.2 Construir imagem e subir os 3 serviços em background

```powershell
docker compose up -d --build
docker compose ps
```

Aguarde `db` atingir estado `(healthy)` e `backend` subir (o `depends_on.db.condition: service_healthy` garante a ordem de subida).

### 3.3 Validar os 3 Healthchecks manualmente

**1) Banco PostGIS (`db`):** *(substitua `-U orenai -d orenai_db` pelos valores de `POSTGRES_USER` e `POSTGRES_DB` definidos no seu `.env` de piloto)*
```powershell
docker compose exec -T db pg_isready -U orenai -d orenai_db
```
Saída esperada: `/var/run/postgresql:5432 - accepting connections`.

**2) Backend FastAPI (`:8000`):**
```powershell
curl.exe -s http://127.0.0.1:8000/health
```
Resposta esperada (`200 OK`):
```json
{
  "status": "ok",
  "service": "orenai-api",
  "version": "1.0.0",
  "model_loaded": true,
  "mapda_package_available": true,
  "auth_required": true
}
```

**3) Frontend Nginx (`:8787`):**
```powershell
curl.exe -I http://127.0.0.1:8787/
```
Resposta esperada: `HTTP/1.1 200 OK` servindo `mvp/index.html`.

---

## 4. Teste E2E Automatizado e Verificação SQL no PostGIS

### 4.1 Smoke E2E completo contra o stack Docker Compose

Executa todas as 7 etapas reais (`pg_isready` → `/health` + frontend `/` → bloqueio `401` + emissão JWT HS256 → `POST /api/v1/predict` com CSV PT-BR `;` + decimal `,` + `<LD` + UTM SIRGAS 2000 → `POST/GET /api/v1/feedback` → download e integridade SQLite/OGC do `.gpkg` EPSG:4674 → emissão + `/verify` SHA-256 do laudo técnico → `docker compose restart backend` + revalidação de persistência pós-restart):

```powershell
docker compose config -q
.\.venv\Scripts\python.exe scripts/smoke_pilot_e2e.py --json-out scratch/smoke_e2e_report.json
# Em piloto com credenciais customizadas no .env:
# .\.venv\Scripts\python.exe scripts/smoke_pilot_e2e.py --postgres-user orenai_piloto --postgres-db orenai_piloto_db --api-key "<CHAVE_CLIENTE_NDA>"
```

**Modo alternativo (contra `uvicorn` + frontend estático local, sem Docker):**
```powershell
.\.venv\Scripts\python.exe scripts/smoke_pilot_e2e.py `
  --backend-url http://127.0.0.1:8000 `
  --frontend-url http://127.0.0.1:8787 `
  --skip-docker-db-check `
  --skip-restart
```

### 4.2 Suíte `pytest` E2E

- **Modo CI / local sem Docker** (sobe `uvicorn` + servidor HTTP estático reais com restart real de processo e valida contrato + `.gpkg`):
  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/e2e/test_docker_pilot_e2e.py -v
  ```
- **Modo ao vivo contra Docker Compose + PostGIS rodando:**
  - **Linux / macOS (bash):**
    ```bash
    ORENAI_E2E_LIVE=1 pytest tests/e2e/test_docker_pilot_e2e.py -v
    ```
  - **Windows (PowerShell):**
    ```powershell
    $env:ORENAI_E2E_LIVE = "1"
    .\.venv\Scripts\python.exe -m pytest tests/e2e/test_docker_pilot_e2e.py -v
    Remove-Item Env:ORENAI_E2E_LIVE
    ```

### 4.3 Verificação SQL direta no PostGIS (`psql`)

Após rodar o smoke E2E, confirme diretamente no PostgreSQL/PostGIS que a extensão espacial está ativa e os registros foram gravados nas tabelas *(ajuste `-U` e `-d` caso use `POSTGRES_USER`/`POSTGRES_DB` customizados do `.env`)*:

```powershell
docker compose exec -T db psql -U orenai -d orenai_db -c "SELECT PostGIS_Full_Version();"
docker compose exec -T db psql -U orenai -d orenai_db -c "
SELECT id, tenant_id, project_name, sample_count, created_at
FROM prediction_runs
ORDER BY created_at DESC
LIMIT 5;
"
docker compose exec -T db psql -U orenai -d orenai_db -c "
SELECT sample_id, status, score, quartile,
       ST_AsText(ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)) AS geom_wkt
FROM prediction_targets
ORDER BY id DESC
LIMIT 5;
"
docker compose exec -T db psql -U orenai -d orenai_db -c "
SELECT id, prediction_id, sample_id, status, geologist_id, created_at
FROM hitl_feedback
ORDER BY id DESC
LIMIT 5;
"
docker compose exec -T db psql -U orenai -d orenai_db -c "
SELECT id, prediction_id, tenant_id, left(sha256_hash, 16) AS sha256_prefix, created_at
FROM report_artifacts
ORDER BY created_at DESC
LIMIT 5;
"
```

---

## 5. Operação: Backup, Restore, Migração e Reset Limpo (`pgdata`)

### 5.1 Backup lógico (`pg_dump` formato customizado comprimido)

```powershell
New-Item -ItemType Directory -Force -Path scratch/backups | Out-Null
$ts = Get-Date -Format "yyyyMMdd_HHmmss"
docker compose exec -T db pg_dump -U orenai -d orenai_db -Fc > "scratch/backups/orenai_pg_$ts.dump"
```

> **Nota PowerShell:** em PowerShell 5.1, o operador `>` recodifica saída binária. Para dumps binários `-Fc` no Windows, gere o arquivo dentro do container e copie com `docker compose cp`:
> ```powershell
> docker compose exec -T db pg_dump -U orenai -d orenai_db -Fc -f /tmp/orenai_backup.dump
> docker compose cp db:/tmp/orenai_backup.dump "scratch/backups/orenai_pg_$ts.dump"
> docker compose exec -T db rm -f /tmp/orenai_backup.dump
> ```

### 5.2 Restore a partir de backup `.dump`

```powershell
docker compose stop backend
docker compose cp "scratch/backups/orenai_pg_<TIMESTAMP>.dump" db:/tmp/orenai_restore.dump
docker compose exec -T db pg_restore -U orenai -d orenai_db --clean --if-exists --no-owner /tmp/orenai_restore.dump
docker compose exec -T db rm -f /tmp/orenai_restore.dump
docker compose start backend
```

### 5.3 Migração manual de volume `pgdata` antigo (Onda 1/2 → Onda 3)

Como `backend/db.py` executa `_ensure_sqlite_columns()` apenas em SQLite e `Base.metadata.create_all()` não altera tabelas PostgreSQL já existentes, volumes `pgdata` criados antes da Onda 3 precisam da migração idempotente abaixo:

```sql
ALTER TABLE prediction_runs    ADD COLUMN IF NOT EXISTS project_name      VARCHAR(120) DEFAULT 'default';
ALTER TABLE prediction_targets ADD COLUMN IF NOT EXISTS percentile        DOUBLE PRECISION DEFAULT 50.0;
ALTER TABLE prediction_targets ADD COLUMN IF NOT EXISTS quartile          VARCHAR(8) DEFAULT 'Q2';
ALTER TABLE prediction_targets ADD COLUMN IF NOT EXISTS uncertainty       DOUBLE PRECISION DEFAULT 0.25;
ALTER TABLE prediction_targets ADD COLUMN IF NOT EXISTS uncertainty_level VARCHAR(16) DEFAULT 'BAIXA';
ALTER TABLE prediction_targets ADD COLUMN IF NOT EXISTS raw_features_json JSON DEFAULT '{}'::json;
```

### 5.4 Reset limpo do ambiente (DESTRÓI todos os dados do volume `pgdata`)

Use **somente** em desenvolvimento/homologação (nunca em piloto ativo sem backup verificado):

```powershell
docker compose down -v
docker compose up -d --build
```

---

## 6. Auditoria Técnica & Troubleshooting Real

Durante a auditoria forense da `TASK-A1` em `Dockerfile`, `docker-compose.yml`, `backend/db.py` e `backend/main.py`, foram identificados **achados concretos** que afetam a subida e segurança do stack. Como esses arquivos pertencem à camada compartilhada/backend, eles estão documentados abaixo com sintomas exatos, workaround imediato e correção recomendada para PR:

### Achados Críticos do Stack Atual

| # | Arquivo / Linha | Problema Verificado | Impacto Real | Workaround / Correção Recomendada |
| :--- | :--- | :--- | :--- | :--- |
| **1** | `Dockerfile:13` | `pip install --no-cache-dir -r /app/backend/requirements.txt psycopg2-binary>=2.9.9` **sem aspas** em `RUN` shell-form (`/bin/sh -c`). | O shell interpreta `>` como redirecionamento de stdout: grava o log do `pip` em `/app/=2.9.9` dentro da imagem e **descarta o pin `>=2.9.9`**. | Colocar aspas: `"psycopg2-binary>=2.9.9"` (ou mover a dependência para `backend/requirements.txt`). |
| **2** | `Dockerfile:1-13` | Imagem base `python:3.11-slim` **não instala `libgomp1`** (GNU OpenMP). | `xgboost>=2.1.0` exige `libgomp.so.1` em runtime no Debian slim → falha no startup/import com `XGBoostError: libgomp.so.1: cannot open shared object file`. | Adicionar antes do `pip install`: `RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*`. |
| **3** | `docker-compose.yml:27-31` | `ORENAI_API_KEYS_JSON` (e `ORENAI_JWT_TTL_SECONDS`, `ORENAI_RATE_LIMIT_PER_MIN`) **não é repassada** ao container `backend`; porta `5432:5432` abre em `0.0.0.0`. | Mesmo com `.env` preenchido, o container ignora `ORENAI_API_KEYS_JSON` e cai em `DEFAULT_DEV_KEYS`; Postgres fica exposto na rede local. | Para piloto imediato, criar `docker-compose.override.yml` protegido em `.git/info/exclude` (ou fora do repo com `-f`) mapeando `ORENAI_API_KEYS_JSON: ${ORENAI_API_KEYS_JSON}` e `127.0.0.1:5432:5432`; corrigir em definitivo no `docker-compose.yml`. |
| **4** | `docker-compose.yml:31` | `ORENAI_CORS_ORIGINS: http://localhost:8787,http://localhost:3000` fixo, omitindo `http://127.0.0.1:8787` e sem `${ORENAI_CORS_ORIGINS:-...}`. | Acessar a UI em `http://127.0.0.1:8787` sofre bloqueio de CORS no navegador (divergente de `backend/config.py:38` e `docs/API_CONTRACT.md:6`). | Usar `http://localhost:8787` no navegador ou sobrescrever `ORENAI_CORS_ORIGINS` via override local. |
| **5** | `backend/requirements.txt:9-10` + `.joblib` | Artefato `experiments/models/orenai_mapda_goias_gold.joblib` foi serializado com **`scikit-learn==1.9.1`** e XGBoost anterior, enquanto `requirements.txt` não fixa teto superior (`scikit-learn>=1.5.0`, `xgboost>=2.1.0`). | No Python 3.12 local (ou build Docker novo), `pip` pode resolver `scikit-learn==1.10.0+` causando `InconsistentVersionWarning` ou falha de desserialização de árvores (`node array dtype`). | Fixar `scikit-learn==1.9.1` no ambiente local/container (ou re-exportar o bundle com `Booster.save_model` + mesma versão do scikit-learn do container Python 3.11). |
| **6** | `backend/db.py:156` & `backend/main.py:42-52` | `create_engine(...)` sem `pool_pre_ping=True`; `_ensure_sqlite_columns` só cobre SQLite; `GET /health` não executa `SELECT 1` no Postgres. | Se o container `db` reiniciar isoladamente, a primeira requisição pode retornar erro de conexão obsoleta; `/health` continua `200 OK` com `db` parado. | Habilitar `pool_pre_ping=True` em `backend/db.py`, adicionar probe `SELECT 1` em `/health` e adotar Alembic para migrações PostgreSQL. |
| **7** | `.gitignore:1-56` | **`.env` e `docker-compose.override.yml` não constam no `.gitignore`** (`git check-ignore` retorna `1`). | Risco alto de commit acidental de `POSTGRES_PASSWORD`, `ORENAI_JWT_SECRET` e `ORENAI_API_KEYS_JSON` de piloto sob NDA (violando `CONTRIBUTING.md`). | Adicionar `.env`, `.env.*` e `docker-compose.override.yml` em PR dedicado no `.gitignore`; enquanto isso, usar `--env-file` fora do repo ou `.git/info/exclude`. |

### Exemplo de `docker-compose.override.yml` local (para pilotos antes do PR de fix)

```yaml
services:
  db:
    ports: !reset
      - "127.0.0.1:5432:5432"
  backend:
    environment:
      ORENAI_API_KEYS_JSON: ${ORENAI_API_KEYS_JSON:-}
      ORENAI_CORS_ORIGINS: ${ORENAI_CORS_ORIGINS:-http://localhost:8787,http://127.0.0.1:8787,http://localhost:3000}
```

### Troubleshooting Rápido (Windows / Linux)

- **Erro `docker: command not found` / Docker Desktop ausente:** instale o Docker Desktop (Windows com WSL 2 habilitado) ou Docker Engine (Linux). Para validar a aplicação sem Docker enquanto isso, suba `uvicorn backend.main:app --port 8000` + `python -m http.server 8787 -d mvp` e execute `scripts/smoke_pilot_e2e.py --skip-docker-db-check --skip-restart`.
- **Conflito de portas (`Bind for 0.0.0.0:5432 / 8000 / 8787 failed`):** verifique processos ocupando a porta no Windows (`netstat -ano | findstr :8000`) ou Linux (`ss -ltnp | grep 8000`) e encerre o serviço conflitante (ex.: PostgreSQL nativo rodando na `5432`).
- **Erro de CORS no navegador ao clicar em "Enviar CSV":** confirme que o endereço aberto na barra do navegador (`http://localhost:8787`) corresponde exatamente a uma origem listada em `ORENAI_CORS_ORIGINS` e que `api-client.js` aponta para `http://localhost:8000` (ou passe `?api=http://SEU_HOST:8000`).
- **Finais de linha CRLF / permissão de volume no Windows:** o `./mvp` é montado somente leitura (`:ro`) no Nginx; garanta que o compartilhamento de drive/WSL 2 do Docker Desktop tem permissão de leitura na pasta do repositório e mantenha `git config core.autocrlf false` para scripts shell.
- **Cold start lento no primeiro `/health`:** o carregamento inicial do bundle `.joblib` + `shap` + `xgboost` pode levar alguns segundos; acompanhe logs em tempo real com `docker compose logs -f backend db`.
