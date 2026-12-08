---
name: fullstack-security-guardian
description: "Especialista em auditoria defensiva, segurança de aplicações fullstack (Next.js/Supabase/APIs), proteção contra vazamento de segredos, hardening de autenticação e conformidade LGPD/GDPR."
category: security
risk: safe
tags: [security, audit, nextjs, supabase, lgpd, defensive-coding, rate-limiting, hmac]
tools: [claude, cursor, codex, antigravity]
---

# Fullstack Security Guardian: Manual Prático de Engenharia e Auditoria Defensiva

## 🛡️ 1. Princípios Fundamentais (Diretrizes Inegociáveis)

1. **Zero Segredos em Repositórios Públicos**: Nenhuma chave privada, token de API (`sk-`, `APP_USR-`, `AIzaSy-`), senha ou string de banco de dados deve ser commitada. Use variáveis de ambiente (`.env.local`) protegidas por scripts de verificação pré-commit.
2. **Defesa em Profundidade**: Nunca confie apenas na validação do frontend. Valide schemas de entrada com Zod tanto na camada de apresentação quanto na camada de API/Edge.
3. **Erros Não Enumerativos**: Falhas de autenticação devem responder com mensagens padronizadas ("E-mail ou senha incorretos") sem indicar se o usuário existe ou não no banco.
4. **Idempotência e Validação Criptográfica**: Toda operação transacional ou financeira deve usar `X-Idempotency-Key` (UUID v4) e validação de assinatura HMAC-SHA256 em webhooks externos.

---

## 🔒 2. Checklist de Auditoria & Hardening

### A. Autenticação & Gestão de Senhas
- [x] **Comprimento e Complexidade**: Mínimo 8 caracteres, exigindo maiúsculas, minúsculas, números e símbolos especiais.
- [x] **Feedback Visual**: Checklist em tempo real e medidor de força (score de 1 a 5) antes do envio.
- [x] **Rate Limiting**: Mitigação contra brute force em rotas de auth (máximo 5 tentativas por IP a cada 15 minutos).
- [x] **Sessão & Cookies**: Uso de cookies com `SameSite=Lax/Strict`, `Secure` e sincronização via Supabase Auth listener (`onAuthStateChange`).
- [x] **Recuperação de Senha Segura**: Links de redefinição com expiração e parâmetros de hash validados antes de permitir atualização.

### B. Headers HTTP & Proteção de Navegador (`next.config.mjs`)
- [x] `X-Frame-Options: DENY` e `frame-ancestors 'none'` para anular Clickjacking.
- [x] `X-Content-Type-Options: nosniff` para bloquear MIME-confusion attacks.
- [x] `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload` para forçar HTTPS.
- [x] `Content-Security-Policy (CSP)` restritivo delimitando domínios de `connect-src`, `script-src` e bloqueio de fontes não autorizadas.
- [x] `Permissions-Policy` desativando câmera e microfone não utilizados.

### C. Proteção de Dados & Conformidade LGPD (Lei 13.709/2018)
- [x] **Termos de Uso Explícitos**: Checkbox obrigatório no cadastro vinculando consentimento para tratamento de dados.
- [x] **Direito à Portabilidade**: Rota `/api/export-data` permitindo exportação de todos os registros em JSON.
- [x] **Direito ao Esquecimento**: Rota `/api/delete-account` com confirmação explícita para eliminação de registros e cookies.

### D. Sanitização de Inputs e Validação de Limites
- [x] Schemas estritos com Zod rejeitando payloads excessivos (`maxLength`, tipos literais).
- [x] Bounding de números com `Math.min(MAX, Math.max(MIN, valor))` para evitar saldos negativos, overflows ou valores irracionais.
- [x] Sanitização de entidades HTML (`&`, `<`, `>`, `"`, `'`).
- [x] Eliminação de `alert()` nativo síncrono em favor de toasts acessíveis e não bloqueantes.

### E. Isolamento Multi-Tenant & Integridade de Sessão
- [x] **Filtragem Estrita de Tenant**: Toda consulta, agenda e painel administrativo deve filtrar obrigatoriamente pelo ID do usuário autenticado (`b.coachId === currentCoachId`).
- [x] **Proibição de Fallback Estático**: Nunca utilizar arrays locais como fallback (`else { user = list[0] }`) em contextos autenticados. Se o perfil não existir, sintetize um estado neutro ou force logout.
- [x] **Upsert Vinculado ao Auth UID**: Em registros e cadastros, vincule explicitamente o ID de autenticação do Supabase/Firebase (`id: authUser.id`), executando indexação por ID/e-mail para impedir duplicação.
- [x] **Sincronização Reativa Bidirecional de Papel**: Ao alternar o papel do usuário (ex: Aluno vs. Professor), persista assincronamente a escolha no banco de dados (`saveProfileToSupabase`), impedindo que a sessão reverta no recarregamento.
- [x] **Higienização de Tokens na URL**: Limpar fragmentos de recuperação (`#access_token=...` ou `#type=recovery`) via `window.history.replaceState` após o consumo para evitar estados presos em recargas.
- [x] **Alinhamento de CSP para WebSockets**: Declarar explicitamente tanto `https://*.supabase.co` quanto `wss://*.supabase.co` em `connect-src` para garantir funcionamento do Realtime.

---

## 💻 3. Padrões de Código Reutilizáveis

### Verificação de Assinatura HMAC de Webhooks (Timing-Safe)
```typescript
import crypto from "crypto";

export function verifyHmacSignature(payload: string, signature: string | null, secret: string): boolean {
  if (!signature || !secret) return false;
  try {
    const expected = crypto.createHmac("sha256", secret).update(payload).digest("hex");
    return crypto.timingSafeEqual(Buffer.from(signature, "hex"), Buffer.from(expected, "hex"));
  } catch {
    return false;
  }
}
```

### Rate Limiter Simples em Memória para Middleware Next.js
```typescript
const store = new Map<string, { count: number; resetAt: number }>();

export function isRateLimited(key: string, maxRequests: number, windowMs: number): boolean {
  const now = Date.now();
  const entry = store.get(key);
  if (!entry || entry.resetAt < now) {
    store.set(key, { count: 1, resetAt: now + windowMs });
    return false;
  }
  if (entry.count >= maxRequests) return true;
  entry.count += 1;
  return false;
}
```

---

## 🎯 4. Protocolo de Inspeção Pré-Release
1. Executar `node scripts/check-secrets.js` para garantir zero credenciais staged.
2. Executar `npx tsc --noEmit` para validação de tipos em 100% dos arquivos.
3. Executar `npm run build` garantindo geração estática/dinâmica sem erros de renderização ou hidratação.
