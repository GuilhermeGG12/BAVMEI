# Arquitetura do Sistema - Balcão Virtual MEI

> **Última atualização**: Janeiro 2026  
> **Versão**: 1.0  
> **Status**: Produção-Ready

Este documento descreve a arquitetura técnica do Balcão Virtual MEI, incluindo o sistema de filas, escalabilidade e recomendações para produção.

---

## 📋 Índice

1. [Visão Geral da Arquitetura](#1-visão-geral-da-arquitetura)
2. [Componentes do Sistema](#2-componentes-do-sistema)
3. [Sistema de Filas de Atendimento](#3-sistema-de-filas-de-atendimento)
4. [Concorrência e Múltiplos Clientes](#4-concorrência-e-múltiplos-clientes)
5. [Banco de Dados](#5-banco-de-dados)
6. [Deploy em Produção](#6-deploy-em-produção)
7. [Escalabilidade e Limites](#7-escalabilidade-e-limites)
8. [Recomendações de Melhoria](#8-recomendações-de-melhoria)

---

## 1. Visão Geral da Arquitetura

```
                    ┌─────────────────────────────────────────────────────────┐
                    │                        INTERNET                         │
                    └────────────────────────────┬────────────────────────────┘
                                                 │
                    ┌────────────────────────────┼────────────────────────────┐
                    │                            ▼                            │
                    │                    ┌──────────────┐                     │
                    │                    │    Nginx     │                     │
                    │                    │  (Reverse    │                     │
                    │                    │   Proxy)     │                     │
                    │                    │    :80/443   │                     │
                    │                    └──────┬───────┘                     │
                    │                           │                              │
                    │         ┌─────────────────┼─────────────────┐           │
                    │         │                 │                 │           │
                    │         ▼                 ▼                 ▼           │
                    │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
                    │  │Admin Panel  │  │Core Service │  │  WhatsApp   │     │
                    │  │  (Next.js)  │  │  (FastAPI)  │  │   Service   │     │
                    │  │    :3000    │  │    :8000    │  │    :3006    │     │
                    │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘     │
                    │         │                │                 │            │
                    │         │         ┌──────┴──────┐          │            │
                    │         │         │             │          │            │
                    │         ▼         ▼             ▼          ▼            │
                    │     ┌───────────────┐     ┌───────────────┐            │
                    │     │  PostgreSQL   │     │     Redis     │            │
                    │     │    :5432      │     │    :6379      │            │
                    │     └───────────────┘     └───────────────┘            │
                    │                                                         │
                    │                        VPS / Docker                     │
                    └─────────────────────────────────────────────────────────┘
```

### Tecnologias por Componente

| Componente | Tecnologia | Responsabilidade |
|------------|------------|------------------|
| **Admin Panel** | Next.js 16, React 19, NextAuth.js | Interface para consultores |
| **Core Service** | FastAPI, Python 3.10+ | Lógica de negócio, API REST |
| **WhatsApp Service** | Node.js, Baileys | Conexão WhatsApp, mensagens |
| **PostgreSQL** | PostgreSQL 16 | Persistência de dados |
| **Redis** | Redis 7 | Cache, estado temporário |

---

## 2. Componentes do Sistema

### 2.1 WhatsApp Service (Node.js)

**Porta**: 3006

**Responsabilidades**:
- Manter conexão persistente com WhatsApp via Baileys
- Receber mensagens de clientes (webhook interno)
- Enviar mensagens/mídia para clientes
- Emitir eventos via Socket.IO para Admin Panel

**Endpoints**:
```
GET  /health         - Status do serviço
GET  /status         - Status da conexão WhatsApp
GET  /qr             - QR Code para autenticação
POST /send           - Enviar mensagem de texto
POST /send-media     - Enviar arquivo (base64)
POST /send-from-admin - Consultor envia para cliente
GET  /uploads/*      - Arquivos de mídia recebida
```

### 2.2 Core Service (FastAPI)

**Porta**: 8000

**Responsabilidades**:
- Processar lógica do bot (máquina de estados)
- Gerenciar atendimentos e consultores
- Autenticação e autorização
- CRUD de usuários
- Integração com serviços externos (CNPJ, pagamentos)

**Endpoints principais**:
```
POST /api/webhook/whatsapp  - Recebe mensagens do WhatsApp Service
GET  /api/atendimentos      - Lista atendimentos
POST /api/atendimentos/{id}/assumir   - Consultor assume
POST /api/atendimentos/{id}/resolver  - Finaliza atendimento
POST /api/admin/login       - Autenticação
GET  /api/admin/users       - Lista consultores
DELETE /api/admin/clients/{phone}     - LGPD exclusão
```

### 2.3 Admin Panel (Next.js)

**Porta**: 3000

**Responsabilidades**:
- Interface de usuário para consultores e admins
- Autenticação via NextAuth.js
- Chat em tempo real (Socket.IO)
- Dashboard e métricas

**Páginas**:
```
/login      - Tela de login
/           - Dashboard
/chat       - Central de atendimento
/usuarios   - Gerenciamento de consultores (admin only)
/config     - Configurações
```

---

## 3. Sistema de Filas de Atendimento

### 3.1 Estados do Atendimento

O sistema usa uma **máquina de estados** armazenada no PostgreSQL:

```sql
CREATE TYPE status_enum AS ENUM ('bot', 'waiting', 'human', 'resolved');

CREATE TABLE atendimentos (
    id UUID PRIMARY KEY,
    phone VARCHAR(60) NOT NULL,
    status status_enum DEFAULT 'bot',
    consultor_id UUID REFERENCES usuarios(id),
    ...
);
```

### 3.2 Fluxo da Fila

```
┌────────────────────────────────────────────────────────────────────┐
│                         CICLO DE VIDA                               │
├────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ① NOVO CLIENTE                                                     │
│     │                                                               │
│     ▼                                                               │
│  ┌──────────────────────┐                                          │
│  │ status = 'bot'       │  Bot processa automaticamente            │
│  │ consultor_id = NULL  │  (consulta CNPJ, menu, etc)              │
│  └──────────┬───────────┘                                          │
│             │                                                       │
│             │ Gatilhos de transbordo:                               │
│             │ • Cliente digita "atendente"                          │
│             │ • CNPJ com situação irregular                         │
│             │ • Serviço complexo (DAS, parcelamento)                │
│             │                                                       │
│  ② FILA DE ESPERA                                                   │
│             ▼                                                       │
│  ┌──────────────────────┐                                          │
│  │ status = 'waiting'   │  Aparece para consultores               │
│  │ consultor_id = NULL  │  na aba "Fila"                           │
│  └──────────┬───────────┘                                          │
│             │                                                       │
│             │ Consultor clica "Assumir"                             │
│             │                                                       │
│  ③ EM ATENDIMENTO                                                   │
│             ▼                                                       │
│  ┌──────────────────────┐                                          │
│  │ status = 'human'     │  Conversa 1:1 entre                      │
│  │ consultor_id = UUID  │  consultor e cliente                     │
│  └──────────┬───────────┘                                          │
│             │                                                       │
│             │ Consultor clica "Resolver"                            │
│             │                                                       │
│  ④ FINALIZADO                                                       │
│             ▼                                                       │
│  ┌──────────────────────┐                                          │
│  │ status = 'resolved'  │  Arquivado, disponível                   │
│  │ consultor_id = UUID  │  para métricas                           │
│  └──────────────────────┘                                          │
│                                                                     │
└────────────────────────────────────────────────────────────────────┘
```

### 3.3 Queries por Role

**Admin - Ver todos**:
```sql
SELECT * FROM atendimentos 
WHERE status IN ('waiting', 'human', 'bot')
ORDER BY created_at DESC;
```

**Consultor - Fila disponível**:
```sql
SELECT * FROM atendimentos 
WHERE status = 'waiting' 
  AND consultor_id IS NULL
ORDER BY created_at ASC;  -- FIFO
```

**Consultor - Meus atendimentos**:
```sql
SELECT * FROM atendimentos 
WHERE consultor_id = $1 
  AND status = 'human'
ORDER BY created_at DESC;
```

---

## 4. Concorrência e Múltiplos Clientes

### 4.1 Capacidade Atual

O sistema **já suporta múltiplos clientes simultâneos**:

| Componente | Característica | Limite Prático |
|------------|----------------|----------------|
| **WhatsApp Service** | Async (Node.js event loop) | ~100 msg/seg |
| **Core Service** | Async (FastAPI + asyncio) | ~500 req/seg |
| **PostgreSQL** | Connection pool (asyncpg) | ~100 conexões |
| **Redis** | In-memory | ~10.000 ops/seg |
| **Socket.IO** | WebSocket connections | ~1.000 conexões |

### 4.2 Como Funciona com Múltiplos Clientes

```
Cliente A ────┐
              │
Cliente B ────┼───▶ WhatsApp Service ───▶ Core Service ───▶ PostgreSQL
              │         (async)              (async)
Cliente C ────┘
              
Cada cliente tem seu próprio:
- Registro em 'atendimentos' (isolado por phone)
- Estado no Redis (state:{phone})
- Thread de processamento (async, não bloqueante)
```

**Exemplo de processamento paralelo**:
```python
# FastAPI processa requisições em paralelo automaticamente
@router.post("/webhook/whatsapp")
async def whatsapp_webhook(msg: WhatsAppMessage):
    # Cada chamada é independente
    # Não há bloqueio entre clientes diferentes
    response = await process_message(msg.phone, msg.message)
    return {"success": True}
```

### 4.3 Race Conditions Evitadas

**Problema**: Dois consultores clicam "Assumir" ao mesmo tempo.

**Solução** (no código atual):
```python
# atomic update com WHERE clause
result = await db.execute("""
    UPDATE atendimentos
    SET consultor_id = $1, status = 'human'
    WHERE id = $2 
      AND status = 'waiting'      -- Só atualiza se ainda está aguardando
      AND consultor_id IS NULL    -- E não foi assumido
""", consultor_id, atendimento_id)

if result == 0:
    raise HTTPException(400, "Atendimento já foi assumido")
```

---

## 5. Banco de Dados

### 5.1 Schema Principal

```sql
-- Consultores/Admins
usuarios (
    id UUID PRIMARY KEY,
    nome VARCHAR(100),
    email VARCHAR(255) UNIQUE,
    senha_hash VARCHAR(255),
    role VARCHAR(20) DEFAULT 'consultor',  -- 'admin' | 'consultor'
    ativo BOOLEAN DEFAULT true
)

-- Atendimentos
atendimentos (
    id UUID PRIMARY KEY,
    phone VARCHAR(60),
    cnpj VARCHAR(20),
    razao_social VARCHAR(255),
    status VARCHAR(20) DEFAULT 'bot',   -- 'bot' | 'waiting' | 'human' | 'resolved'
    consultor_id UUID REFERENCES usuarios(id),
    created_at TIMESTAMP,
    transferred_at TIMESTAMP,
    resolved_at TIMESTAMP
)

-- Mensagens
mensagens (
    id UUID PRIMARY KEY,
    atendimento_id UUID REFERENCES atendimentos(id),
    sender VARCHAR(10),      -- 'cliente' | 'bot' | 'consultor'
    content TEXT,
    media_type VARCHAR(20),  -- 'image' | 'document' | 'audio' | NULL
    media_url TEXT,
    created_at TIMESTAMP
)
```

### 5.2 Índices para Performance

```sql
CREATE INDEX idx_atendimentos_phone ON atendimentos(phone);
CREATE INDEX idx_atendimentos_status ON atendimentos(status);
CREATE INDEX idx_atendimentos_consultor ON atendimentos(consultor_id);
CREATE INDEX idx_mensagens_atendimento ON mensagens(atendimento_id);
```

---

## 6. Deploy em Produção

### 6.1 Opções de Hospedagem

| Opção | Custo/mês | Prós | Contras |
|-------|-----------|------|---------|
| **VPS Simples** (Contabo, DO, Vultr) | R$ 50-100 | Controle total, Docker direto | Manutenção manual |
| **Railway/Render** | R$ 100-200 | Deploy fácil, auto-scale | Menos controle |
| **AWS ECS + RDS** | R$ 200-500 | Enterprise-grade | Complexidade |

**Recomendação para MVP**: VPS com 4GB RAM, Docker Compose.

### 6.2 Configuração de Produção

**docker-compose.prod.yml** (exemplo):
```yaml
services:
  admin-panel:
    build: ./admin-panel
    environment:
      - NEXTAUTH_URL=https://seu-dominio.com.br
      - CORE_SERVICE_URL=http://core-service:8000
    
  core-service:
    build: ./core-service
    environment:
      - POSTGRES_HOST=postgres
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
      - ASAAS_ENVIRONMENT=production
    
  postgres:
    image: postgres:16-alpine
    volumes:
      - postgres_data:/var/lib/postgresql/data
    environment:
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
```

### 6.3 Nginx (Reverse Proxy)

```nginx
server {
    server_name balcaomei.com.br;
    
    # Admin Panel
    location / {
        proxy_pass http://localhost:3000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
    }
    
    # Core API
    location /api/ {
        proxy_pass http://localhost:8000;
    }
    
    # Socket.IO (WhatsApp Service)
    location /socket.io/ {
        proxy_pass http://localhost:3006;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
    }
    
    # SSL (Let's Encrypt)
    listen 443 ssl;
    ssl_certificate /etc/letsencrypt/live/balcaomei.com.br/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/balcaomei.com.br/privkey.pem;
}
```

---

## 7. Escalabilidade e Limites

### 7.1 Limites Atuais (Estimados)

| Métrica | Limite Confortável | Gargalo |
|---------|-------------------|---------|
| Clientes simultâneos | 50-100 | WhatsApp rate limits |
| Mensagens/minuto | 200-300 | WhatsApp API |
| Consultores online | 20-30 | Socket.IO connections |
| Atendimentos/dia | 500-1000 | PostgreSQL |

### 7.2 Quando Escalar

**Sinais de que precisa escalar**:
- Latência > 2 segundos
- Filas de mensagens acumulando
- PostgreSQL > 80% CPU
- Redis memory > 80%

### 7.3 Estratégias de Escala

| Fase | Quando | O que fazer |
|------|--------|-------------|
| **1** | 0-500 atend/dia | Docker Compose em VPS único |
| **2** | 500-2000 atend/dia | PostgreSQL managed (RDS), Redis managed |
| **3** | 2000+ atend/dia | Kubernetes, múltiplas instâncias, load balancer |

---

## 8. Recomendações de Melhoria

### 8.1 Curto Prazo (Implementar Agora)

| Melhoria | Impacto | Esforço |
|----------|---------|---------|
| **Message Queue (BullMQ)** | Alto | Médio |
| Desacopla processamento de mensagens | |
| Retry automático em falhas | |

```javascript
// Exemplo com BullMQ
const messageQueue = new Queue('messages');

// Producer (WhatsApp Service)
await messageQueue.add('process', { phone, message });

// Consumer (Worker)
const worker = new Worker('messages', async (job) => {
    await processMessage(job.data.phone, job.data.message);
});
```

| Melhoria | Impacto | Esforço |
|----------|---------|---------|
| **Database Connection Pool** | Alto | Baixo |
| Já implementado (asyncpg) | |
| Ajustar `min_size` e `max_size` | |

```python
# Já no código
pool = await asyncpg.create_pool(
    dsn, 
    min_size=5, 
    max_size=20  # Aumentar se necessário
)
```

### 8.2 Médio Prazo (Próximos 3 meses)

| Melhoria | Benefício |
|----------|-----------|
| **WebSocket rooms por atendimento** | Notificações só para quem precisa |
| **Paginação de mensagens** | Evita carregar histórico enorme |
| **Cache de CNPJ no Redis** | Reduz requests à BrasilAPI |
| **Healthcheck endpoints detalhados** | Monitoramento automático |

### 8.3 Longo Prazo (6+ meses)

| Melhoria | Benefício |
|----------|-----------|
| **Múltiplos números WhatsApp** | Escala horizontal de volume |
| **Microservice isolation** | Deploy independente |
| **Event Sourcing** | Auditoria completa |
| **Real-time analytics** | Dashboards em tempo real |

---

## 📊 Métricas para Monitorar

```
┌─────────────────────────────────────────────────────────┐
│                    DASHBOARD OPS                         │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  LATÊNCIA          THROUGHPUT         ERROS             │
│  ┌────────┐        ┌────────┐        ┌────────┐        │
│  │  120ms │        │ 45/min │        │  0.1%  │        │
│  │   ▼    │        │   ▲    │        │   ▼    │        │
│  └────────┘        └────────┘        └────────┘        │
│                                                          │
│  FILA ESPERA       ATIVOS            CONSULTORES        │
│  ┌────────┐        ┌────────┐        ┌────────┐        │
│  │   3    │        │   12   │        │  5/8   │        │
│  │clientes│        │atendim.│        │ online │        │
│  └────────┘        └────────┘        └────────┘        │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

**Ferramentas recomendadas**:
- **UptimeRobot** (grátis) - Verificação de disponibilidade
- **Sentry** - Tracking de erros
- **Grafana + Prometheus** - Métricas detalhadas (fase 2)

---

## ✅ Checklist de Produção

- [ ] PostgreSQL com senha forte
- [ ] Redis com senha (requirepass)
- [ ] HTTPS configurado (Let's Encrypt)
- [ ] Backup automático diário
- [ ] Logs centralizados
- [ ] Alertas de erro configurados
- [ ] Rate limiting ativo
- [ ] Monitoramento de uptime
- [ ] Documentação operacional
