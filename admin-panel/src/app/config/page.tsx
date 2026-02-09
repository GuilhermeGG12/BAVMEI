'use client'

import { useState, useEffect, useRef } from 'react'
import { useSession } from 'next-auth/react'
import { QRCodeSVG } from 'qrcode.react'
import { io, Socket } from 'socket.io-client'
import {
    Settings,
    Key,
    Smartphone,
    Wifi,
    WifiOff,
    Loader2,
    Check,
    AlertCircle,
    RefreshCw,
    Power
} from 'lucide-react'
import { config } from '@/lib/config'

interface WhatsAppStatus {
    status: 'connected' | 'disconnected' | 'waiting_qr' | 'connecting' | 'unknown'
    phone?: string
}

export default function ConfigPage() {
    const { data: session } = useSession()
    const isAdmin = session?.user?.role === 'admin'

    // Password change state
    const [currentPassword, setCurrentPassword] = useState('')
    const [newPassword, setNewPassword] = useState('')
    const [confirmPassword, setConfirmPassword] = useState('')
    const [passwordLoading, setPasswordLoading] = useState(false)
    const [passwordMessage, setPasswordMessage] = useState<{ type: 'success' | 'error', text: string } | null>(null)

    // WhatsApp status state (admin only)
    const [whatsappStatus, setWhatsappStatus] = useState<WhatsAppStatus | null>(null)
    const [qrCode, setQrCode] = useState<string | null>(null)
    const [statusLoading, setStatusLoading] = useState(true)
    const [actionLoading, setActionLoading] = useState(false)
    const socketRef = useRef<Socket | null>(null)

    const whatsappUrl = config.getWhatsAppHttpUrl()

    // Fetch WhatsApp status
    const fetchWhatsAppStatus = async () => {
        if (!isAdmin) return
        setStatusLoading(true)
        try {
            const res = await fetch(`${whatsappUrl}/status`)
            const data = await res.json()
            setWhatsappStatus(data)

            // Se desconectado, buscar QR
            if (data.status !== 'connected') {
                const qrRes = await fetch(`${whatsappUrl}/qr`)
                const qrData = await qrRes.json()
                if (qrData.qr) {
                    setQrCode(qrData.qr)
                    setWhatsappStatus({ status: 'waiting_qr' })
                }
            } else {
                setQrCode(null)
            }
        } catch (err) {
            setWhatsappStatus({ status: 'unknown' })
        } finally {
            setStatusLoading(false)
        }
    }

    // Socket.IO para atualizações em tempo real
    useEffect(() => {
        if (!isAdmin) return

        const socketUrl = config.getSocketUrl()
        const socket = io(socketUrl)
        socketRef.current = socket

        socket.on('qr_code', (data: { qr: string }) => {
            setQrCode(data.qr)
            setWhatsappStatus({ status: 'waiting_qr' })
        })

        socket.on('connection_status', (data: { status: string }) => {
            if (data.status === 'connected') {
                setWhatsappStatus({ status: 'connected' })
                setQrCode(null)
            } else {
                setWhatsappStatus({ status: data.status as any })
            }
        })

        fetchWhatsAppStatus()

        return () => {
            socket.disconnect()
        }
    }, [isAdmin])

    // Reconectar WhatsApp
    const handleReconnect = async () => {
        setActionLoading(true)
        try {
            await fetch(`${whatsappUrl}/reconnect`, { method: 'POST' })
            setWhatsappStatus({ status: 'connecting' })
        } catch (err) {
            console.error('Erro ao reconectar:', err)
        } finally {
            setActionLoading(false)
        }
    }

    // Desconectar WhatsApp (logout)
    const handleDisconnect = async () => {
        if (!confirm('Tem certeza? Isso vai deslogar o WhatsApp e você precisará escanear o QR novamente.')) {
            return
        }

        setActionLoading(true)
        try {
            await fetch(`${whatsappUrl}/session`, { method: 'DELETE' })
            setWhatsappStatus({ status: 'disconnected' })
            setQrCode(null)
            setTimeout(fetchWhatsAppStatus, 2000)
        } catch (err) {
            console.error('Erro ao desconectar:', err)
        } finally {
            setActionLoading(false)
        }
    }

    // Resetar sessão (limpa arquivos corrompidos)
    const handleResetSession = async () => {
        if (!confirm('Isso vai limpar a sessão atual e gerar um novo QR Code. Use isso se o QR Code não estiver conectando. Continuar?')) {
            return
        }

        setActionLoading(true)
        try {
            const response = await fetch(`${whatsappUrl}/reset-session`, { method: 'POST' })
            const data = await response.json()

            if (data.success) {
                setWhatsappStatus({ status: 'waiting_qr' })
                setQrCode(null)
                setTimeout(fetchWhatsAppStatus, 3000)
            }
        } catch (err) {
            console.error('Erro ao resetar sessão:', err)
        } finally {
            setActionLoading(false)
        }
    }

    // Handle password change
    const handlePasswordChange = async (e: React.FormEvent) => {
        e.preventDefault()
        setPasswordMessage(null)

        if (newPassword !== confirmPassword) {
            setPasswordMessage({ type: 'error', text: 'As senhas não coincidem' })
            return
        }

        if (newPassword.length < 6) {
            setPasswordMessage({ type: 'error', text: 'A senha deve ter pelo menos 6 caracteres' })
            return
        }

        setPasswordLoading(true)

        try {
            const res = await fetch(`/api/users/${session?.user?.id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ password: newPassword })
            })

            if (!res.ok) {
                throw new Error('Erro ao alterar senha')
            }

            setPasswordMessage({ type: 'success', text: 'Senha alterada com sucesso!' })
            setCurrentPassword('')
            setNewPassword('')
            setConfirmPassword('')
        } catch (err) {
            setPasswordMessage({ type: 'error', text: 'Erro ao alterar senha. Tente novamente.' })
        } finally {
            setPasswordLoading(false)
        }
    }

    const getStatusInfo = () => {
        switch (whatsappStatus?.status) {
            case 'connected':
                return {
                    icon: Wifi,
                    color: 'text-emerald-500',
                    bg: 'bg-emerald-50',
                    label: 'Conectado',
                    description: 'WhatsApp está funcionando normalmente'
                }
            case 'waiting_qr':
                return {
                    icon: Smartphone,
                    color: 'text-amber-500',
                    bg: 'bg-amber-50',
                    label: 'Aguardando QR Code',
                    description: 'Escaneie o QR Code para conectar'
                }
            case 'connecting':
                return {
                    icon: RefreshCw,
                    color: 'text-blue-500',
                    bg: 'bg-blue-50',
                    label: 'Conectando...',
                    description: 'Estabelecendo conexão'
                }
            case 'disconnected':
                return {
                    icon: WifiOff,
                    color: 'text-red-500',
                    bg: 'bg-red-50',
                    label: 'Desconectado',
                    description: 'WhatsApp não está conectado'
                }
            default:
                return {
                    icon: AlertCircle,
                    color: 'text-gray-500',
                    bg: 'bg-gray-50',
                    label: 'Desconhecido',
                    description: 'Não foi possível verificar o status'
                }
        }
    }

    const statusInfo = getStatusInfo()
    const StatusIcon = statusInfo.icon

    return (
        <div className="p-8 max-w-4xl mx-auto space-y-8">
            {/* Header */}
            <div>
                <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
                    <Settings className="w-7 h-7 text-gray-600" />
                    Configurações
                </h1>
                <p className="text-gray-500 mt-1">Gerencie suas preferências e configurações</p>
            </div>

            {/* WhatsApp Status Card (Admin Only) */}
            {isAdmin && (
                <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                    <div className="p-6 border-b border-gray-100 flex items-center justify-between">
                        <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
                            <Smartphone className="w-5 h-5 text-emerald-500" />
                            Status do WhatsApp
                        </h2>
                        <button
                            onClick={fetchWhatsAppStatus}
                            disabled={statusLoading}
                            className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
                        >
                            <RefreshCw className={`w-4 h-4 text-gray-500 ${statusLoading ? 'animate-spin' : ''}`} />
                        </button>
                    </div>

                    <div className="p-6">
                        {statusLoading && !whatsappStatus ? (
                            <div className="flex items-center gap-3 text-gray-500">
                                <Loader2 className="w-5 h-5 animate-spin" />
                                Verificando status...
                            </div>
                        ) : (
                            <div className="flex items-center gap-4">
                                <div className={`w-14 h-14 rounded-full ${statusInfo.bg} flex items-center justify-center`}>
                                    <StatusIcon className={`w-7 h-7 ${statusInfo.color} ${whatsappStatus?.status === 'connecting' ? 'animate-spin' : ''}`} />
                                </div>
                                <div>
                                    <p className={`text-lg font-semibold ${statusInfo.color}`}>
                                        {statusInfo.label}
                                    </p>
                                    <p className="text-sm text-gray-500">
                                        {statusInfo.description}
                                    </p>
                                </div>
                            </div>
                        )}

                        {/* QR Code inline */}
                        {qrCode && whatsappStatus?.status !== 'connected' && (
                            <div className="mt-6 p-6 bg-white rounded-lg border border-gray-200 text-center">
                                <div className="inline-block p-4 bg-white rounded-lg shadow-inner border">
                                    <QRCodeSVG value={qrCode} size={200} level="M" />
                                </div>
                                <p className="text-sm text-gray-500 mt-4">
                                    Abra o WhatsApp → Menu → Dispositivos conectados → Conectar
                                </p>
                                <p className="text-xs text-gray-400 mt-2">
                                    ⚠️ QR Code não conectando? Use o botão abaixo para resetar
                                </p>
                                <button
                                    onClick={handleResetSession}
                                    disabled={actionLoading}
                                    className="mt-4 px-4 py-2 bg-amber-500 hover:bg-amber-600 text-white rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 mx-auto"
                                >
                                    {actionLoading ? (
                                        <>
                                            <Loader2 className="w-4 h-4 animate-spin" />
                                            Resetando...
                                        </>
                                    ) : (
                                        <>
                                            <RefreshCw className="w-4 h-4" />
                                            Resetar Sessão
                                        </>
                                    )}
                                </button>
                            </div>
                        )}
                    </div>
                </div>
            )}

            {/* Change Password Card */}
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
                <div className="p-6 border-b border-gray-100">
                    <h2 className="text-lg font-semibold text-gray-900 flex items-center gap-2">
                        <Key className="w-5 h-5 text-amber-500" />
                        Alterar Senha
                    </h2>
                </div>

                <form onSubmit={handlePasswordChange} className="p-6 space-y-4">
                    {passwordMessage && (
                        <div className={`p-4 rounded-lg flex items-center gap-2 ${passwordMessage.type === 'success'
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-red-50 text-red-700 border border-red-200'
                            }`}>
                            {passwordMessage.type === 'success' ? (
                                <Check className="w-4 h-4" />
                            ) : (
                                <AlertCircle className="w-4 h-4" />
                            )}
                            {passwordMessage.text}
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">
                            Nova Senha
                        </label>
                        <input
                            type="password"
                            value={newPassword}
                            onChange={(e) => setNewPassword(e.target.value)}
                            required
                            minLength={6}
                            className="w-full px-4 py-2.5 border border-gray-200 rounded-lg focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
                            placeholder="••••••••"
                        />
                    </div>

                    <div>
                        <label className="block text-sm font-medium text-gray-700 mb-1">
                            Confirmar Nova Senha
                        </label>
                        <input
                            type="password"
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                            required
                            minLength={6}
                            className="w-full px-4 py-2.5 border border-gray-200 rounded-lg focus:ring-2 focus:ring-emerald-500/20 focus:border-emerald-500 transition-all"
                            placeholder="••••••••"
                        />
                    </div>

                    <button
                        type="submit"
                        disabled={passwordLoading}
                        className="w-full sm:w-auto px-6 py-2.5 bg-gradient-to-r from-emerald-500 to-emerald-600 text-white font-medium rounded-lg hover:from-emerald-400 hover:to-emerald-500 transition-all disabled:opacity-50 flex items-center justify-center gap-2"
                    >
                        {passwordLoading ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                            <Key className="w-4 h-4" />
                        )}
                        Alterar Senha
                    </button>
                </form>
            </div>

            {/* User Info */}
            <div className="bg-gray-50 rounded-xl p-6 border border-gray-200">
                <p className="text-sm text-gray-500">
                    Logado como: <span className="font-medium text-gray-700">{session?.user?.email}</span>
                    <span className="ml-2 px-2 py-0.5 rounded-full text-xs font-medium bg-gray-200 text-gray-600">
                        {session?.user?.role === 'admin' ? 'Administrador' : 'Consultor'}
                    </span>
                </p>
            </div>
        </div>
    )
}
