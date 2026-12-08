---
name: security-audit
description: Framework completo de auditoria defensiva de seguranca de codigo, deteccao de vulnerabilidades em 5 categorias (Banco sem Tranca, Permissao no Navegador, IDOR, Chaves Expostas e Inputs/XSS), geracao automatizada de relatorios em PDF com graficos de severidade e extracao de issues para o GitHub.
---

# Security Audit & Threat Modeling Framework

Este guia instrui agentes e desenvolvedores sobre como conduzir uma auditoria tecnica de seguranca completa em repositorios de software, identificar falhas reais com evidencias exatas (arquivo e linhas), levantar pontos fortes, gerar relatorios executivos em PDF com graficos de dados e estruturar issues prontas para o GitHub.

---

## 1. Etapa Preliminar: Deteccao de Stack & Mapeamento de Superficie

Antes de auditar qualquer arquivo, detecte os componentes fundamentais do ecossistema:
- **Linguagem & Runtime:** TypeScript / JavaScript (Node.js, Bun, Deno), Python, Go, Java, Rust.
- **Framework Web / Fullstack:** Next.js (App Router ou Pages), Remix, NestJS, Express, FastAPI, Django, Spring Boot.
- **Camada de Dados & ORM / Query Builder:** Supabase (PostgreSQL + RLS), Prisma, Drizzle, TypeORM, Mongoose, SQLAlchemy.
- **Mecanismo de Autenticacao:** Supabase Auth, NextAuth / Auth.js, Clerk, Firebase Auth, JWT customizado, sessoes stateful em cookies.
- **Gateways de Pagamento & Terceiros:** Mercado Pago, Stripe, Pagar.me, webhooks externos.
- **Deploy & Infraestrutura:** Vercel Edge, Docker, Docker Compose, Kubernetes, Helm, GitHub Actions CI/CD.

Adapte a nomenclatura e o vetor de ataque de cada categoria para a stack especifica identificada.

---

## 2. As 5 Categorias Criticas de Auditoria

### Categoria 1: BANCO SEM TRANCA (Isolamento de Inquilino / Dono)
- **Supabase / PostgreSQL:**
  - Inspecione arquivos de schema e migracoes SQL (`schema.sql`, `migrations/*.sql`).
  - Verifique se `ENABLE ROW LEVEL SECURITY` esta ativo em **todas** as tabelas publicas.
  - Procure por politicas permissivas ingenuas: `FOR ALL USING (true)`, `FOR SELECT USING (true)`, `WITH CHECK (true)`.
  - Confirme se ha verificacao de identidade em cada operacao: `auth.uid() = user_id`, `auth.uid()::text = coach_id` ou verificacao de tenant (`org_id IN (SELECT ...)`).
- **APIs Proprias / ORMs:**
  - Inspecione queries de listagem, busca, agregacao, relatorios e exportacao.
  - Verifique se a clausula `where` sempre restringe pelo tenant/organizacao do token decodificado no servidor, e nunca por dados enviados cegamente pelo cliente.
- **Cache Local & Sincronizadores:**
  - Inspecione chamadas em stores (`localStorage`, Zustand, Redux) que sincronizam dados remotos. Se uma funcao buscar dados sem passar o identificador do usuario autenticado (ex: `fetchStudents()`), o banco despejara dados de multiplos inquilinos no cliente.

### Categoria 2: PERMISSAO DEFINIDA NO NAVEGADOR (Client-Side Only Enforcement)
- **O Problema:** A interface esconde botoes, abas ou telas baseado em flags como `role === 'admin'`, `activeRole === 'coach'`, `isPremium === true`, mas o backend nao valida a autorizacao ao receber a requisicao.
- **Como Auditar:**
  1. Localize todos os gates condicionais na UI (`if (user.role === ...)`, `<FeatureGate>`, menus de admin).
  2. Rastreie a acao de escrita ou mutacao disparada por aquele componente (chamada `fetch`, server action, chamada ao cliente Supabase).
  3. Verifique se o handler do servidor ou a politica de banco valida explicitamente a permissao.
  4. Cheque se o usuario comum consegue alternar de papel localmente (ex: `switchUserRole('coach')`) e se isso desbloqueia permissoes de escrita no banco.

### Categoria 3: IDOR (Insecure Direct Object Reference)
- **O Problema:** Endpoints que buscam (`GET`), alteram (`PUT`/`PATCH`) ou deletam (`DELETE`) um recurso por ID (em rota `/api/recurso/[id]`, query param `?id=...` ou body JSON `{ id }`) sem validar se o recurso pertence ao usuario ou tenant autenticado.
- **Auditoria Sistematica:**
  - Percorra **todos** os handlers de rota da aplicacao.
  - Verifique rotas de finalizacao ou consulta de pagamento (ex: `/api/payment/check?id=...&userId=...`). Se o backend permitir passar um `userId` arbitrario para creditar uma transacao, um atacante pode usurpar pagamentos alheios.
  - Verifique endpoints de exclusao de conta e exportacao de dados (LGPD): eles devem ler o ID do usuario exclusivamente da sessao criptografada, nunca de parametros livres.

### Categoria 4: CHAVES EXPOSTAS & SEGREDOS HARDCODED
- **O que Buscar:**
  - Chaves de API (`APP_USR-`, `TEST-`, `AIzaSy...`, `sk-...`).
  - Tokens JWT, senhas de banco de dados (`postgres://...`).
  - Salts criptograficos fixos (ex: `const VAULT_SALT = 'xyz'`). Quando o repositorio e publico, qualquer salt hardcoded permite forjar assinaturas HMAC e tokens de sessao.
  - Fallbacks perigosos: `process.env.SERVICE_ROLE_KEY || anonKey`. Esse fallback faz o backend operar sem privilegios reais silenciosamente ou mascarar falhas de configuracao.
  - Historico Git: Execute varreduras com `git log -p -G"(pattern)"` para identificar segredos commitados no passado.
  - Bundles de frontend: Verifique se variaveis sem o prefixo publico (ex: `NEXT_PUBLIC_`) estao sendo importadas em arquivos `"use client"`.

### Categoria 5: INPUTS SEM TRATAMENTO (XSS & Injecoes)
- **No Frontend:**
  - Busque por `dangerouslySetInnerHTML`, `innerHTML`, `v-html`, `eval()`, `new Function()`.
  - Inspecione renderizacao de links: atributos `href` ou `window.open` que aceitam URLs do usuario. Verifique se barram esquemas perigosos como `javascript:`.
  - Verifique se links externos usam `rel="noopener noreferrer"`.
  - Bibliotecas de Markdown: se houver renderizacao de Markdown (`react-markdown`, `marked`), garanta a presenca de plugins de sanitizacao como `rehype-sanitize` ou `DOMPurify`.
- **No Backend:**
  - Entrada de dados em e-mails HTML transacionais ou templates sem escaping.
  - Validacao estrita de schemas com Zod/Yup/Joi em todas as entradas de API.

---

## 3. Regras de Evidencia e Levantamento de Pontos Fortes

1. **Evidencia Rigida:** Nao especule. Cada achado deve indicar:
   - Caminho exato do arquivo (ex: `src/app/api/payment/check/route.ts`).
   - Numero exato da linha ou intervalo (ex: `linhas 73-74`).
   - Trecho de codigo representativo.
   - Mecanica da falha e por que e exploravel na pratica.
   - Severidade: **Critica**, **Alta**, **Media**, **Baixa** ou **Informativa**.
2. **Registro de Pontos Fortes:** Auditar com rigor exige registrar tambem o que foi inspecionado e esta devidamente protegido (ex: validacao monotonica de estados em webhooks, CSP rigido, sanitizacao contra Open Redirect, tabelas canonicas de precos). Isso comprova a profundidade da auditoria.

---

## 4. Geracao Automatizada de Relatorio em PDF

O relatorio executivo deve ser gerado atraves de script isolado (Python com `reportlab` e `matplotlib`), salvo no diretorio `docs/security-audit/`.

### Paleta de Cores Obrigatoria:
- **Critica:** `#B91C1C` (Vermelho escuro)
- **Alta:** `#EA580C` (Laranja)
- **Media:** `#D97706` (Ambar/Amarelo escuro)
- **Baixa:** `#2563EB` (Azul)
- **Ponto Forte:** `#059669` (Esmeralda/Verde)
- **Fundo Escuro / Cabecalhos:** `#0F172A`

### Estrutura do Documento PDF:
1. **Capa Executiva:** Titulo padronizado, data, escopo tecnico, repositorio e nota metodologica detalhada.
2. **Resumo Executivo:** Caixas de metricas rapidas por severidade, grafico de rosca (Doughnut) de severidade e grafico de barras horizontais por categoria.
3. **Pontos Fortes & Riscos Centrais:** O que esta blindado com evidencias e os 3 maiores riscos do sistema.
4. **Tabela Detalhada de Achados:** Colunas *Severidade (com chip colorido)* | *Categoria* | *Arquivo : Linhas* | *Descricao & Explorabilidade*.
5. **Recomendacoes Priorizadas:** Matriz de acao organizada por urgencia (P1 - Imediato, P2 - Alta Prioridade, P3 - Media Prioridade).
6. **Secao de Issues do GitHub:** Blocos delimitados contendo texto Markdown completo para cada falha acionavel.

### Regras Tecnicas do PDF:
- Pagina tamanho **A4** com margens de ~2cm (`54pt`).
- Cabecalho e rodape em todas as paginas exceto a capa, com numeracao dinamica via `NumberedCanvas` (*"Pagina X de Y"*).
- Nao permitir quebras desorganizadas de blocos de issue ou tabelas.
- Validacao visual pos-geracao com rasterizacao via `fitz` (PyMuPDF) em imagens de preview (`dpi=150`).

---

## 5. Estrutura Padrao de Issues para o GitHub

Cada falha acionavel levantada deve ser transcrita no seguinte formato delimitado:

```markdown
--- ISSUE n ---
Titulo: [Seguranca] <descricao curta e objetiva da falha>
Labels: security, severidade:<critica|alta|media|baixa>

Descricao do Problema & Explorabilidade:
<Explicacao tecnica de como a vulnerabilidade opera no codigo atual>

Evidencia Tecnica:
<caminho_do_arquivo:linhas com citacao de codigo>

Impacto:
<Consequencias para o negocio, usuarios ou conformidade LGPD/GDPR>

Sugestao de Correcao:
<Passo a passo tecnico de como remediar o codigo ou politica>

Criterios de Aceite:
[ ] <Criterio verificavel 1>
[ ] <Criterio verificavel 2>
[ ] <Criterio verificavel 3>
--- FIM ISSUE n ---
```
