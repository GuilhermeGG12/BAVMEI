#!/bin/bash

# =================================================================
# BALCÃO VIRTUAL MEI - Script de Configuração e Execução Total
# =================================================================

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}🚀 Iniciando Setup do Balcão Virtual MEI...${NC}\n"

# 0. Verificação de RESET
if [[ "$1" == "--reset" ]]; then
    echo -e "${RED}⚠️  MODO RESET ATIVADO: Limpando TUDO...${NC}"
    
    # Mata processos
    pkill -f "uvicorn" || true
    pkill -f "node src/index.js" || true
    pkill -f "next-server" || true
    
    # Limpa Docker (volumes do Postgres e Redis)
    docker compose down -v 2>/dev/null || true
    
    # Limpa sessões do WhatsApp
    rm -rf whatsapp-service/sessions/*
    
    # Limpa logs
    rm -f *.log
    
    echo -e "${GREEN}✨ Limpeza concluída.${NC}\n"
fi

# 1. Limpeza de processos antigos
echo -e "${YELLOW}🧹 Limpando processos e portas...${NC}"
pkill -f "uvicorn" || true
pkill -f "node src/index.js" || true
pkill -f "next-server" || true
pkill -f "http.server 8080" || true
fuser -k 8000/tcp 3006/tcp 3000/tcp 8080/tcp 2>/dev/null || true

# 2. Infraestrutura (Postgres e Redis via Docker)
echo -e "${YELLOW}🐳 Subindo Banco de Dados e Redis (Docker)...${NC}"
docker compose up -d postgres redis
sleep 3

# 2.1 Migração do banco (aplica alterações de schema)
echo -e "${YELLOW}🔧 Aplicando migrações do banco...${NC}"
docker exec balcao-postgres psql -U balcao -d balcao -c "
  ALTER TABLE mensagens DROP CONSTRAINT IF EXISTS mensagens_sender_check;
  ALTER TABLE mensagens ADD CONSTRAINT mensagens_sender_check CHECK (sender IN ('cliente', 'bot', 'consultor', 'user', 'consultant'));
" 2>/dev/null || echo "  (Tabela ainda não existe, será criada pelo init-db.sql)"

# 3. Core Service (Python)
echo -e "${GREEN}🐍 Configurando Core Service...${NC}"
cd core-service
[ ! -f .env ] && cp ../.env.example .env && echo "⚠️ .env criado para Core. Edite se necessário."
if [ ! -x .venv/bin/python ]; then
    echo -e "${YELLOW}Criando ambiente virtual Python em core-service/.venv...${NC}"
    python3 -m venv .venv || {
        echo -e "${RED}Não foi possível criar o ambiente virtual. Instale python3-venv (ou python3-full) e tente novamente.${NC}"
        exit 1
    }
fi
.venv/bin/python -m pip install .
.venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 > ../core.log 2>&1 &
CORE_PID=$!
cd ..

# 4. WhatsApp Service (Node.js)
echo -e "${GREEN}📱 Configurando WhatsApp Service...${NC}"
cd whatsapp-service
[ ! -f .env ] && echo "NODE_ENV=development\nWHATSAPP_SERVICE_PORT=3006\nREDIS_HOST=localhost\nREDIS_PORT=6379\nCORE_SERVICE_URL=http://localhost:8000" > .env
npm install
npm start > ../whatsapp.log 2>&1 &
WS_PID=$!
cd ..

# 5. Admin Panel (Next.js)
echo -e "${GREEN}💻 Configurando Admin Panel...${NC}"
cd admin-panel
[ ! -f .env ] && echo "NEXTAUTH_SECRET=secret_token_123\nNEXTAUTH_URL=http://localhost:3000\nCORE_SERVICE_URL=http://localhost:8000" > .env
npm install
npm run dev > ../admin.log 2>&1 &
ADMIN_PID=$!
cd ..

# 6. QR Server (Auxiliar)
echo -e "${GREEN}🔍 Iniciando QR Server...${NC}"
/usr/bin/python3 -m http.server 8080 > qr_server.log 2>&1 &
QR_PID=$!

echo -e "\n${BLUE}=====================================================${NC}"
echo -e "${GREEN}✨ AMBIENTE PRONTO PARA USO!${NC}"
echo -e "-----------------------------------------------------"
echo -e "🌍 Painel Admin:   ${BLUE}http://localhost:3000${NC}"
echo -e "💬 Chat:           ${BLUE}http://localhost:3000/chat${NC}"
echo -e "📸 Escanear QR:    ${BLUE}http://localhost:8080/scan_qr.html${NC}"
echo -e "-----------------------------------------------------"
echo -e "Logs principais na raiz: core.log, whatsapp.log, admin.log"
echo -e "${YELLOW}Aguarde ~10s para o Next.js e o WhatsApp inicializarem.${NC}"
echo -e "Pressione CTRL+C para encerrar tudo."
echo -e "${BLUE}=====================================================${NC}\n"

trap "kill $CORE_PID $WS_PID $ADMIN_PID $QR_PID; docker compose stop postgres redis; echo -e '\n${RED}🛑 Tudo encerrado.${NC}'; exit" INT
wait
