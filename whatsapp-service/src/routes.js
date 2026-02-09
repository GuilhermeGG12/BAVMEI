/**
 * API Routes - WhatsApp Service
 * 
 * Endpoints REST para integração com Core Service e Admin Panel
 */

import {
    getConnectionStatus,
    getCurrentQR,
    sendTextMessage,
    sendDocument,
    sendImage,
    forceReconnect,
    logoutWhatsApp
} from './connection.js';
import { logger } from './index.js';
import express from 'express';
import path from 'path';

/**
 * Configura rotas da API
 */
export function setupRoutes(app) {

    // =========================================
    // STATUS
    // =========================================

    /**
     * GET /status
     * Retorna status da conexão WhatsApp
     */
    app.get('/status', (req, res) => {
        res.json({
            status: getConnectionStatus(),
            timestamp: new Date().toISOString()
        });
    });

    /**
     * GET /qr
     * Retorna QR code atual (se disponível)
     */
    app.get('/qr', (req, res) => {
        const qr = getCurrentQR();

        if (qr) {
            res.json({ qr, status: 'waiting_scan' });
        } else if (getConnectionStatus() === 'connected') {
            res.json({ qr: null, status: 'already_connected' });
        } else {
            res.json({ qr: null, status: 'generating' });
        }
    });

    /**
     * POST /reconnect
     * Força reconexão do WhatsApp
     */
    app.post('/reconnect', async (req, res) => {
        try {
            logger.info('🔄 Reconexão solicitada via API');
            await forceReconnect();
            res.json({ success: true, message: 'Reconexão iniciada' });
        } catch (error) {
            logger.error({ error: error.message }, 'Erro ao reconectar');
            res.status(500).json({ error: error.message });
        }
    });

    /**
     * DELETE /session
     * Logout completo - remove sessão e gera novo QR
     */
    app.delete('/session', async (req, res) => {
        try {
            logger.info('🚪 Logout solicitado via API');
            await logoutWhatsApp();
            res.json({ success: true, message: 'Sessão removida. Novo QR será gerado.' });
        } catch (error) {
            logger.error({ error: error.message }, 'Erro ao fazer logout');
            res.status(500).json({ error: error.message });
        }
    });

    /**
     * POST /reset-session
     * Reset completo - limpa arquivos de sessão corrompidos
     * Útil quando QR Code não conecta devido a sessão antiga
     */
    app.post('/reset-session', async (req, res) => {
        try {
            logger.warn('🔄 Reset de sessão solicitado via API');

            // Importa fs e path para limpar sessão
            const fs = await import('fs');
            const path = await import('path');

            const sessionsDir = './sessions';

            if (fs.existsSync(sessionsDir)) {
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
                logger.info('✅ Arquivos de sessão removidos');
            }

            // Força logout para reiniciar conexão
            await logoutWhatsApp();

            res.json({
                success: true,
                message: 'Sessão resetada com sucesso. Aguarde novo QR Code.'
            });
        } catch (error) {
            logger.error({ error: error.message }, 'Erro ao resetar sessão');
            res.status(500).json({ error: error.message });
        }
    });

    // =========================================
    // ENVIO DE MENSAGENS
    // =========================================

    /**
     * POST /send
     * Envia mensagem de texto
     * 
     * Body: { to: "5511999999999", text: "Mensagem" }
     */
    app.post('/send', async (req, res) => {
        try {
            const { to, text } = req.body;

            if (!to || !text) {
                return res.status(400).json({
                    error: 'Campos obrigatórios: to, text'
                });
            }

            // Remove caracteres não numéricos do telefone
            const phone = to.replace(/\D/g, '');

            await sendTextMessage(phone, text);

            res.json({ success: true, phone, sentAt: new Date().toISOString() });

        } catch (error) {
            logger.error({ error: error.message }, 'Erro ao enviar mensagem');
            res.status(500).json({ error: error.message });
        }
    });

    /**
     * POST /send-media
     * Envia arquivo/documento
     * 
     * Body: { 
     *   to: "5511999999999", 
     *   filename: "guia.pdf",
     *   base64: "JVBERi0xLjQK...",
     *   mimetype: "application/pdf"
     * }
     */
    app.post('/send-media', async (req, res) => {
        try {
            const { to, filename, base64, mimetype } = req.body;

            if (!to || !filename || !base64) {
                return res.status(400).json({
                    error: 'Campos obrigatórios: to, filename, base64'
                });
            }

            const phone = to.replace(/\D/g, '');
            const buffer = Buffer.from(base64, 'base64');

            await sendDocument(phone, buffer, filename, mimetype || 'application/pdf');

            res.json({ success: true, phone, filename, sentAt: new Date().toISOString() });

        } catch (error) {
            logger.error({ error: error.message }, 'Erro ao enviar documento');
            res.status(500).json({ error: error.message });
        }
    });

    // =========================================
    // WEBHOOK (Admin Panel → Cliente)
    // =========================================

    /**
     * POST /send-from-admin
     * Envia mensagem do consultor para o cliente
     * (Usado pelo Admin Panel durante transbordo)
     * 
     * Body: { phone: "5511999999999", message: "texto", consultorId: "uuid" }
     */
    app.post('/send-from-admin', async (req, res) => {
        try {
            const { phone, message, consultorId } = req.body;

            if (!phone || !message) {
                return res.status(400).json({
                    error: 'Campos obrigatórios: phone, message'
                });
            }

            const cleanPhone = phone.replace(/\D/g, '');

            await sendTextMessage(cleanPhone, message);

            // Notifica via WebSocket que a mensagem foi enviada
            const { io } = await import('./index.js');
            io.emit('message_sent', {
                phone: cleanPhone,
                sender: 'consultor',
                content: message,
                consultorId,
                timestamp: new Date().toISOString()
            });

            res.json({ success: true });

        } catch (error) {
            logger.error({ error: error.message }, 'Erro ao enviar do admin');
            res.status(500).json({ error: error.message });
        }
    });

    // =========================================
    // STATIC FILES (Uploads)
    // =========================================

    /**
     * Serve arquivos de mídia recebida
     * GET /uploads/:phone/:filename
     */
    app.use('/uploads', express.static(path.resolve('./uploads')));

    logger.info('📡 Rotas da API configuradas');
}
