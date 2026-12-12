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
| **`db`** | `postgis/postgis:16-3.4-alpine` | `127.0.0.1:5432:5432` (apenas loopback) | Volume nomeado `pgdata` → `/var/lib/postgresql/data` | `pg_isready -U ${POSTGRES_USER:-orenai} -d ${POSTGRES_DB:-orenai_db}` (10s / 5 retries) |
| **`backend`** | `Dockerfile` (`python:3.11-slim` + `libgomp1`, usuário não-root `orenai`) | `8000:8000` | Dados persistidos em `db` (`DATABASE_URL`); modelo em `/app/experiments/models/`; migrações em `/app/alembic` | `GET http://127.0.0.1:8000/health` com probe `SELECT 1` (`db_ok: true`, 15s / start-period 15s) |
| **`frontend`** | `nginx:alpine` (`depends_on: backend: service_healthy`) | `8787:80` | Bind mount read-only `./mvp:/usr/share/nginx/html:ro` | Validação HTTP `GET http://127.0.0.1:8787/` (espera `200 OK` com marca `OrenAI`) |

---

## 2. Pré-requisitos e Checklist Pré-Piloto (NDA)

### Requisitos de Host
- **Docker Engine** `>= 24.0` (Linux) ou **Docker Desktop** com **WSL 2** (Windows) e **Docker Compose v2** (`docker compose version`).
- **Hardware mínimo recomendado:** 4 vCPUs, 4 GB RAM livres (XGBoost + TreeSHAP + PostGIS) e 5 GB livres em disco.
- **Portas livres no host:** `5432` (loopback `127.0.0.1` — PostgreSQL/PostGIS), `8000` (API FastAPI) e `8787` (Frontend Nginx).
- **Python 3.11+** com ambiente virtual `.venv` (para executar `scripts/smoke_pilot_e2e.py`, `alembic` e `pytest`).

### Variáveis de Ambiente (`.env` — NUNCA commitar)

> **Proteção Git (Achado #7 RESOLVIDO):** `.env`, `.env.*` (com exceção explícita `!.env.example`) e `docker-compose.override.yml` estão agora protegidos no `.gitignore` (`git check-ignore -v .env` retorna saída `0`). Mesmo assim, em pilotos sob NDA recomenda-se manter o arquivo de segredos fora do repositório e passá-lo via `docker compose --env-file /caminho/seguro/orenai-piloto.env up -d --build`.

Exemplo de arquivo de variáveis para piloto real:

```dotenv
# Banco PostgreSQL / PostGIS
POSTGRES_USER=orenai_piloto
POSTGRES_PASSWORD=<SENHA_FORTE_32_CHARS_ALEATORIA>
POSTGRES_DB=orenai_piloto_db

# Autenticação obrigatória da API
ORENAI_AUTH_REQUIRED=true
ORENAI_JWT_SECRET=<SEGREDO_HS256_MINIMO_64_CHARS_HEX>
ORENAI_JWT_TTL_SECONDS=3600
ORENAI_RATE_LIMIT_PER_MIN=120
ORENAI_MAX_UPLOAD_MB=10

# Chaves de API dedicadas por cliente sob NDA (JSON válido em linha única)
ORENAI_API_KEYS_JSON={"<CHAVE_CLIENTE_NDA>":{"tenant_id":"cliente-piloto-01","subject":"geo_cliente","role":"geologist"}}

# Origens permitidas no navegador (ajustar para o domínio/IP do piloto)
ORENAI_CORS_ORIGINS=http://localhost:8787,http://127.0.0.1:8787,http://localhost:3000
```

> **REGRA OBRIGATÓRIA PARA PILOTO NDA:**
> - **NUNCA** deixe `ORENAI_JWT_SECRET=change-this-secret-in-production` nem `POSTGRES_PASSWORD=orenai_dev_pass` em produção/piloto.
> - **NUNCA** use as chaves de desenvolvimento (`orenai-dev-crixas-key` / `orenai-dev-goias-key`) em ambiente com dados de mineradora sob NDA.
> - **Status de repasse (Achado #3 RESOLVIDO):** o `docker-compose.yml` agora repassa `ORENAI_API_KEYS_JSON`, `ORENAI_JWT_TTL_SECONDS`, `ORENAI_RATE_LIMIT_PER_MIN`, `ORENAI_MAX_UPLOAD_MB` e `ORENAI_CORS_ORIGINS` para o container `backend` e restringe o PostGIS à interface loopback `127.0.0.1:5432:5432`.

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
  "auth_required": true,
  "db_ok": true
}
```
*(Se o probe `SELECT 1` contra o banco falhar, o endpoint responde `status: "degraded"` e `db_ok: false` sem derrubar clientes legados.)*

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

### 5.3 Migrações de Banco com Alembic (`alembic upgrade head`) e Guarda Onda 3

O repositório agora inclui migrações versionadas via **Alembic** (`alembic.ini` + `alembic/versions/0001_initial_orenai.py`) cobrindo as 6 tabelas do schema (`prediction_runs`, `prediction_targets`, `hitl_feedback`, `agent_audit_logs`, `tenant_calibration_runs`, `report_artifacts`), lendo `DATABASE_URL` dinamicamente do ambiente:

- **Banco novo (Docker ou local):**
  ```powershell
  docker compose exec -T backend alembic upgrade head
  # Ou localmente apontando DATABASE_URL para SQLite/Postgres:
  # .\.venv\Scripts\python.exe -m alembic upgrade head
  ```
- **Volume `pgdata` legado criado antes do Alembic:**
  O `backend/db.py` agora executa automaticamente o guarda idempotente `_ensure_postgres_columns()` (`ALTER TABLE ... ADD COLUMN IF NOT EXISTS`) no startup para garantir as colunas da Onda 3 (`project_name`, `percentile`, `quartile`, `uncertainty`, `uncertainty_level`, `raw_features_json`). Em seguida, marque a revisão base como aplicada:
  ```powershell
  docker compose exec -T backend alembic stamp head
  ```

### 5.4 Laudo Técnico Nativo em PDF (`GET /api/v1/reports/{report_id}/pdf`)

Após emitir um laudo imutável via `POST /api/v1/reports/{prediction_id}`, o backend renderiza em memória (ReportLab) um PDF A4 executivo diretamente do snapshot canônico congelado, incluindo cabeçalho editorial OrenAI, **hash SHA-256 integral**, resumo de KPIs/HITL, tabela dos Top-20 alvos prioritários e limitações científicas derivadas dos dados reais:

```powershell
curl.exe -s -H "X-API-Key: <CHAVE_TENANT>" `
  "http://127.0.0.1:8000/api/v1/reports/<REPORT_ID>/pdf" `
  -o "scratch/laudo_<REPORT_ID>.pdf"
```

- Isolamento multi-tenant obrigatório: tentativas de acesso de outro tenant retornam `404 Not Found`.
- A integridade criptográfica do snapshot subjacente continua verificável via `GET /api/v1/reports/{report_id}/verify`.

### 5.5 Reset limpo do ambiente (DESTRÓI todos os dados do volume `pgdata`)

Use **somente** em desenvolvimento/homologação (nunca em piloto ativo sem backup verificado):

```powershell
docker compose down -v
docker compose up -d --build
```

---

## 6. Auditoria Técnica & Status dos Achados (#1–#7 RESOLVIDOS)

Todos os **7 achados críticos** identificados na auditoria forense da `TASK-A1` foram corrigidos neste hardening de infraestrutura, acompanhados pelos enxertos de **Alembic** e **laudo PDF nativo**:

| # | Arquivo | Achado Original | Status | Correção Aplicada |
| :--- | :--- | :--- | :--- | :--- |
| **1** | `Dockerfile` | `psycopg2-binary>=2.9.9` sem aspas criava `/app/=2.9.9` e descartava o pin. | **RESOLVIDO** | Pin protegido com aspas (`"psycopg2-binary>=2.9.9"`) e cópia de `alembic.ini` + `alembic/`. |
| **2** | `Dockerfile` | Ausência de `libgomp1` no `python:3.11-slim` quebrava `xgboost` em runtime. | **RESOLVIDO** | Instalação de `libgomp1` via `apt-get install --no-install-recommends` antes do `pip install`. |
| **3** | `docker-compose.yml` | `ORENAI_API_KEYS_JSON` não repassada ao `backend` e Postgres aberto em `0.0.0.0:5432`. | **RESOLVIDO** | Porta `db` restrita a `"127.0.0.1:5432:5432"`; repasse de `ORENAI_API_KEYS_JSON`, `ORENAI_JWT_TTL_SECONDS`, `ORENAI_RATE_LIMIT_PER_MIN` e `ORENAI_MAX_UPLOAD_MB`; `healthcheck` no `backend` + `frontend` aguardando `service_healthy`. |
| **4** | `docker-compose.yml` | `ORENAI_CORS_ORIGINS` fixo sem `http://127.0.0.1:8787` e sem interpolação. | **RESOLVIDO** | Parametrizado com `${ORENAI_CORS_ORIGINS:-http://localhost:8787,http://127.0.0.1:8787,http://localhost:3000}`. |
| **5** | `backend/requirements.txt` | `scikit-learn>=1.5.0` sem teto superior frente ao artefato serializado em `1.9.1`. | **RESOLVIDO** | Faixa restrita a `scikit-learn>=1.5.0,<1.10.0` + adição de `alembic>=1.13.0` e `reportlab>=4.2.0`. |
| **6** | `backend/db.py`, `backend/main.py`, `backend/schemas.py` | Sem `pool_pre_ping`, sem guarda de colunas PostgreSQL, sem `SELECT 1` no `/health` e sem Alembic. | **RESOLVIDO** | `pool_pre_ping=True`, `_ensure_postgres_columns()` idempotente, `check_database_health()` (`db_ok` em `/health` com fallback `degraded`) e migrações Alembic (`alembic upgrade head`). |
| **7** | `.gitignore` | `.env` e `docker-compose.override.yml` fora do `.gitignore`. | **RESOLVIDO** | Adicionados `.env`, `.env.*`, `!.env.example` e `docker-compose.override.yml` ao `.gitignore`. |

### Troubleshooting Rápido (Windows / Linux)

- **Erro `docker: command not found` / Docker Desktop ausente:** instale o Docker Desktop (Windows com WSL 2 habilitado) ou Docker Engine (Linux). Para validar a aplicação sem Docker enquanto isso, suba `uvicorn backend.main:app --port 8000` + `python -m http.server 8787 -d mvp` e execute `scripts/smoke_pilot_e2e.py --skip-docker-db-check --skip-restart`.
- **Conflito de portas (`Bind for 0.0.0.0:5432 / 8000 / 8787 failed`):** verifique processos ocupando a porta no Windows (`netstat -ano | findstr :8000`) ou Linux (`ss -ltnp | grep 8000`) e encerre o serviço conflitante (ex.: PostgreSQL nativo rodando na `5432`).
- **Erro de CORS no navegador ao clicar em "Enviar CSV":** confirme que o endereço aberto na barra do navegador (`http://localhost:8787`) corresponde exatamente a uma origem listada em `ORENAI_CORS_ORIGINS` e que `api-client.js` aponta para `http://localhost:8000` (ou passe `?api=http://SEU_HOST:8000`).
- **Finais de linha CRLF / permissão de volume no Windows:** o `./mvp` é montado somente leitura (`:ro`) no Nginx; garanta que o compartilhamento de drive/WSL 2 do Docker Desktop tem permissão de leitura na pasta do repositório e mantenha `git config core.autocrlf false` para scripts shell.
- **Cold start lento no primeiro `/health`:** o carregamento inicial do bundle `.joblib` + `shap` + `xgboost` pode levar alguns segundos; acompanhe logs em tempo real com `docker compose logs -f backend db`.
