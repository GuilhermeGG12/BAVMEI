'use client';

import { useState, useEffect } from 'react';
import { History, Search, Filter, Download, Eye, Calendar, User, Phone, CheckCircle, Clock, Bot, AlertCircle } from 'lucide-react';
import { cn } from '@/lib/utils';
import { format } from 'date-fns';
import { ptBR } from 'date-fns/locale';

interface AuditRecord {
    id: string;
    phone: string;
    cnpj?: string;
    razao_social?: string;
    status: 'bot' | 'waiting' | 'human' | 'resolved';
    consultor_id?: string;
    consultor_nome?: string;
    consultor_email?: string;
    created_at: string;
    transferred_at?: string;
    resolved_at?: string;
    mensagens_count?: number;
}

interface Consultor {
    id: string;
    nome: string;
    email: string;
}

const statusConfig = {
    bot: { label: 'Bot', color: 'bg-blue-500', icon: Bot },
    waiting: { label: 'Aguardando', color: 'bg-amber-500', icon: Clock },
    human: { label: 'Em Atendimento', color: 'bg-emerald-500', icon: User },
    resolved: { label: 'Resolvido', color: 'bg-gray-500', icon: CheckCircle },
};

export default function HistoricoPage() {
    const [records, setRecords] = useState<AuditRecord[]>([]);
    const [consultores, setConsultores] = useState<Consultor[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [totalRecords, setTotalRecords] = useState(0);

    // Filtros
    const [searchQuery, setSearchQuery] = useState('');
    const [statusFilter, setStatusFilter] = useState<string>('all');
    const [consultorFilter, setConsultorFilter] = useState<string>('all');
    const [dateFrom, setDateFrom] = useState('');
    const [dateTo, setDateTo] = useState('');

    // Paginação
    const [page, setPage] = useState(1);
    const limit = 20;

    // Buscar consultores para o filtro
    useEffect(() => {
        fetch('/api/admin/users')
            .then(res => res.json())
            .then(data => {
                // Handle both array response and object with users property
                const users = Array.isArray(data) ? data : (data.users || []);
                setConsultores(users);
            })
            .catch(err => console.error('Erro ao buscar consultores:', err));
    }, []);

    // Buscar histórico
    useEffect(() => {
        setIsLoading(true);
        const params = new URLSearchParams({
            page: page.toString(),
            limit: limit.toString(),
        });

        if (searchQuery) params.append('search', searchQuery);
        if (statusFilter !== 'all') params.append('status', statusFilter);
        if (consultorFilter !== 'all') params.append('consultor_id', consultorFilter);
        if (dateFrom) params.append('date_from', dateFrom);
        if (dateTo) params.append('date_to', dateTo);

        fetch(`/api/admin/audit?${params}`)
            .then(res => res.json())
            .then(data => {
                setRecords(data.records || []);
                setTotalRecords(data.total || 0);
            })
            .catch(err => console.error('Erro ao buscar histórico:', err))
            .finally(() => setIsLoading(false));
    }, [page, searchQuery, statusFilter, consultorFilter, dateFrom, dateTo]);

    const totalPages = Math.ceil(totalRecords / limit);

    const formatDate = (date: string | undefined) => {
        if (!date) return '-';
        return format(new Date(date), "dd/MM/yyyy HH:mm", { locale: ptBR });
    };

    const exportCSV = () => {
        const headers = ['ID', 'Telefone', 'CNPJ', 'Razão Social', 'Status', 'Consultor', 'Criado em', 'Transferido em', 'Resolvido em'];
        const rows = records.map(r => [
            r.id,
            r.phone,
            r.cnpj || '',
            r.razao_social || '',
            statusConfig[r.status]?.label || r.status,
            r.consultor_nome || 'N/A',
            formatDate(r.created_at),
            formatDate(r.transferred_at),
            formatDate(r.resolved_at),
        ]);

        const csv = [headers.join(','), ...rows.map(r => r.map(c => `"${c}"`).join(','))].join('\n');
        const blob = new Blob([csv], { type: 'text/csv' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `historico_${format(new Date(), 'yyyy-MM-dd')}.csv`;
        a.click();
    };

    return (
        <div className="p-8 bg-gray-50 min-h-screen">
            {/* Header */}
            <div className="mb-8">
                <div className="flex items-center gap-3 mb-2">
                    <History className="w-8 h-8 text-emerald-600" />
                    <h1 className="text-3xl font-bold text-gray-900">Histórico de Atendimentos</h1>
                </div>
                <p className="text-gray-500">Auditoria completa de todos os atendimentos e seus responsáveis</p>
            </div>

            {/* Filtros */}
            <div className="bg-white rounded-xl shadow-sm p-6 mb-6">
                <div className="flex items-center gap-2 mb-4">
                    <Filter className="w-5 h-5 text-gray-400" />
                    <span className="font-semibold text-gray-700">Filtros</span>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
                    {/* Busca */}
                    <div className="relative">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                        <input
                            type="text"
                            placeholder="Buscar telefone/CNPJ..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            className="w-full pl-10 pr-4 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
                        />
                    </div>

                    {/* Status */}
                    <select
                        value={statusFilter}
                        onChange={(e) => setStatusFilter(e.target.value)}
                        className="w-full px-4 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
                    >
                        <option value="all">Todos os status</option>
                        <option value="bot">Bot</option>
                        <option value="waiting">Aguardando</option>
                        <option value="human">Em Atendimento</option>
                        <option value="resolved">Resolvido</option>
                    </select>

                    {/* Consultor */}
                    <select
                        value={consultorFilter}
                        onChange={(e) => setConsultorFilter(e.target.value)}
                        className="w-full px-4 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
                    >
                        <option value="all">Todos os consultores</option>
                        {consultores.map(c => (
                            <option key={c.id} value={c.id}>{c.nome}</option>
                        ))}
                    </select>

                    {/* Data De */}
                    <div className="relative">
                        <Calendar className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                        <input
                            type="date"
                            value={dateFrom}
                            onChange={(e) => setDateFrom(e.target.value)}
                            className="w-full pl-10 pr-4 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
                        />
                    </div>

                    {/* Data Até */}
                    <div className="relative">
                        <Calendar className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                        <input
                            type="date"
                            value={dateTo}
                            onChange={(e) => setDateTo(e.target.value)}
                            className="w-full pl-10 pr-4 py-2 border border-gray-200 rounded-lg text-sm focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
                        />
                    </div>
                </div>

                {/* Export button */}
                <div className="mt-4 flex justify-end">
                    <button
                        onClick={exportCSV}
                        className="flex items-center gap-2 px-4 py-2 bg-emerald-500 text-white rounded-lg hover:bg-emerald-600 transition-colors text-sm font-medium"
                    >
                        <Download className="w-4 h-4" />
                        Exportar CSV
                    </button>
                </div>
            </div>

            {/* Stats */}
            <div className="mb-6 flex items-center justify-between">
                <span className="text-sm text-gray-500">
                    Mostrando {records.length} de {totalRecords} registros
                </span>
            </div>

            {/* Tabela */}
            <div className="bg-white rounded-xl shadow-sm overflow-hidden">
                {isLoading ? (
                    <div className="p-12 text-center text-gray-400">
                        Carregando...
                    </div>
                ) : records.length === 0 ? (
                    <div className="p-12 text-center text-gray-400">
                        <AlertCircle className="w-12 h-12 mx-auto mb-4 opacity-50" />
                        Nenhum registro encontrado
                    </div>
                ) : (
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                            <thead className="bg-gray-50 border-b border-gray-200">
                                <tr>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">Cliente</th>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">CNPJ</th>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">Status</th>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">Consultor Responsável</th>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">Criado em</th>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">Transferido</th>
                                    <th className="px-6 py-4 text-left font-semibold text-gray-600">Resolvido</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-gray-100">
                                {records.map((record) => {
                                    const statusInfo = statusConfig[record.status];
                                    const StatusIcon = statusInfo?.icon || AlertCircle;

                                    return (
                                        <tr key={record.id} className="hover:bg-gray-50 transition-colors">
                                            <td className="px-6 py-4">
                                                <div className="flex items-center gap-2">
                                                    <Phone className="w-4 h-4 text-gray-400" />
                                                    <div>
                                                        <div className="font-medium text-gray-900">{record.phone}</div>
                                                        {record.razao_social && (
                                                            <div className="text-xs text-gray-500 truncate max-w-[200px]">
                                                                {record.razao_social}
                                                            </div>
                                                        )}
                                                    </div>
                                                </div>
                                            </td>
                                            <td className="px-6 py-4 text-gray-600">
                                                {record.cnpj || '-'}
                                            </td>
                                            <td className="px-6 py-4">
                                                <span className={cn(
                                                    "inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-medium text-white",
                                                    statusInfo?.color || 'bg-gray-500'
                                                )}>
                                                    <StatusIcon className="w-3 h-3" />
                                                    {statusInfo?.label || record.status}
                                                </span>
                                            </td>
                                            <td className="px-6 py-4">
                                                {record.consultor_nome ? (
                                                    <div className="flex items-center gap-2">
                                                        <div className="w-8 h-8 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-700 font-bold text-xs">
                                                            {record.consultor_nome.substring(0, 2).toUpperCase()}
                                                        </div>
                                                        <div>
                                                            <div className="font-medium text-gray-900">{record.consultor_nome}</div>
                                                            <div className="text-xs text-gray-500">{record.consultor_email}</div>
                                                        </div>
                                                    </div>
                                                ) : (
                                                    <span className="text-gray-400">Não atribuído</span>
                                                )}
                                            </td>
                                            <td className="px-6 py-4 text-gray-600 text-xs">
                                                {formatDate(record.created_at)}
                                            </td>
                                            <td className="px-6 py-4 text-gray-600 text-xs">
                                                {formatDate(record.transferred_at)}
                                            </td>
                                            <td className="px-6 py-4 text-gray-600 text-xs">
                                                {formatDate(record.resolved_at)}
                                            </td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                )}

                {/* Paginação */}
                {totalPages > 1 && (
                    <div className="px-6 py-4 border-t border-gray-200 flex items-center justify-between">
                        <button
                            onClick={() => setPage(p => Math.max(1, p - 1))}
                            disabled={page === 1}
                            className="px-4 py-2 text-sm font-medium text-gray-600 hover:text-gray-900 disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                            Anterior
                        </button>
                        <span className="text-sm text-gray-500">
                            Página {page} de {totalPages}
                        </span>
                        <button
                            onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                            disabled={page === totalPages}
                            className="px-4 py-2 text-sm font-medium text-gray-600 hover:text-gray-900 disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                            Próxima
                        </button>
                    </div>
                )}
            </div>
        </div>
    );
}
