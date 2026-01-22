import "dotenv/config";
/**
 * WhatsApp Service - Entry Point
 * 
 * Serviço responsável por:
 * - Manter conexão com WhatsApp via Baileys
 * - Receber mensagens e encaminhar para Core Service
 * - Expor API REST para envio de mensagens
 */

import express from 'express';
import { createServer } from 'http';
import { Server as SocketIO } from 'socket.io';
import pino from 'pino';

import { initWhatsApp, getConnectionStatus } from './connection.js';
import { setupRoutes } from './routes.js';

// Logger
const logger = pino({
    level: process.env.LOG_LEVEL || 'info',
    transport: process.env.NODE_ENV === 'development'
        ? { target: 'pino-pretty' }
        : undefined
});

// Express app
const app = express();
app.use(express.json({ limit: '50mb' }));
app.use(express.urlencoded({ limit: '50mb', extended: true }));

// Habilita CORS para REST API também
app.use((req, res, next) => {
    res.header("Access-Control-Allow-Origin", "*");
    res.header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS");
    res.header("Access-Control-Allow-Headers", "Origin, X-Requested-With, Content-Type, Accept");

    // Handle preflight
    if (req.method === 'OPTIONS') {
        return res.sendStatus(200);
    }
    next();
});

// HTTP server + Socket.IO (para painel admin)
const httpServer = createServer(app);
const io = new SocketIO(httpServer, {
    cors: {
        origin: '*',
        methods: ['GET', 'POST']
    }
});

// Exporta io para usar em outros módulos
export { io, logger };

// Health check
app.get('/health', (req, res) => {
    res.json({
        status: 'ok',
        service: 'whatsapp-service',
        whatsapp: getConnectionStatus()
    });
});

// Setup rotas da API
setupRoutes(app);

// Inicia WhatsApp
await initWhatsApp();

// Inicia servidor
const PORT = process.env.WHATSAPP_SERVICE_PORT || 3001;
httpServer.listen(PORT, () => {
    logger.info(`🚀 WhatsApp Service rodando na porta ${PORT}`);
});
