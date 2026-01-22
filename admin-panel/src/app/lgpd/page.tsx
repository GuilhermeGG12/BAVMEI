'use client';

import { useState, useEffect } from 'react';
import { useSession } from 'next-auth/react';
import { Shield, AlertTriangle, CheckCircle, XCircle, Clock, Phone, Calendar, User, Search, Filter } from 'lucide-react';
import { cn } from '@/lib/utils';
import { format } from 'date-fns';
import { ptBR } from 'date-fns/locale';
import { Modal } from '@/components/ui/Modal';

interface LGPDRequest {
    id: string;
    phone: string;
    request_type: 'exclusion' | 'export';
    status: 'pending' | 'approved' | 'rejected';
    requested_at: string;
    processed_at?: string;
    processed_by_nome?: string;
    rejection_reason?: string;
}

const statusConfig = {
    pending: { label: 'Pendente', color: 'bg-amber-500', icon: Clock },
    approved: { label: 'Aprovado', color: 'bg-emerald-500', icon: CheckCircle },
    rejected: { label: 'Rejeitado', color: 'bg-red-500', icon: XCircle },
};

export default function LGPDPage() {
    const { data: session } = useSession();
    const [requests, setRequests] = useState<LGPDRequest[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [pendingCount, setPendingCount] = useState(0);
    const [statusFilter, setStatusFilter] = useState<string>('all');

    // Modal states
    const [showApproveModal, setShowApproveModal] = useState(false);
    const [showRejectModal, setShowRejectModal] = useState(false);
    const [selectedRequest, setSelectedRequest] = useState<LGPDRequest | null>(null);
    const [rejectReason, setRejectReason] = useState('');
    const [isProcessing, setIsProcessing] = useState(false);

    const fetchRequests = async () => {
        setIsLoading(true);
        try {
            const params = new URLSearchParams();
            if (statusFilter !== 'all') params.append('status', statusFilter);

            const res = await fetch(`/api/admin/lgpd-requests?${params}`);
            const data = await res.json();
            setRequests(data.requests || []);
            setPendingCount(data.pending_count || 0);
        } catch (err) {
            console.error('Erro ao buscar solicitações:', err);
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        fetchRequests();
    }, [statusFilter]);

    const formatDate = (date: string | undefined) => {
        if (!date) return '-';
        return format(new Date(date), "dd/MM/yyyy 'às' HH:mm", { locale: ptBR });
    };

    const handleApprove = async () => {
        if (!selectedRequest || !session?.user?.id) return;

        setIsProcessing(true);
        try {
            const res = await fetch(`/api/admin/lgpd-requests/${selectedRequest.id}/approve`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ admin_id: session.user.id })
            });

            if (res.ok) {
                setShowApproveModal(false);
                setSelectedRequest(null);
                fetchRequests();
            }
        } catch (err) {
            console.error('Erro ao aprovar:', err);
        } finally {
            setIsProcessing(false);
        }
    };

    const handleReject = async () => {
        if (!selectedRequest || !session?.user?.id || !rejectReason.trim()) return;

        setIsProcessing(true);
        try {
            const res = await fetch(`/api/admin/lgpd-requests/${selectedRequest.id}/reject`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    admin_id: session.user.id,
                    reason: rejectReason
                })
            });

            if (res.ok) {
                setShowRejectModal(false);
                setSelectedRequest(null);
                setRejectReason('');
                fetchRequests();
            }
        } catch (err) {
            console.error('Erro ao rejeitar:', err);
        } finally {
            setIsProcessing(false);
        }
    };

    return (
        <div className="p-8 bg-gray-50 min-h-screen">
            {/* Header */}
            <div className="mb-8">
                <div className="flex items-center gap-3 mb-2">
                    <Shield className="w-8 h-8 text-emerald-600" />
                    <h1 className="text-3xl font-bold text-gray-900">Gestão LGPD</h1>
                    {pendingCount > 0 && (
                        <span className="px-3 py-1 bg-amber-500 text-white text-sm font-bold rounded-full animate-pulse">
                            {pendingCount} pendente{pendingCount > 1 ? 's' : ''}
                        </span>
                    )}
                </div>
                <p className="text-gray-500">
                    Gerencie solicitações de exclusão de dados (LGPD Art. 18, VI - Direito ao Esquecimento)
                </p>
            </div>

            {/* Alert */}
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-6 flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-600 mt-0.5" />
                <div>
                    <h3 className="font-semibold text-amber-800">Atenção</h3>
                    <p className="text-sm text-amber-700">
                        Ao aprovar uma solicitação, <strong>todos os dados do cliente serão permanentemente excluídos</strong>.
                        Esta ação não pode ser desfeita. O cliente receberá uma confirmação via WhatsApp.
                    </p>
                </div>
            </div>

            {/* Filtros */}
            <div className="bg-white rounded-xl shadow-sm p-4 mb-6">
                <div className="flex items-center gap-4">
                    <Filter className="w-5 h-5 text-gray-400" />
                    <select
                        value={statusFilter}
                        onChange={(e) => setStatusFilter(e.target.value)}
                        className="px-4 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
                    >
                        <option value="all">Todos os status</option>
                        <option value="pending">Pendentes</option>
                        <option value="approved">Aprovados</option>
                        <option value="rejected">Rejeitados</option>
                    </select>
                </div>
            </div>

            {/* Lista */}
            <div className="bg-white rounded-xl shadow-sm overflow-hidden">
                {isLoading ? (
                    <div className="p-12 text-center text-gray-400">Carregando...</div>
                ) : requests.length === 0 ? (
                    <div className="p-12 text-center text-gray-400">
                        <Shield className="w-12 h-12 mx-auto mb-4 opacity-50" />
                        <p>Nenhuma solicitação encontrada</p>
                    </div>
                ) : (
                    <div className="divide-y divide-gray-100">
                        {requests.map((req) => {
                            const statusInfo = statusConfig[req.status];
                            const StatusIcon = statusInfo.icon;

                            return (
                                <div key={req.id} className="p-6 hover:bg-gray-50 transition-colors">
                                    <div className="flex items-center justify-between">
                                        <div className="flex items-center gap-4">
                                            <div className="w-12 h-12 rounded-full bg-gray-100 flex items-center justify-center">
                                                <Phone className="w-6 h-6 text-gray-500" />
                                            </div>
                                            <div>
                                                <div className="font-semibold text-gray-900 text-lg">
                                                    {req.phone}
                                                </div>
                                                <div className="flex items-center gap-4 text-sm text-gray-500 mt-1">
                                                    <span className="flex items-center gap-1">
                                                        <Calendar className="w-4 h-4" />
                                                        Solicitado em {formatDate(req.requested_at)}
                                                    </span>
                                                    {req.processed_by_nome && (
                                                        <span className="flex items-center gap-1">
                                                            <User className="w-4 h-4" />
                                                            Processado por {req.processed_by_nome}
                                                        </span>
                                                    )}
                                                </div>
                                                {req.rejection_reason && (
                                                    <div className="mt-2 text-sm text-red-600 bg-red-50 px-3 py-1 rounded-lg inline-block">
                                                        Motivo: {req.rejection_reason}
                                                    </div>
                                                )}
                                            </div>
                                        </div>

                                        <div className="flex items-center gap-4">
                                            <span className={cn(
                                                "inline-flex items-center gap-1 px-3 py-1 rounded-full text-sm font-medium text-white",
                                                statusInfo.color
                                            )}>
                                                <StatusIcon className="w-4 h-4" />
                                                {statusInfo.label}
                                            </span>

                                            {req.status === 'pending' && (
                                                <div className="flex gap-2">
                                                    <button
                                                        onClick={() => {
                                                            setSelectedRequest(req);
                                                            setShowApproveModal(true);
                                                        }}
                                                        className="px-4 py-2 bg-emerald-500 text-white text-sm font-medium rounded-lg hover:bg-emerald-600 transition-colors flex items-center gap-2"
                                                    >
                                                        <CheckCircle className="w-4 h-4" />
                                                        Aprovar
                                                    </button>
                                                    <button
                                                        onClick={() => {
                                                            setSelectedRequest(req);
                                                            setShowRejectModal(true);
                                                        }}
                                                        className="px-4 py-2 bg-red-500 text-white text-sm font-medium rounded-lg hover:bg-red-600 transition-colors flex items-center gap-2"
                                                    >
                                                        <XCircle className="w-4 h-4" />
                                                        Rejeitar
                                                    </button>
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>

            {/* Modal Aprovar */}
            <Modal
                isOpen={showApproveModal}
                onClose={() => setShowApproveModal(false)}
                onConfirm={handleApprove}
                title="Confirmar Exclusão de Dados"
                message={`Você está prestes a excluir PERMANENTEMENTE todos os dados do cliente ${selectedRequest?.phone}. Esta ação não pode ser desfeita. O cliente será notificado via WhatsApp.`}
                type="confirm"
                confirmText={isProcessing ? "Processando..." : "Sim, Excluir Dados"}
                cancelText="Cancelar"
            />

            {/* Modal Rejeitar */}
            {showRejectModal && (
                <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
                    <div className="bg-white rounded-2xl p-6 w-full max-w-md shadow-2xl">
                        <h2 className="text-xl font-bold text-gray-900 mb-4">Rejeitar Solicitação</h2>
                        <p className="text-gray-600 mb-4">
                            Informe o motivo da rejeição para o cliente {selectedRequest?.phone}:
                        </p>
                        <textarea
                            value={rejectReason}
                            onChange={(e) => setRejectReason(e.target.value)}
                            placeholder="Ex: Dados necessários para obrigação legal..."
                            className="w-full p-3 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-red-500 focus:border-transparent resize-none"
                            rows={3}
                        />
                        <div className="flex gap-3 mt-4">
                            <button
                                onClick={() => {
                                    setShowRejectModal(false);
                                    setRejectReason('');
                                }}
                                className="flex-1 px-4 py-2 border border-gray-200 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors"
                            >
                                Cancelar
                            </button>
                            <button
                                onClick={handleReject}
                                disabled={!rejectReason.trim() || isProcessing}
                                className="flex-1 px-4 py-2 bg-red-500 text-white rounded-lg hover:bg-red-600 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                            >
                                {isProcessing ? "Processando..." : "Rejeitar"}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
