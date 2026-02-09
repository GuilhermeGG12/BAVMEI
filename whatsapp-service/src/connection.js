/**
 * WhatsApp Connection Manager
 * 
 * Gerencia conexão com WhatsApp usando Baileys
 */

import makeWASocket, {
    DisconnectReason,
    useMultiFileAuthState,
    downloadMediaMessage
} from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import pino from 'pino';
import Redis from 'ioredis';
import fs from 'fs';
import path from 'path';

import { io, logger } from './index.js';

// Diretório para armazenar mídia recebida
const UPLOADS_DIR = './uploads';

// Redis client
const redis = new Redis({
    host: process.env.REDIS_HOST || 'localhost',
    port: process.env.REDIS_PORT || 6379,
    password: process.env.REDIS_PASSWORD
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
 * Força reconexão do WhatsApp
 */
export async function forceReconnect() {
    logger.info('🔄 Forçando reconexão...');

    if (sock) {
        try {
            sock.end(undefined); // undefined means no specific error, just close
        } catch (e) {
            logger.warn('Erro ao fechar socket:', e.message);
        }
    }

    connectionStatus = 'connecting';
    io.emit('connection_status', { status: 'connecting' });

    // A reconexão será acionada automaticamente pelo listener do evento 'connection.update'
    // quando detectar o fechamento da conexão.
}

/**
 * Logout completo - remove sessão e gera novo QR
 */
export async function logoutWhatsApp() {
    logger.info('🚪 Deslogando WhatsApp...');

    if (sock) {
        try {
            await sock.logout();
        } catch (e) {
            logger.warn('Erro ao fazer logout:', e.message);
        }

        try {
            sock.end();
        } catch (e) {
            logger.warn('Erro ao fechar socket:', e.message);
        }
    }

    // Remove pasta de sessão
    const sessionsDir = './sessions';
    try {
        if (fs.existsSync(sessionsDir)) {
            fs.rmSync(sessionsDir, { recursive: true, force: true });
            logger.info('📁 Pasta de sessão removida');
        }
    } catch (e) {
        logger.error('Erro ao remover sessão:', e.message);
    }

    sock = null;
    connectionStatus = 'disconnected';
    currentQR = null;
    io.emit('connection_status', { status: 'disconnected', shouldReconnect: false });

    // Reinicia o serviço completamente para garantir limpeza de memória e novo QR
    logger.info('🔄 Sessão limpa. Reiniciando container em 1s para gerar novo QR...');

    // Agenda reinício para dar tempo de responder a requisição HTTP (evita 502)
    setTimeout(() => {
        logger.info('☠️ Encerrando processo agora.');
        process.exit(0);
    }, 1000);
}

/**
 * Inicializa conexão WhatsApp
 */
export async function initWhatsApp() {
    // LIMPEZA AUTOMÁTICA NO BOOT - Remove arquivos de sessão antiga para gerar novo QR sempre
    const sessionsDir = './sessions';
    try {
        if (fs.existsSync(sessionsDir)) {
            logger.warn('🗑️ Removendo arquivos de sessão antiga para gerar novo QR Code...');
            // Remove apenas os arquivos internos, não a pasta raiz (pode estar montada como volume)
            const files = fs.readdirSync(sessionsDir);
            for (const file of files) {
                const filePath = path.join(sessionsDir, file);
                const stat = fs.statSync(filePath);
                if (stat.isDirectory()) {
                    fs.rmSync(filePath, { recursive: true, force: true });
                } else {
                    fs.unlinkSync(filePath);
                }
            }
            logger.info('✅ Sessão limpa com sucesso');
        }
    } catch (error) {
        logger.warn(`⚠️ Não foi possível limpar sessão: ${error.message}`);
        // Continua mesmo se falhar - vai tentar usar sessão existente ou gerar nova
    }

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
    const messageInfo = extractMessageContent(msg);

    if (!messageInfo) return;

    logger.info({ phone, message: messageInfo.text, mediaType: messageInfo.mediaType }, 'Mensagem recebida');

    try {
        // Se tiver mídia, baixa e salva
        let mediaData = null;
        if (messageInfo.mediaType) {
            mediaData = await downloadAndSaveMedia(msg, phone);
        }

        // Verifica se está em modo transbordo
        const state = await redis.get(`state:${phone}`);

        // Sempre emite evento via WebSocket para o painel admin ver em tempo real
        const { io } = await import('./index.js');
        io.emit('new_message', {
            phone,
            sender: 'cliente',
            content: messageInfo.text,
            mediaType: messageInfo.mediaType,
            mediaUrl: mediaData?.url || null,
            mimetype: mediaData?.mimetype || null,
            timestamp: new Date().toISOString()
        });

        if (state === 'TRANSFERRED') {
            // Em transbordo: apenas loga, mas DEIXA passar para o webhook salvar no banco
            logger.info({ phone }, 'Mensagem de atendimento em transbordo (persistindo...)');
        }

        // Processamento normal: envia pro Core Service
        const coreUrl = process.env.CORE_SERVICE_URL || 'http://localhost:8000';

        const response = await fetch(`${coreUrl}/api/webhook/whatsapp`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                phone,
                message: messageInfo.text,
                mediaType: messageInfo.mediaType,
                mediaUrl: mediaData?.url || null,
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
 * Retorna objeto com text e media info
 */
function extractMessageContent(msg) {
    const message = msg.message;
    if (!message) return null;

    // Mensagem de texto simples
    if (message.conversation) {
        return { text: message.conversation, mediaType: null };
    }

    // Mensagem de texto extendida
    if (message.extendedTextMessage?.text) {
        return { text: message.extendedTextMessage.text, mediaType: null };
    }

    // Imagem
    if (message.imageMessage) {
        return {
            text: message.imageMessage.caption || '[IMAGEM]',
            mediaType: 'image',
            mimetype: message.imageMessage.mimetype
        };
    }

    // Vídeo
    if (message.videoMessage) {
        return {
            text: message.videoMessage.caption || '[VÍDEO]',
            mediaType: 'video',
            mimetype: message.videoMessage.mimetype
        };
    }

    // Documento
    if (message.documentMessage) {
        return {
            text: `[DOCUMENTO] ${message.documentMessage.fileName || 'arquivo'}`,
            mediaType: 'document',
            mimetype: message.documentMessage.mimetype,
            filename: message.documentMessage.fileName
        };
    }

    // Áudio
    if (message.audioMessage) {
        return {
            text: '[ÁUDIO]',
            mediaType: 'audio',
            mimetype: message.audioMessage.mimetype
        };
    }

    return null;
}

/**
 * Baixa e salva mídia recebida
 * Retorna URL relativa do arquivo salvo
 */
async function downloadAndSaveMedia(msg, phone) {
    try {
        // Garante que o diretório existe
        const phoneDir = path.join(UPLOADS_DIR, phone);
        if (!fs.existsSync(phoneDir)) {
            fs.mkdirSync(phoneDir, { recursive: true });
        }

        // Baixa a mídia
        const buffer = await downloadMediaMessage(
            msg,
            'buffer',
            {},
            {
                logger,
                reuploadRequest: sock.updateMediaMessage
            }
        );

        // Determina extensão baseado no tipo
        const message = msg.message;
        let ext = 'bin';
        let mimetype = 'application/octet-stream';

        if (message.imageMessage) {
            ext = message.imageMessage.mimetype?.includes('png') ? 'png' : 'jpg';
            mimetype = message.imageMessage.mimetype;
        } else if (message.videoMessage) {
            ext = 'mp4';
            mimetype = message.videoMessage.mimetype;
        } else if (message.documentMessage) {
            ext = path.extname(message.documentMessage.fileName || '.bin').slice(1) || 'bin';
            mimetype = message.documentMessage.mimetype;
        } else if (message.audioMessage) {
            ext = message.audioMessage.mimetype?.includes('ogg') ? 'ogg' : 'mp3';
            mimetype = message.audioMessage.mimetype;
        }

        // Gera nome único
        const timestamp = Date.now();
        const filename = `${timestamp}.${ext}`;
        const filepath = path.join(phoneDir, filename);

        // Salva arquivo
        fs.writeFileSync(filepath, buffer);

        logger.info({ phone, filename, mimetype }, 'Mídia salva');

        return {
            url: `/uploads/${phone}/${filename}`,
            mimetype,
            filename
        };
    } catch (error) {
        logger.error({ phone, error: error.message }, 'Erro ao baixar mídia');
        return null;
    }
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

/**
 * Envia imagem
 */
export async function sendImage(phone, buffer, caption = '', mimetype = 'image/jpeg') {
    if (!sock || connectionStatus !== 'connected') {
        throw new Error('WhatsApp não conectado');
    }

    const jid = `${phone}@s.whatsapp.net`;

    await sock.sendMessage(jid, {
        image: buffer,
        caption,
        mimetype
    });

    logger.info({ phone, caption: caption.substring(0, 50) }, 'Imagem enviada');
}
