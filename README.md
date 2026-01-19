# Balcão Virtual MEI

Bot de WhatsApp para atendimento automatizado a Microempreendedores Individuais (MEI).

## 🎯 Funcionalidades

- ✅ Consulta automática situação do CNPJ (BrasilAPI)
- ✅ Verificação se é optante do Simples/MEI
- ✅ Pagamento via Pix (simulado)
- ✅ Menu de serviços pós-pagamento
- ✅ Transbordo para consultor humano
- ⏸️ Geração de DAS (pendente - CAPTCHA no portal)

## 🏗️ Arquitetura

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  WhatsApp       │────▶│  Core Service   │────▶│  BrasilAPI      │
│  Service        │     │  (Python)       │     │  (CNPJ)         │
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

# 2. Executar setup completo
./setup_and_run.sh

# 3. Ver QR code do WhatsApp
# Acesse http://localhost:8080/scan_qr.html
```

## 📁 Estrutura

```
├── whatsapp-service/   # Node.js - Conexão WhatsApp (Baileys)
├── core-service/       # Python - Lógica de negócio (FastAPI)
├── admin-panel/        # Next.js - Painel dos consultores
├── playwright-service/ # Node.js - Automação portais (em dev)
└── scripts/            # Scripts auxiliares
```

## 🔧 Portas

| Serviço | Porta | URL |
|---------|-------|-----|
| Admin Panel | 3000 | http://localhost:3000 |
| WhatsApp Service | 3006 | http://localhost:3006 |
| Core Service | 8000 | http://localhost:8000 |
| QR Code Page | 8080 | http://localhost:8080/scan_qr.html |

## 📋 Status do Projeto

- **Fase 1-5**: ✅ Concluídas
- **Fase 6**: ✅ Menu de serviços (DAS → transbordo)
- **Fase 7**: ⏸️ Pagamento real
- **Fase 8**: ⏸️ Integração IA

## 📝 Licença

Proprietário - Todos os direitos reservados.

