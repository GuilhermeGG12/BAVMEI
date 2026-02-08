'use client';

import { useState, useEffect, useRef } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { io, Socket } from 'socket.io-client';
import { Wifi, WifiOff, RefreshCw, Power, Smartphone, AlertCircle } from 'lucide-react';
import { config } from '@/lib/config';
import { cn } from '@/lib/utils';

type ConnectionStatus = 'connected' | 'disconnected' | 'waiting_qr' | 'connecting';

export default function WhatsAppPage() {
    const [status, setStatus] = useState<ConnectionStatus>('connecting');
    const [qrCode, setQrCode] = useState<string | null>(null);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const socketRef = useRef<Socket | null>(null);

    const whatsappUrl = config.getWhatsAppHttpUrl();

    // Conectar ao Socket.IO para receber atualizações em tempo real
    useEffect(() => {
        const socketUrl = config.getSocketUrl();
        const socket = io(socketUrl);
        socketRef.current = socket;

        socket.on('connect', () => {
            console.log('Socket conectado');
            fetchStatus();
        });

        socket.on('qr_code', (data: { qr: string }) => {
            console.log('QR Code recebido');
            setQrCode(data.qr);
            setStatus('waiting_qr');
        });

        socket.on('connection_status', (data: { status: string }) => {
            console.log('Status atualizado:', data.status);
            if (data.status === 'connected') {
                setStatus('connected');
                setQrCode(null);
            } else {
                setStatus('disconnected');
            }
        });

        return () => {
            socket.disconnect();
        };
    }, []);

    // Buscar status inicial
    const fetchStatus = async () => {
        try {
            const res = await fetch(`${whatsappUrl}/status`);
            const data = await res.json();
            setStatus(data.status || 'disconnected');

            // Se desconectado, buscar QR
            if (data.status !== 'connected') {
                const qrRes = await fetch(`${whatsappUrl}/qr`);
                const qrData = await qrRes.json();
                if (qrData.qr) {
                    setQrCode(qrData.qr);
                    setStatus('waiting_qr');
                }
            }
        } catch (err) {
            console.error('Erro ao buscar status:', err);
            setStatus('disconnected');
            setError('Não foi possível conectar ao serviço WhatsApp');
        }
    };

    // Forçar reconexão
    const handleReconnect = async () => {
        setIsLoading(true);
        setError(null);
        try {
            const res = await fetch(`${whatsappUrl}/reconnect`, { method: 'POST' });
            if (!res.ok) throw new Error('Falha ao reconectar');
            setStatus('connecting');
        } catch (err) {
            setError('Erro ao tentar reconectar');
        } finally {
            setIsLoading(false);
        }
    };

    // Desconectar completamente (logout)
    const handleDisconnect = async () => {
        if (!confirm('Tem certeza? Isso vai deslogar o WhatsApp e você precisará escanear o QR novamente.')) {
            return;
        }

        setIsLoading(true);
        setError(null);
        try {
            const res = await fetch(`${whatsappUrl}/session`, { method: 'DELETE' });
            if (!res.ok) throw new Error('Falha ao desconectar');
            setStatus('disconnected');
            setQrCode(null);
            // Aguardar novo QR
            setTimeout(fetchStatus, 2000);
        } catch (err) {
            setError('Erro ao desconectar');
        } finally {
            setIsLoading(false);
        }
    };

    const statusConfig = {
        connected: {
            icon: Wifi,
            color: 'text-emerald-500',
            bg: 'bg-emerald-500/10',
            border: 'border-emerald-500/30',
            label: 'Conectado',
            description: 'WhatsApp está funcionando normalmente'
        },
        disconnected: {
            icon: WifiOff,
            color: 'text-red-500',
            bg: 'bg-red-500/10',
            border: 'border-red-500/30',
            label: 'Desconectado',
            description: 'WhatsApp não está conectado'
        },
        waiting_qr: {
            icon: Smartphone,
            color: 'text-amber-500',
            bg: 'bg-amber-500/10',
            border: 'border-amber-500/30',
            label: 'Aguardando QR',
            description: 'Escaneie o código QR com seu WhatsApp'
        },
        connecting: {
            icon: RefreshCw,
            color: 'text-blue-500',
            bg: 'bg-blue-500/10',
            border: 'border-blue-500/30',
            label: 'Conectando...',
            description: 'Estabelecendo conexão com WhatsApp'
        }
    };

    const currentStatus = statusConfig[status];
    const StatusIcon = currentStatus.icon;

    return (
        <div className="p-8 max-w-4xl mx-auto">
            <h1 className="text-2xl font-bold text-gray-900 mb-2">WhatsApp</h1>
            <p className="text-gray-500 mb-8">Gerencie a conexão do WhatsApp</p>

            {/* Card de Status */}
            <div className={cn(
                "rounded-xl border-2 p-6 mb-6 transition-all",
                currentStatus.bg,
                currentStatus.border
            )}>
                <div className="flex items-center gap-4">
                    <div className={cn(
                        "w-16 h-16 rounded-full flex items-center justify-center",
                        currentStatus.bg
                    )}>
                        <StatusIcon className={cn("w-8 h-8", currentStatus.color, status === 'connecting' && 'animate-spin')} />
                    </div>
                    <div className="flex-1">
                        <h2 className={cn("text-xl font-bold", currentStatus.color)}>
                            {currentStatus.label}
                        </h2>
                        <p className="text-gray-600">{currentStatus.description}</p>
                    </div>
                </div>
            </div>

            {/* Erro */}
            {error && (
                <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg mb-6 flex items-center gap-2">
                    <AlertCircle className="w-5 h-5" />
                    {error}
                </div>
            )}

            {/* QR Code */}
            {(status === 'waiting_qr' || status === 'disconnected') && qrCode && (
                <div className="bg-white rounded-xl shadow-lg p-8 mb-6 text-center">
                    <h3 className="text-lg font-semibold text-gray-900 mb-4">
                        Escaneie o QR Code
                    </h3>
                    <div className="inline-block p-4 bg-white rounded-lg shadow-inner">
                        <QRCodeSVG value={qrCode} size={256} level="M" />
                    </div>
                    <p className="text-sm text-gray-500 mt-4">
                        Abra o WhatsApp no seu celular → Menu → Dispositivos conectados → Conectar dispositivo
                    </p>
                </div>
            )}

            {/* Botões de ação */}
            <div className="flex gap-4">
                <button
                    onClick={handleReconnect}
                    disabled={isLoading || status === 'connected'}
                    className={cn(
                        "flex items-center gap-2 px-6 py-3 rounded-lg font-medium transition-all",
                        status === 'connected'
                            ? "bg-gray-100 text-gray-400 cursor-not-allowed"
                            : "bg-emerald-500 text-white hover:bg-emerald-600 shadow-lg shadow-emerald-500/30"
                    )}
                >
                    <RefreshCw className={cn("w-5 h-5", isLoading && "animate-spin")} />
                    {isLoading ? 'Reconectando...' : 'Reconectar'}
                </button>

                <button
                    onClick={handleDisconnect}
                    disabled={isLoading || status === 'disconnected'}
                    className={cn(
                        "flex items-center gap-2 px-6 py-3 rounded-lg font-medium transition-all",
                        status === 'disconnected'
                            ? "bg-gray-100 text-gray-400 cursor-not-allowed"
                            : "bg-red-500 text-white hover:bg-red-600"
                    )}
                >
                    <Power className="w-5 h-5" />
                    Desconectar
                </button>
            </div>

            {/* Info */}
            <div className="mt-8 p-4 bg-gray-50 rounded-lg text-sm text-gray-600">
                <p className="font-medium mb-2">ℹ️ Informações:</p>
                <ul className="list-disc list-inside space-y-1">
                    <li><strong>Reconectar:</strong> Tenta restabelecer a conexão</li>
                    <li><strong>Desconectar:</strong> Desloga completamente (precisa escanear QR novamente)</li>
                </ul>
            </div>
        </div>
    );
}
