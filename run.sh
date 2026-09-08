#!/bin/bash

# =================================================================
# BALCÃO VIRTUAL MEI - Script de Inicialização Unificado
# =================================================================

# Cores para o terminal
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}🚀 Iniciando ambiente Balcão Virtual MEI...${NC}\n"

# 1. Limpeza de processos antigos
echo -e "${YELLOW}🧹 Limpando processos anteriores...${NC}"
pkill -f "uvicorn" || true
pkill -f "node src/index.js" || true
pkill -f "next-server" || true
pkill -f "http.server 8080" || true
fuser -k 8000/tcp 3006/tcp 3000/tcp 8080/tcp 2>/dev/null || true

# 2. Inicialização do Core Service (Python)
echo -e "${GREEN}🐍 Iniciando Core Service (Porta 8000)...${NC}"
cd core-service
if [ ! -x .venv/bin/python ]; then
    echo -e "${RED}Ambiente virtual não encontrado. Execute ./setup_and_run.sh primeiro.${NC}"
    exit 1
fi
.venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port 8000 > ../core.log 2>&1 &
CORE_PID=$!
cd ..

# 3. Inicialização do WhatsApp Service (Node.js)
echo -e "${GREEN}📱 Iniciando WhatsApp Service (Porta 3006)...${NC}"
cd whatsapp-service
npm start > whatsapp.log 2>&1 &
WS_PID=$!
cd ..

# 4. Inicialização do Admin Panel (Next.js)
echo -e "${GREEN}💻 Iniciando Admin Panel (Porta 3000)...${NC}"
cd admin-panel
npm run dev > admin.log 2>&1 &
ADMIN_PID=$!
cd ..

# 5. Servidor de QR Code (Estático)
echo -e "${GREEN}🔍 Iniciando QR Server (Porta 8080)...${NC}"
/usr/bin/python3 -m http.server 8080 > qr_server.log 2>&1 &
QR_PID=$!

echo -e "\n${BLUE}=====================================================${NC}"
echo -e "${GREEN}✅ Todos os serviços foram disparados!${NC}"
echo -e "-----------------------------------------------------"
echo -e "🌍 Painel Admin:   ${BLUE}http://localhost:3000${NC}"
echo -e "💬 Chat:           ${BLUE}http://localhost:3000/chat${NC}"
echo -e "📸 Escanear QR:    ${BLUE}http://localhost:8080/scan_qr.html${NC}"
echo -e "-----------------------------------------------------"
echo -e "${YELLOW}Aguarde alguns segundos para o carregamento completo.${NC}"
echo -e "Logs disponíveis em: core.log, whatsapp.log, admin.log"
echo -e "${BLUE}=====================================================${NC}\n"

# Mantém o script rodando para monitorar os PIDs se necessário (opcional)
# Ou apenas encerra deixando os processos em background
echo -e "Pressione CTRL+C para encerrar TODOS os serviços."

trap "kill $CORE_PID $WS_PID $ADMIN_PID $QR_PID; echo -e '\n${RED}🛑 Serviços encerrados.${NC}'; exit" INT
wait
