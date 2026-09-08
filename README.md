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

### Pré-requisitos

- Docker e Docker Compose
- Node.js e npm
- Python 3.11 ou superior, com suporte a ambientes virtuais (`python3-venv` no Debian/Ubuntu)

> O projeto instala as dependências Python em `core-service/.venv`, um ambiente virtual local. Isso evita o erro `externally-managed-environment` ao tentar instalar pacotes no Python gerenciado pelo sistema operacional.

```bash
# 1. Copiar variáveis de ambiente
cp .env.example .env

# 2. Executar setup completo (cria core-service/.venv automaticamente)
./setup_and_run.sh

# 3. Ver QR code do WhatsApp
# Acesse http://localhost:8080/scan_qr.html
```

Em Debian/Ubuntu, se a criação do ambiente virtual falhar, instale o suporte necessário e execute o setup novamente:

```bash
sudo apt update
sudo apt install python3-venv
./setup_and_run.sh
```

Não use `sudo pip install` nem `pip install --break-system-packages`: ambos podem alterar pacotes que pertencem ao sistema operacional. Para reinstalar apenas as dependências do Core Service manualmente, use:

```bash
cd core-service
.venv/bin/python -m pip install .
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
