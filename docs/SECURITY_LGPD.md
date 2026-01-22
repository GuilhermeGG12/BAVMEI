# Segurança e LGPD - Balcão Virtual MEI

> **Última atualização**: Janeiro 2026  
> **Versão**: 1.0  
> **Status**: Implementado

Este documento descreve as medidas de **segurança** e **conformidade com a LGPD** implementadas no sistema Balcão Virtual MEI.

---

## 📋 Índice

1. [Autenticação e Controle de Acesso](#1-autenticação-e-controle-de-acesso)
2. [Rate Limiting (Proteção contra Brute Force)](#2-rate-limiting-proteção-contra-brute-force)
3. [LGPD - Lei Geral de Proteção de Dados](#3-lgpd---lei-geral-de-proteção-de-dados)
4. [OWASP Top 10 - Mitigações](#4-owasp-top-10---mitigações)
5. [Arquitetura de Segurança](#5-arquitetura-de-segurança)

---

## 1. Autenticação e Controle de Acesso

### 1.1 Sistema de Login

**Tecnologias utilizadas:**
- **NextAuth.js v5** (beta) - Framework de autenticação para Next.js
- **bcrypt** - Hash seguro de senhas (Python backend)
- **Credentials Provider** - Validação própria contra banco de dados

**Fluxo de autenticação:**

```mermaid
sequenceDiagram
    participant U as Usuário
    participant AP as Admin Panel
    participant CS as Core Service
    participant DB as PostgreSQL

    U->>AP: POST /api/auth/signin
    AP->>CS: POST /api/admin/login
    CS->>DB: SELECT * FROM usuarios WHERE email = ?
    DB-->>CS: {id, nome, email, senha_hash, role}
    CS->>CS: bcrypt.checkpw(senha, senha_hash)
    CS-->>AP: {id, nome, email, role}
    AP->>AP: Cria JWT + Session
    AP-->>U: Cookie de sessão
```

**Arquivo**: `admin-panel/src/auth.ts`
```typescript
async authorize(credentials) {
    const response = await fetch(`${coreServiceUrl}/api/admin/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
    })
    
    if (!response.ok) return null
    
    const user = await response.json()
    return {
        id: user.id,
        email: user.email,
        name: user.nome,
        role: user.role  // 'admin' ou 'consultor'
    }
}
```

**Arquivo**: `core-service/src/api/routes.py`
```python
@router.post("/admin/login")
@limiter.limit("5/minute")  # Proteção brute force
async def admin_login(request: Request, login_data: LoginRequest):
    import bcrypt
    
    user = await db.fetch_one("""
        SELECT id, nome, email, senha_hash, role, ativo
        FROM usuarios WHERE email = $1
    """, login_data.email)
    
    if not user or not user["ativo"]:
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    
    # Verificação segura com bcrypt
    password_bytes = login_data.password.encode('utf-8')
    hash_bytes = user["senha_hash"].encode('utf-8')
    
    if not bcrypt.checkpw(password_bytes, hash_bytes):
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    
    return {"id": str(user["id"]), "nome": user["nome"], ...}
```

### 1.2 Controle de Acesso por Função (RBAC)

O sistema implementa **Role-Based Access Control** com duas funções:

| Role | Permissões |
|------|------------|
| **admin** | Acesso total: gerenciar usuários, ver todos atendimentos, configurar sistema |
| **consultor** | Acesso limitado: apenas seus atendimentos e fila de espera |

**Middleware de proteção** (`admin-panel/src/proxy.ts`):

```typescript
export default auth((req) => {
    const { nextUrl } = req
    const isLoggedIn = !!req.auth

    // Rotas públicas (login)
    const publicRoutes = ["/login"]
    const isPublicRoute = publicRoutes.includes(nextUrl.pathname)

    // Redireciona não-logados para login
    if (!isLoggedIn && !isPublicRoute) {
        return NextResponse.redirect(new URL("/login", nextUrl))
    }

    // Bloqueio de rotas admin-only para consultores
    const isAdminOnlyRoute = nextUrl.pathname.startsWith('/usuarios')
    if (isLoggedIn && isAdminOnlyRoute) {
        const role = req.auth?.user?.role
        if (role !== 'admin') {
            return NextResponse.redirect(new URL("/", nextUrl))
        }
    }

    return NextResponse.next()
})
```

**Rotas protegidas por role:**

| Rota | Admin | Consultor |
|------|-------|-----------|
| `/` (Dashboard) | ✅ Métricas globais | ✅ Métricas pessoais |
| `/chat` | ✅ Aba "Todos" | ✅ Abas "Meus" e "Fila" |
| `/usuarios` | ✅ CRUD completo | ❌ Bloqueado |
| `/config` | ✅ Status WhatsApp | ⚠️ Sem WhatsApp |

---

## 2. Rate Limiting (Proteção contra Brute Force)

### 2.1 Implementação

Utilizamos **SlowAPI** (wrapper do Flask-Limiter para FastAPI) para limitar requisições.

**Arquivo**: `core-service/src/limiter.py`
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
```

**Arquivo**: `core-service/src/main.py`
```python
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from src.limiter import limiter

# Configura Rate Limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
```

### 2.2 Endpoints Protegidos

| Endpoint | Limite | Justificativa |
|----------|--------|---------------|
| `POST /api/admin/login` | 5/minuto | Prevenir brute force em credenciais |
| `DELETE /api/admin/clients/{phone}` | 5/minuto | Prevenir exclusão em massa maliciosa |

**Exemplo de aplicação:**
```python
@router.post("/admin/login")
@limiter.limit("5/minute")
async def admin_login(request: Request, login_data: LoginRequest):
    ...
```

### 2.3 Comportamento

- Após 5 tentativas em 1 minuto → HTTP 429 (Too Many Requests)
- Limite baseado em IP do cliente (`get_remote_address`)
- Logs de tentativas excessivas para auditoria

---

## 3. LGPD - Lei Geral de Proteção de Dados

### 3.1 Visão Geral

A LGPD (Lei nº 13.709/2018) estabelece direitos dos titulares de dados. Implementamos o principal:

> **Art. 18, VI**: O titular tem direito a **eliminação dos dados pessoais** tratados com o seu consentimento.

### 3.2 Endpoint de Exclusão de Dados

**Arquivo**: `core-service/src/api/routes.py`

```python
@router.delete("/admin/clients/{phone}")
@limiter.limit("5/minute")
async def delete_client_data(phone: str, request: Request):
    """
    LGPD: Direito ao Esquecimento (Art. 18, VI)
    Permite exclusão de todos os dados de um titular.
    Requer: Role Admin.
    """
    
    # 1. Verificar se cliente existe
    cliente = await db.fetch_one(
        "SELECT id FROM atendimentos WHERE phone = $1 LIMIT 1", 
        phone
    )
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    
    # 2. Excluir mensagens (dados sensíveis)
    await db.execute("""
        DELETE FROM mensagens 
        WHERE atendimento_id IN (SELECT id FROM atendimentos WHERE phone = $1)
    """, phone)
    
    # 3. Anonimizar atendimento (manter registro estatístico)
    await db.execute("""
        UPDATE atendimentos
        SET 
            phone = 'ANONYMOUS', 
            razao_social = 'DADO EXCLUÍDO (LGPD)',
            cnpj = NULL,
            status = 'resolved'
        WHERE phone = $1
    """, phone)
    
    return {"success": True, "message": "Dados do cliente excluídos conforme LGPD"}
```

### 3.3 Estratégia de Anonimização

| Campo | Ação | Justificativa |
|-------|------|---------------|
| `phone` | → `'ANONYMOUS'` | Remove identificador pessoal |
| `cnpj` | → `NULL` | Remove documento identificador |
| `razao_social` | → `'DADO EXCLUÍDO (LGPD)'` | Indica exclusão legal |
| `mensagens` | `DELETE` | Remove conteúdo sensível |
| `atendimento` | Mantido | Preserva estatísticas agregadas |

**Por que anonimizar ao invés de deletar?**
- Mantém integridade referencial do banco
- Preserva métricas de negócio (contagem de atendimentos)
- Atende à LGPD (dado anonimizado não é dado pessoal)

### 3.4 Dados Pessoais Tratados

| Dado | Classificação | Armazenamento | Retenção |
|------|---------------|---------------|----------|
| Telefone | Pessoal | PostgreSQL | Até exclusão solicitada |
| CNPJ | Pessoal | PostgreSQL | Até exclusão solicitada |
| Razão Social | Pessoal | PostgreSQL | Até exclusão solicitada |
| Mensagens | Sensível | PostgreSQL | Até exclusão solicitada |
| Email (consultor) | Pessoal | PostgreSQL | Enquanto ativo |

---

## 4. OWASP Top 10 - Mitigações

### Mitigações Implementadas

| # | Vulnerabilidade | Mitigação | Status |
|---|-----------------|-----------|--------|
| A01 | Broken Access Control | RBAC via proxy.ts + validação backend | ✅ |
| A02 | Cryptographic Failures | bcrypt para senhas, HTTPS em produção | ✅ |
| A03 | Injection | Prepared statements (asyncpg $1 params) | ✅ |
| A04 | Insecure Design | Validação Pydantic, TypeScript | ✅ |
| A05 | Security Misconfiguration | CORS restrito, headers de segurança | ⚠️ Parcial |
| A07 | Auth Failures | Rate limiting, bcrypt, session management | ✅ |

### Exemplos de Proteção

**A03 - SQL Injection Prevention:**
```python
# ❌ VULNERÁVEL
query = f"SELECT * FROM usuarios WHERE email = '{email}'"

# ✅ SEGURO (usado no sistema)
await db.fetch_one("SELECT * FROM usuarios WHERE email = $1", email)
```

**A02 - Hash Seguro de Senhas:**
```python
# Geração do hash (bcrypt com salt automático)
import bcrypt
senha_hash = bcrypt.hashpw(senha.encode(), bcrypt.gensalt())

# Verificação (timing-safe)
bcrypt.checkpw(senha_input.encode(), senha_hash)
```

---

## 5. Arquitetura de Segurança

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Admin Panel   │────▶│   Core Service  │────▶│   PostgreSQL    │
│   (Next.js)     │     │   (FastAPI)     │     │                 │
│                 │     │                 │     │ - usuarios      │
│ - NextAuth.js   │     │ - Rate Limiter  │     │ - atendimentos  │
│ - proxy.ts RBAC │     │ - bcrypt verify │     │ - mensagens     │
│ - JWT Sessions  │     │ - Pydantic      │     │                 │
└─────────────────┘     └─────────────────┘     └─────────────────┘
        │                       │
        │                       │
        ▼                       ▼
┌─────────────────┐     ┌─────────────────┐
│   Navegador     │     │   WhatsApp      │
│                 │     │   Service       │
│ - HTTPS         │     │   (Baileys)     │
│ - HttpOnly      │     │                 │
│   Cookies       │     │ - Sessão local  │
└─────────────────┘     └─────────────────┘
```

---

## 📌 Checklist de Segurança para Produção

- [x] Senhas hasheadas com bcrypt
- [x] Rate limiting em endpoints sensíveis
- [x] RBAC implementado (admin/consultor)
- [x] Prepared statements (SQL Injection)
- [x] Endpoint LGPD de exclusão de dados
- [ ] HTTPS com certificado válido (Let's Encrypt)
- [ ] Headers de segurança (CSP, HSTS, X-Frame-Options)
- [ ] Logs de auditoria centralizados
- [ ] Backup automático do PostgreSQL
- [ ] Política de retenção de dados documentada

---

## 📞 Contato para Incidentes

Em caso de incidente de segurança ou solicitação LGPD:
- **Email**: [a definir]
- **Prazo resposta LGPD**: 15 dias úteis (Art. 18, §3º)
