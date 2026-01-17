# Balcão Virtual MEI

Bot de WhatsApp para atendimento automatizado a Microempreendedores Individuais (MEI).

## 🎯 Funcionalidades

- ✅ Consulta situação do CNPJ
- ✅ Geração de guia DAS (Simples Nacional)
- ✅ Pagamento via Pix
- ✅ Transbordo para consultor humano

## 🏗️ Arquitetura

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  WhatsApp       │────▶│  Core Service   │────▶│  Portais Gov    │
│  Service        │     │  (Python)       │     │  (Automação)    │
│  (Node.js)      │◀────│                 │◀────│                 │
└─────────────────┘     └─────────────────┘     └─────────────────┘
                               │
                    ┌──────────┴──────────┐
                    ▼                     ▼
             ┌───────────┐         ┌───────────┐
             │  Redis    │         │ PostgreSQL│
             │  (Estado) │         │  (Dados)  │
             └───────────┘         └───────────┘
```

## 🚀 Quick Start

```bash
# 1. Copiar variáveis de ambiente
cp .env.example .env

# 2. Subir os containers
docker compose up -d

# 3. Ver QR code do WhatsApp
docker compose logs -f whatsapp-service
```

## 📁 Estrutura

```
├── whatsapp-service/   # Node.js - Conexão WhatsApp (Baileys)
├── core-service/       # Python - Lógica de negócio (FastAPI)
├── admin-panel/        # Next.js - Painel dos consultores
└── scripts/            # Scripts auxiliares
```

## 🔧 Desenvolvimento

```bash
# Rodar em dev (com hot reload)
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

## 📝 Licença

Proprietário - Todos os direitos reservados.
