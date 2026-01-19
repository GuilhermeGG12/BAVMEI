/**
 * WhatsApp Connection Manager
 * 
 * Gerencia conexão com WhatsApp usando Baileys
 */

import makeWASocket, {
    DisconnectReason,
    useMultiFileAuthState
} from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import pino from 'pino';
import Redis from 'ioredis';

import { io, logger } from './index.js';

// Redis client
const redis = new Redis({
    host: process.env.REDIS_HOST || 'localhost',
    port: process.env.REDIS_PORT || 6379
});

// Socket do WhatsApp
let sock = null;
let connectionStatus = 'disconnected';
let currentQR = null;

/**
 * Retorna status atual da conexão
 */
export function getConnectionStatus() {
    return connectionStatus;
}

/**
 * Retorna QR code atual (se disponível)
 */
export function getCurrentQR() {
    return currentQR;
}

/**
 * Retorna instância do socket
 */
export function getSocket() {
    return sock;
}

/**
 * Inicializa conexão WhatsApp
 */
export async function initWhatsApp() {
    logger.info('Iniciando conexão WhatsApp...');

    // Carrega estado de autenticação
    const { state, saveCreds } = await useMultiFileAuthState('./sessions');

    // Cria socket
    sock = makeWASocket({
        auth: state,
        logger: pino({ level: 'silent' }),
        // Configurações recomendadas
        markOnlineOnConnect: false,
        syncFullHistory: false
    });

    // Evento: atualização de conexão
    sock.ev.on('connection.update', async (update) => {
        const { connection, lastDisconnect, qr } = update;

        // QR Code disponível
        if (qr) {
            currentQR = qr;
            connectionStatus = 'waiting_qr';
            logger.info('📱 QR Code gerado! Escaneie com seu WhatsApp.');

            // Mostra no terminal
            qrcode.generate(qr, { small: true });

            // Notifica via WebSocket (para painel admin)
            io.emit('qr_code', { qr });
        }

        // Conexão estabelecida
        if (connection === 'open') {
            connectionStatus = 'connected';
            currentQR = null;
            logger.info('✅ WhatsApp conectado com sucesso!');
            io.emit('connection_status', { status: 'connected' });
        }

        // Conexão fechada
        if (connection === 'close') {
            connectionStatus = 'disconnected';
            const statusCode = lastDisconnect?.error?.output?.statusCode;
            const shouldReconnect = statusCode !== DisconnectReason.loggedOut;

            logger.warn(`Conexão fechada. Status: ${statusCode}. Reconectar: ${shouldReconnect}`);

            if (shouldReconnect) {
                // Reconecta após 3 segundos
                setTimeout(() => initWhatsApp(), 3000);
            } else {
                logger.error('❌ WhatsApp deslogado. Necessário escanear QR novamente.');
            }

            io.emit('connection_status', { status: 'disconnected', shouldReconnect });
        }
    });

    // Evento: credenciais atualizadas
    sock.ev.on('creds.update', saveCreds);

    // Evento: mensagem recebida
    sock.ev.on('messages.upsert', async ({ messages, type }) => {
        if (type !== 'notify') return;

        for (const msg of messages) {
            // Ignora mensagens próprias e de status
            if (msg.key.fromMe) continue;
            if (msg.key.remoteJid === 'status@broadcast') continue;

            await handleIncomingMessage(msg);
        }
    });

    logger.info('WhatsApp inicializado. Aguardando eventos...');
}

/**
 * Processa mensagem recebida
 */
async function handleIncomingMessage(msg) {
    logger.info({ msgRec: msg }, 'DEBUG MSG BRUTA');

    // Extrai o ID remoto (quem enviou)
    const remoteJid = msg.key.remoteJid;
    const remoteJidAlt = msg.key.remoteJidAlt;
    const participant = msg.key.participant || msg.participant;

    // Detecta qual JID contém o número real (não é LID)
    // LIDs geralmente não começam com código de país ou são muito diferentes
    const isRealNumber = (jid) => {
        if (!jid) return false;
        const num = jid.split('@')[0];
        // Número real brasileiro: começa com 55 e tem 12-13 dígitos
        return /^55\d{10,11}$/.test(num);
    };

    // Ordem de prioridade para achar o número real:
    // 1. RemoteJid se for número real
    // 2. RemoteJidAlt se for número real  
    // 3. Participant se for número real
    // 4. Fallback para remoteJid
    let targetJid = remoteJid;

    if (isRealNumber(remoteJid)) {
        targetJid = remoteJid;
    } else if (isRealNumber(remoteJidAlt)) {
        targetJid = remoteJidAlt;
    } else if (isRealNumber(participant)) {
        targetJid = participant;
    }

    const phone = targetJid.split('@')[0];
    const messageContent = extractMessageContent(msg);

    if (!messageContent) return;

    logger.info({ phone, message: messageContent }, 'Mensagem recebida');

    try {
        // Verifica se está em modo transbordo
        const state = await redis.get(`state:${phone}`);

        // Sempre emite evento via WebSocket para o painel admin ver em tempo real
        const { io } = await import('./index.js');
        io.emit('new_message', {
            phone,
            sender: 'cliente',
            content: messageContent,
            timestamp: new Date().toISOString()
        });

        if (state === 'TRANSFERRED') {
            // Em transbordo: não processa mais via bot
            logger.info({ phone }, 'Mensagem de atendimento em transbordo');
            return;
        }

        // Processamento normal: envia pro Core Service
        const coreUrl = process.env.CORE_SERVICE_URL || 'http://localhost:8000';

        const response = await fetch(`${coreUrl}/api/webhook/whatsapp`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                phone,
                message: messageContent,
                timestamp: msg.messageTimestamp
            })
        });

        if (!response.ok) {
            logger.error({ phone, status: response.status }, 'Erro ao enviar para Core Service');
        }

    } catch (error) {
        logger.error({ phone, error: error.message }, 'Erro ao processar mensagem');
    }
}

/**
 * Extrai conteúdo de texto da mensagem
 */
function extractMessageContent(msg) {
    const message = msg.message;
    if (!message) return null;

    // Mensagem de texto simples
    if (message.conversation) {
        return message.conversation;
    }

    // Mensagem de texto extendida
    if (message.extendedTextMessage?.text) {
        return message.extendedTextMessage.text;
    }

    // Legenda de imagem/vídeo
    if (message.imageMessage?.caption) {
        return `[IMAGEM] ${message.imageMessage.caption}`;
    }

    if (message.videoMessage?.caption) {
        return `[VÍDEO] ${message.videoMessage.caption}`;
    }

    // Documento
    if (message.documentMessage) {
        return `[DOCUMENTO] ${message.documentMessage.fileName || 'arquivo'}`;
    }

    // Áudio
    if (message.audioMessage) {
        return '[ÁUDIO]';
    }

    return null;
}

/**
 * Envia mensagem de texto
 */
export async function sendTextMessage(phone, text) {
    if (!sock || connectionStatus !== 'connected') {
        throw new Error('WhatsApp não conectado');
    }

    const jid = `${phone}@s.whatsapp.net`;

    await sock.sendMessage(jid, { text });

    logger.info({ phone, text: text.substring(0, 50) }, 'Mensagem enviada');
}

/**
 * Envia documento/PDF
 */
export async function sendDocument(phone, buffer, filename, mimetype = 'application/pdf') {
    if (!sock || connectionStatus !== 'connected') {
        throw new Error('WhatsApp não conectado');
    }

    const jid = `${phone}@s.whatsapp.net`;

    await sock.sendMessage(jid, {
        document: buffer,
        fileName: filename,
        mimetype
    });

    logger.info({ phone, filename }, 'Documento enviado');
}
