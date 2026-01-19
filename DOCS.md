# Balcão Virtual MEI - Documentação Técnica Completa

> **Versão**: 0.3.0-alpha  
> **Última Atualização**: Janeiro 2026  
> **Status**: MVP Funcional (DAS pendente por CAPTCHA)

---

## 📋 Índice

1. [Visão Geral do Projeto](#1-visão-geral-do-projeto)
2. [Stack Tecnológica](#2-stack-tecnológica)
3. [Arquitetura do Sistema](#3-arquitetura-do-sistema)
4. [Estrutura do Projeto](#4-estrutura-do-projeto)
5. [Componentes Implementados](#5-componentes-implementados)
6. [Banco de Dados](#6-banco-de-dados)
7. [Fluxos de Negócio](#7-fluxos-de-negócio)
8. [APIs e Endpoints](#8-apis-e-endpoints)
9. [Guia de Operação](#9-guia-de-operação)
10. [Roadmap e Pendências](#10-roadmap-e-pendências)

---

## 1. Visão Geral do Projeto

### 1.1 Problema

Microempreendedores Individuais (MEIs) frequentemente enfrentam dificuldades para:
- Regularizar pendências fiscais
- Emitir guias DAS atrasadas
- Consultar situação cadastral
- Obter suporte contábil acessível

### 1.2 Solução

O **Balcão Virtual MEI** é uma plataforma de atendimento automatizado via WhatsApp que oferece:
- **Consulta automatizada de CNPJ** com análise da situação cadastral
- **Geração de guias DAS** via automação de portais governamentais
- **Transbordo inteligente** para consultores humanos em casos complexos
- **Cobrança integrada** via Pix (Mercado Pago)

### 1.3 Modelo de Negócio

```
Cliente envia mensagem → Bot coleta CNPJ → Verifica situação
    ↓
Caso Simples: Bot resolve automaticamente (R$ 30)
Caso Complexo: Transbordo para consultor humano (R$ 50+)
```

---

## 2. Stack Tecnológica

### 2.1 Backend

| Componente | Tecnologia | Versão | Função |
|------------|------------|--------|--------|
| **Core Service** | Python + FastAPI | 3.10+ / 0.112 | Orquestração, APIs, lógica de negócio |
| **WhatsApp Service** | Node.js + Baileys | 23.x / 7.0 | Conexão WhatsApp, envio/recebimento |
| **Banco de Dados** | PostgreSQL | 16 (Alpine) | Persistência de dados |
| **Cache/State** | Redis | 7 (Alpine) | Máquina de estados, sessões |

### 2.2 Frontend

| Componente | Tecnologia | Versão | Função |
|------------|------------|--------|--------|
| **Admin Panel** | Next.js | 15.x | Interface para consultores |
| **Estilização** | Tailwind CSS | 4.x | Sistema de design responsivo |
| **Ícones** | Lucide React | Latest | Iconografia consistente |
| **Real-time** | Socket.IO Client | 4.8 | Atualizações instantâneas |

### 2.3 Infraestrutura

| Componente | Tecnologia | Função |
|------------|------------|--------|
| **Containerização** | Docker + Compose | Orquestração de serviços |
| **Proxy** | Next.js Rewrites | Roteamento API transparente |

### 2.4 Dependências Principais

**Core Service (Python)**:
```
fastapi, uvicorn, pydantic-settings, asyncpg, redis, httpx, openai, passlib
```

**WhatsApp Service (Node.js)**:
```
@whiskeysockets/baileys, express, socket.io, ioredis, pino, qrcode-terminal, dotenv
```

**Admin Panel (Next.js)**:
```
next, react, tailwindcss, lucide-react, socket.io-client, date-fns, clsx
```

---

## 3. Arquitetura do Sistema

### 3.1 Diagrama de Componentes

```
┌─────────────────────────────────────────────────────────────────┐
│                        CLIENTE (WhatsApp)                        │
└─────────────────────────┬───────────────────────────────────────┘
                          │ Mensagens via API WhatsApp
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    WHATSAPP SERVICE (Node.js)                    │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │   Baileys    │  │  Socket.IO   │  │   Express REST API   │   │
│  │  Connection  │  │   Server     │  │ /send, /qr, /health  │   │
│  └──────────────┘  └──────────────┘  └──────────────────────┘   │
│                          Porta: 3006                             │
└─────────────────────────┬───────────────────────────────────────┘
                          │ HTTP POST /api/webhook/whatsapp
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                     CORE SERVICE (FastAPI)                       │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │  Webhooks    │  │   Services   │  │      API Routes      │   │
│  │  Receiver    │  │ Conversation │  │   /api/atendimentos  │   │
│  │              │  │    CNPJ      │  │   /api/mensagens     │   │
│  │              │  │   Payment    │  │   /api/assumir       │   │
│  └──────────────┘  └──────────────┘  └──────────────────────┘   │
│                          Porta: 8000                             │
└──────────┬──────────────────┬───────────────────┬───────────────┘
           │                  │                   │
           ▼                  ▼                   ▼
┌──────────────────┐  ┌──────────────┐  ┌──────────────────────┐
│    PostgreSQL    │  │    Redis     │  │    Admin Panel       │
│   Porta: 5433    │  │  Porta: 6379 │  │    (Next.js)         │
│                  │  │              │  │    Porta: 3000       │
│  - usuarios      │  │  - state:*   │  │                      │
│  - atendimentos  │  │  - session:* │  │  - Dashboard         │
│  - mensagens     │  │              │  │  - Chat Real-time    │
│  - pagamentos    │  │              │  │  - Transbordo        │
│  - consultas_cnpj│  │              │  │                      │
└──────────────────┘  └──────────────┘  └──────────────────────┘
```

### 3.2 Fluxo de Dados

```mermaid
sequenceDiagram
    participant C as Cliente (WhatsApp)
    participant WS as WhatsApp Service
    participant CS as Core Service
    participant DB as PostgreSQL
    participant RD as Redis
    participant AP as Admin Panel

    C->>WS: Envia mensagem
    WS->>RD: Verifica estado (TRANSFERRED?)
    alt Estado = TRANSFERRED
        WS->>AP: Emite new_message (Socket.IO)
        Note over AP: Consultor vê em tempo real
    else Estado = BOT
        WS->>CS: POST /api/webhook/whatsapp
        CS->>RD: Obtém/atualiza estado
        CS->>DB: Persiste mensagem
        CS->>CS: Processa (máquina de estados)
        CS->>WS: POST /send (resposta)
        WS->>C: Envia resposta
        WS->>AP: Emite message_sent (Socket.IO)
    end
```

---

## 4. Estrutura do Projeto

```
consultoria/
├── 📄 README.md                    # Documentação inicial
├── 📄 DOCS.md                      # Esta documentação
├── 📄 .env.example                 # Template de variáveis
├── 📄 .gitignore                   # Arquivos ignorados
├── 📄 docker-compose.yml           # Orquestração Docker
├── 📄 setup_and_run.sh             # Script de inicialização
├── 📄 scan_qr.html                 # Página para escanear QR
│
├── 📁 whatsapp-service/            # Serviço Node.js
│   ├── 📄 package.json
│   ├── 📄 Dockerfile
│   ├── 📄 .env
│   └── 📁 src/
│       ├── 📄 index.js             # Entry point + Express + Socket.IO
│       ├── 📄 connection.js        # Baileys + handlers de mensagem
│       └── 📄 routes.js            # API REST
│
├── 📁 core-service/                # Serviço Python
│   ├── 📄 pyproject.toml
│   ├── 📄 Dockerfile
│   ├── 📄 .env
│   └── 📁 src/
│       ├── 📄 main.py              # FastAPI app + lifespan
│       ├── 📄 config.py            # Pydantic Settings
│       ├── 📄 database.py          # Pool PostgreSQL (asyncpg)
│       ├── 📄 redis_client.py      # Cliente Redis + helpers
│       ├── 📁 api/
│       │   ├── 📄 routes.py        # Endpoints Admin Panel
│       │   └── 📄 webhooks.py      # Webhooks externos
│       └── 📁 services/
│           ├── 📄 conversation.py  # Máquina de estados
│           ├── 📄 cnpj.py          # Consulta BrasilAPI
│           ├── 📄 payment.py       # Mercado Pago (simulado)
│           ├── 📄 transbordo.py    # Sistema de transbordo
│           └── 📄 whatsapp.py      # Cliente HTTP WhatsApp
│
├── 📁 admin-panel/                 # Frontend Next.js
│   ├── 📄 package.json
│   ├── 📄 next.config.ts           # Proxy para Core Service
│   └── 📁 src/
│       ├── 📁 app/
│       │   ├── 📄 layout.tsx       # Layout principal
│       │   ├── 📄 page.tsx         # Dashboard
│       │   ├── 📄 globals.css      # Tailwind + tema
│       │   └── 📁 chat/
│       │       └── 📄 page.tsx     # Interface de chat
│       ├── 📁 components/
│       │   ├── 📁 layout/
│       │   │   └── 📄 Sidebar.tsx
│       │   └── 📁 ui/
│       │       └── 📄 Card.tsx
│       └── 📁 lib/
│           └── 📄 utils.ts         # cn() helper
│
└── 📁 scripts/
    └── 📄 init-db.sql              # Schema PostgreSQL
```

---

## 5. Componentes Implementados

### 5.1 WhatsApp Service

#### 5.1.1 Conexão (connection.js)

```javascript
// Funcionalidades implementadas:
- Autenticação via QR Code (useMultiFileAuthState)
- Reconexão automática (exceto logout manual)
- Extração de mensagem (texto, imagem, documento, áudio)
- Roteamento: BOT vs TRANSFERRED
- Emissão de eventos Socket.IO para Admin Panel
```

**Estados de Conexão**:
| Estado | Descrição |
|--------|-----------|
| `disconnected` | Sem conexão ativa |
| `waiting_qr` | Aguardando escaneamento do QR |
| `connected` | Sessão ativa e operacional |

#### 5.1.2 Rotas (routes.js)

| Método | Endpoint | Função |
|--------|----------|--------|
| GET | `/health` | Health check do serviço |
| GET | `/status` | Status detalhado da conexão |
| GET | `/qr` | Retorna QR code atual (base64) |
| POST | `/send` | Envia mensagem de texto |
| POST | `/send-document` | Envia documento/PDF |
| POST | `/send-from-admin` | Envio em nome do consultor |

---

### 5.2 Core Service

#### 5.2.1 Máquina de Estados (conversation.py)

```python
class ConversationState(Enum):
    INITIAL = "INITIAL"           # Início do atendimento
    WAITING_CNPJ = "WAITING_CNPJ" # Aguardando CNPJ do cliente
    WAITING_PAYMENT = "WAITING_PAYMENT"  # Aguardando Pix
    WAITING_CREDENTIALS = "WAITING_CREDENTIALS"  # Credenciais gov
    PROCESSING = "PROCESSING"     # Processando solicitação
    DELIVERED = "DELIVERED"       # Entrega concluída
    TRANSFERRED = "TRANSFERRED"   # Em atendimento humano
```

**Transições**:
```
INITIAL → (mensagem) → WAITING_CNPJ
WAITING_CNPJ → (CNPJ válido) → WAITING_PAYMENT
WAITING_CNPJ → (CNPJ irregular) → TRANSFERRED (transbordo)
WAITING_PAYMENT → (pagamento confirmado) → PROCESSING
```

#### 5.2.2 Transbordo Automático (transbordo.py)

**Gatilhos por Situação Cadastral**:
- `inapta`, `baixada`, `suspensa`, `nula`

**Gatilhos por Palavras-Chave**:
- "dívida ativa", "parcelamento", "exclusão"
- "desenquadramento", "falar com humano", "atendente"

#### 5.2.3 Serviços Auxiliares

| Serviço | Arquivo | Função |
|---------|---------|--------|
| CNPJ | `cnpj.py` | Consulta BrasilAPI + cache em PostgreSQL |
| WhatsApp | `whatsapp.py` | Cliente HTTP para envio de mensagens |
| Payment | `payment.py` | Integração Mercado Pago (simulada) |

---

### 5.3 Admin Panel

#### 5.3.1 Dashboard (page.tsx)

- Cards de métricas (mockados): Total do dia, Pendentes, Finalizados, Faturamento
- Tabela de atendimentos recentes
- Navegação via Sidebar

#### 5.3.2 Chat Interface (chat/page.tsx)

**Funcionalidades**:
- Lista de atendimentos com badges de status
- Janela de conversa com histórico completo
- Diferenciação visual: Cliente (direita), Bot (esquerda cinza), Consultor (esquerda verde)
- Campo de envio de mensagens
- Botão "Assumir Conversa" para transbordo manual

**Integração Socket.IO**:
```typescript
// Eventos recebidos:
socket.on('new_message', ...) // Mensagem do cliente
socket.on('message_sent', ...) // Confirmação de envio

// Conexão:
const socket = io('http://localhost:3006')
```

#### 5.3.3 Proxy Reverso (next.config.ts)

```typescript
rewrites: async () => [
  {
    source: '/api/:path*',
    destination: 'http://127.0.0.1:8000/api/:path*'
  }
]
```

---

## 6. Banco de Dados

### 6.1 Schema (init-db.sql)

```sql
-- Consultores do sistema
CREATE TABLE usuarios (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nome VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    senha_hash VARCHAR(255) NOT NULL,
    ativo BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Atendimentos/conversas
CREATE TABLE atendimentos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    phone VARCHAR(60) NOT NULL,
    cnpj VARCHAR(20),
    razao_social VARCHAR(255),
    status VARCHAR(20) DEFAULT 'bot' 
        CHECK (status IN ('bot', 'waiting', 'human', 'resolved')),
    transfer_reason VARCHAR(255),
    consultor_id UUID REFERENCES usuarios(id),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    transferred_at TIMESTAMP WITH TIME ZONE,
    resolved_at TIMESTAMP WITH TIME ZONE
);

-- Histórico de mensagens
CREATE TABLE mensagens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    atendimento_id UUID NOT NULL REFERENCES atendimentos(id),
    sender VARCHAR(10) NOT NULL 
        CHECK (sender IN ('cliente', 'bot', 'consultor')),
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Pagamentos Pix
CREATE TABLE pagamentos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    atendimento_id UUID NOT NULL REFERENCES atendimentos(id),
    external_id VARCHAR(255),
    valor_centavos INTEGER NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' 
        CHECK (status IN ('pending', 'approved', 'rejected', 'expired')),
    pix_copia_cola TEXT,
    pix_qrcode_base64 TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    paid_at TIMESTAMP WITH TIME ZONE
);

-- Cache de consultas CNPJ
CREATE TABLE consultas_cnpj (
    cnpj VARCHAR(14) PRIMARY KEY,
    dados JSONB NOT NULL,
    consultado_em TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

### 6.2 Estados Redis

| Chave | Valor | TTL | Descrição |
|-------|-------|-----|-----------|
| `state:{phone}` | `WAITING_CNPJ`, `TRANSFERRED`, etc | 24h | Estado atual da conversa |
| `session:{phone}` | JSON com dados da sessão | 24h | Dados acumulados (CNPJ, etc) |

---

## 7. Fluxos de Negócio

### 7.1 Atendimento Automatizado (Happy Path)

```
1. Cliente envia "Oi" via WhatsApp
2. Bot responde com saudação + solicita CNPJ
3. Cliente envia CNPJ
4. Bot consulta BrasilAPI
5. Se CNPJ regular:
   - Bot solicita pagamento (Pix R$ 30)
   - Cliente paga
   - Webhook confirma
   - Bot solicita credenciais gov.br
   - Bot processa e entrega resultado
6. Se CNPJ irregular → Transbordo
```

### 7.2 Transbordo Humano

```
1. Gatilho detectado (palavra-chave ou situação irregular)
2. Estado Redis → TRANSFERRED
3. Status DB → 'waiting'
4. Bot avisa cliente: "Um consultor vai te atender"
5. Consultor vê no Admin Panel
6. Consultor clica "Assumir Conversa"
7. Status DB → 'human', consultor_id preenchido
8. Consultor responde pelo Admin Panel
9. Mensagens chegam direto (bot silenciado)
10. Consultor clica "Resolver" quando finalizar
```

---

## 8. APIs e Endpoints

### 8.1 Core Service (FastAPI)

#### Atendimentos

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| GET | `/api/atendimentos` | Lista todos (query: `?status=waiting`) |
| GET | `/api/atendimentos/{id}` | Detalhes de um atendimento |
| GET | `/api/atendimentos/{id}/mensagens` | Histórico de mensagens |
| POST | `/api/atendimentos/{id}/mensagens` | Enviar mensagem (consultor) |
| POST | `/api/atendimentos/{id}/assumir` | Assumir atendimento |
| POST | `/api/atendimentos/{id}/resolver` | Marcar como resolvido |

#### Webhooks

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| POST | `/api/webhook/whatsapp` | Recebe mensagens do WhatsApp Service |
| POST | `/api/webhook/payment` | Notificação de pagamento |

### 8.2 WhatsApp Service (Express)

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| GET | `/health` | Health check |
| GET | `/status` | Status da conexão |
| GET | `/qr` | QR code para autenticação |
| POST | `/send` | Enviar mensagem `{phone, message}` |
| POST | `/send-document` | Enviar documento `{phone, buffer, filename}` |
| POST | `/send-from-admin` | Envio do consultor `{phone, message, consultorId}` |

---

## 9. Guia de Operação

### 9.1 Requisitos

- Docker + Docker Compose v2
- Node.js 20+
- Python 3.10+
- PostgreSQL 16 (via Docker)
- Redis 7 (via Docker)

### 9.2 Configuração Inicial

```bash
# 1. Clonar/acessar projeto
cd /home/guilherme/Projects/consultoria

# 2. Copiar variáveis de ambiente
cp .env.example .env
# Editar conforme necessário

# 3. Executar setup completo
./setup_and_run.sh
```

### 9.3 Comandos Úteis

```bash
# Iniciar ambiente completo
./setup_and_run.sh

# Resetar tudo (limpa sessões, banco, logs)
./setup_and_run.sh --reset

# Monitorar logs em tempo real
tail -f whatsapp.log   # Bot WhatsApp
tail -f core.log       # Core Service
tail -f admin.log      # Admin Panel

# Verificar portas ativas
netstat -tunlp | grep -E ":3000|:3006|:8000"

# Verificar containers Docker
docker ps
```

### 9.4 URLs de Acesso

| Serviço | URL | Função |
|---------|-----|--------|
| Admin Panel | http://localhost:3000 | Dashboard |
| Chat | http://localhost:3000/chat | Interface de atendimento |
| QR Code | http://localhost:8080/scan_qr.html | Conectar WhatsApp |
| Core API | http://localhost:8000/docs | Swagger/OpenAPI |
| WhatsApp Health | http://localhost:3006/health | Status da conexão |

---

## 10. Roadmap e Pendências

### 10.1 Implementado ✅

| Componente | Status | Observações |
|------------|--------|-------------|
| Docker Compose | ✅ | Postgres, Redis, todos os serviços |
| Schema PostgreSQL | ✅ | 5 tabelas + índices |
| WhatsApp Connection | ✅ | QR, reconexão, handlers |
| Máquina de Estados | ✅ | 7 estados, transições |
| Consulta CNPJ | ✅ | BrasilAPI + cache + verificação MEI |
| Transbordo Automático | ✅ | Keywords + situação irregular |
| Admin Dashboard | ✅ | Métricas + Chat |
| Transbordo Manual | ✅ | Botão "Assumir" |
| Menu de Serviços | ✅ | Opções 1-6 → Transbordo |
| Pagamento Fake | ✅ | Simulação para testes |
| Script de Setup | ✅ | `setup_and_run.sh` com --reset |

### 10.2 Pendente - Fase 7: Pagamentos Reais ⏸️

| Item | Prioridade | Complexidade |
|------|------------|--------------|
| SDK Mercado Pago | Alta | Média |
| Webhook de confirmação real | Alta | Média |
| Timeout de pagamento | Média | Baixa |
| HTTPS/Domínio produção | Alta | Média |

### 10.3 Pendente - Fase 8: Automação Gov (DAS) ⏸️

| Item | Prioridade | Status |
|------|------------|--------|
| Playwright para PGMEI | Média | **Bloqueado por CAPTCHA** |
| Integração 2Captcha | Média | Não iniciado |
| Modo semi-manual | Baixa | Alternativa futura |

> **Nota**: O portal PGMEI possui CAPTCHA invisível que impede automação.
> Todas as solicitações de DAS vão para transbordo humano até solução.

### 10.4 Pendente - Fase 9: Inteligência Artificial ⏸️

| Item | Prioridade | Complexidade |
|------|------------|--------------|
| Integração OpenAI GPT-4o-mini | Baixa | Média |
| Classificação de intenção | Baixa | Média |
| Tira-dúvidas RAG | Baixa | Alta |

### 10.5 Melhorias Técnicas ⏸️

| Item | Prioridade | Complexidade |
|------|------------|--------------|
| Autenticação Admin (NextAuth) | Alta | Média |
| Testes automatizados | Média | Média |
| CI/CD (GitHub Actions) | Média | Baixa |
| Deploy produção | Alta | Alta |
| Logs estruturados | Baixa | Média |

---

## 📄 Licença

Projeto proprietário - Todos os direitos reservados.

---

*Documentação gerada em Janeiro 2026*
