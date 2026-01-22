'use client'

import { useState, useEffect } from 'react'
import { useSession } from 'next-auth/react'
import {
    Settings,
    Key,
    Smartphone,
    Wifi,
    WifiOff,
    Loader2,
    Check,
    AlertCircle,
    RefreshCw
} from 'lucide-react'

interface WhatsAppStatus {
    status: 'connected' | 'disconnected' | 'waiting_scan' | 'generating' | 'unknown'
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
    const [statusLoading, setStatusLoading] = useState(true)

    // Fetch WhatsApp status (admin only)
    const fetchWhatsAppStatus = async () => {
        if (!isAdmin) return
        setStatusLoading(true)
        try {
            const socketUrl = typeof window !== 'undefined'
                ? (window.location.hostname === 'localhost' ? 'http://localhost:3006' : `${window.location.protocol}//${window.location.hostname}:3006`)
                : 'http://localhost:3006'

            const res = await fetch(`${socketUrl}/status`)
            const data = await res.json()
            setWhatsappStatus(data)
        } catch (err) {
            setWhatsappStatus({ status: 'unknown' })
        } finally {
            setStatusLoading(false)
        }
    }

    useEffect(() => {
        if (isAdmin) {
            fetchWhatsAppStatus()
            // Auto-refresh every 30s
            const interval = setInterval(fetchWhatsAppStatus, 30000)
            return () => clearInterval(interval)
        }
    }, [isAdmin])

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
            case 'waiting_scan':
                return {
                    icon: Smartphone,
                    color: 'text-amber-500',
                    bg: 'bg-amber-50',
                    label: 'Aguardando QR Code',
                    description: 'Escaneie o QR Code para conectar'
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
                                    <StatusIcon className={`w-7 h-7 ${statusInfo.color}`} />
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

                        {whatsappStatus?.status === 'waiting_scan' && (
                            <div className="mt-4 p-4 bg-amber-50 rounded-lg border border-amber-200">
                                <p className="text-sm text-amber-800">
                                    Acesse <a href="http://localhost:8080/scan_qr.html" target="_blank" className="font-medium underline">
                                        http://localhost:8080/scan_qr.html
                                    </a> para escanear o QR Code
                                </p>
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
