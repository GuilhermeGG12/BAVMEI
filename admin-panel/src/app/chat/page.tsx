'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams } from 'next/navigation';
import { useSession } from 'next-auth/react';
import { Search, Filter, MoreVertical, Send, CheckCheck, MessageSquare, Clock, ShieldCheck, X, CheckCircle, User, Paperclip, RefreshCw } from 'lucide-react';
import { cn } from '@/lib/utils';
import { io, Socket } from 'socket.io-client';
import { Modal } from '@/components/ui/Modal';
import { config } from '@/lib/config';

interface Message {
    id: string;
    sender: 'bot' | 'user' | 'consultant';
    content: string;
    media_type?: string;
    media_url?: string;
    created_at: string;
}

interface Atendimento {
    id: string;
    phone: string;
    razao_social?: string;
    status: 'bot' | 'waiting' | 'human' | 'resolved';
    consultor_id?: string;
    created_at: string;
    unread_count?: number;
    total_atendimentos?: number;
}

export default function ChatPage() {
    const searchParams = useSearchParams();
    const { data: session } = useSession();
    const [atendimentos, setAtendimentos] = useState<Atendimento[]>([]);
    const [selectedAtendimento, setSelectedAtendimento] = useState<Atendimento | null>(null);
    const [messages, setMessages] = useState<Message[]>([]);
    const [inputText, setInputText] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [isResolving, setIsResolving] = useState(false);
    const [searchQuery, setSearchQuery] = useState('');
    const [statusFilter, setStatusFilter] = useState<string | null>(null);
    const [queueFilter, setQueueFilter] = useState<'meus' | 'fila' | 'todos'>('meus');
    const scrollRef = useRef<HTMLDivElement>(null);
    const socketRef = useRef<Socket | null>(null);
    const fileInputRef = useRef<HTMLInputElement>(null);

    const isAdmin = session?.user?.role === 'admin';
    const currentUserId = session?.user?.id;
    const whatsappBaseUrl = config.getWhatsAppHttpUrl();
    const resolveMediaUrl = useCallback((mediaUrl: string) => {
        if (mediaUrl.startsWith('http://') || mediaUrl.startsWith('https://')) {
            return mediaUrl;
        }

        const needsSlash = !mediaUrl.startsWith('/');
        return `${whatsappBaseUrl}${needsSlash ? '/' : ''}${mediaUrl}`;
    }, [whatsappBaseUrl]);

    useEffect(() => {
        if (isAdmin) {
            setQueueFilter('todos');
            return;
        }

        if (queueFilter === 'todos') {
            setQueueFilter('meus');
        }
    }, [isAdmin, queueFilter]);

    // Modal states
    const [showConfirmModal, setShowConfirmModal] = useState(false);
    const [showSuccessModal, setShowSuccessModal] = useState(false);

    // 1. Conectar Socket.IO
    useEffect(() => {
        // Conecta no WhatsApp Service - URL dinâmica para produção
        const socketUrl = config.getSocketUrl();

        const socket = io(socketUrl);
        socketRef.current = socket;

        socket.on('new_message', (data: any) => {
            console.log('socket[new_message]:', data);

            // Verifica se a conversa já existe na lista
            setAtendimentos(prev => {
                const existingAt = prev.find(at => at.phone === data.phone);

                if (!existingAt) {
                    // Nova conversa: refetch da lista para obter dados completos
                    fetchAtendimentos();
                    return prev;
                }

                // Se o chat está em status 'bot' ou 'waiting', status pode mudar (transbordo)
                // Força refetch para capturar mudanças de estado
                if (existingAt.status === 'bot' || existingAt.status === 'waiting') {
                    fetchAtendimentos();
                }

                // Atualiza conversa existente (para mostrar badge imediato)
                return prev.map(at => {
                    if (at.phone === data.phone) {
                        return { ...at, lastMsg: data.content, unread_count: (at.unread_count || 0) + 1 };
                    }
                    return at;
                });
            });

            // Se for o atendimento selecionado, adiciona na janela de chat
            if (selectedAtendimento?.phone === data.phone) {
                const newMsg: Message = {
                    id: Math.random().toString(),
                    sender: data.sender === 'cliente' ? 'user' : 'bot',
                    content: data.content,
                    media_type: data.mediaType || undefined,
                    media_url: data.mediaUrl || undefined,
                    created_at: data.timestamp
                };
                setMessages(prev => [...prev, newMsg]);
            }
        });

        socket.on('message_sent', (data: any) => {
            // Quando o consultor (nós ou outro) envia
            if (selectedAtendimento?.phone === data.phone) {
                setMessages(prev => [...prev, {
                    id: Math.random().toString(),
                    sender: 'consultant',
                    content: data.content,
                    created_at: data.timestamp
                }]);
            }
        });

        return () => {
            socket.disconnect();
        };
    }, [selectedAtendimento]);

    // 2. Buscar Atendimentos (agrupados por telefone)
    const fetchAtendimentos = async () => {
        try {
            const res = await fetch('/api/atendimentos/grouped');
            const data = await res.json();
            setAtendimentos(data);
        } catch (err) {
            console.error('Erro ao buscar atendimentos:', err);
        }
    };

    // Auto-select from URL param only on initial load
    const hasAutoSelected = useRef(false);

    useEffect(() => {
        fetchAtendimentos().then(() => {
            // Auto-selecionar apenas no primeiro carregamento
            const atendimentoId = searchParams.get('atendimento_id');
            if (atendimentoId && !hasAutoSelected.current) {
                hasAutoSelected.current = true;
                fetch('/api/atendimentos')
                    .then(res => res.json())
                    .then(data => {
                        const atendimento = data.find((at: Atendimento) => at.id === atendimentoId);
                        if (atendimento && !selectedAtendimento) {
                            setSelectedAtendimento(atendimento);
                        }
                    });
            }
        });
    }, []);

    useEffect(() => {
        if (!selectedAtendimento) return;

        // Limpa contador de não lidas localmente
        if (selectedAtendimento.unread_count && selectedAtendimento.unread_count > 0) {
            setAtendimentos(prev => prev.map(at =>
                at.id === selectedAtendimento.id ? { ...at, unread_count: 0 } : at
            ));
            // Atualiza o objeto selecionado também para não mostrar unread
            setSelectedAtendimento(prev => prev ? { ...prev, unread_count: 0 } : null);
        }

        const fetchMessages = async () => {
            setIsLoading(true);
            try {
                // Busca todas as mensagens do cliente (histórico completo)
                const res = await fetch(`/api/clientes/${selectedAtendimento.phone}/mensagens`);
                const data = await res.json();
                // API retorna em ordem DESC, precisamos inverter para mostrar cronologicamente
                setMessages(data.reverse());
            } catch (err) {
                console.error('Erro ao buscar mensagens:', err);
            } finally {
                setIsLoading(false);
            }
        };

        fetchMessages();
    }, [selectedAtendimento?.id]); // Dependência apenas do ID para evitar loop

    // Scroll para o fim
    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages]);

    // Enviar Mensagem
    const sendMessage = async () => {
        if (!inputText.trim() || !selectedAtendimento) return;

        const text = inputText;
        setInputText('');

        try {
            await fetch(`/api/atendimentos/${selectedAtendimento.id}/mensagens`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    phone: selectedAtendimento.phone,
                    message: text,
                    consultor_id: session?.user?.id
                })
            });
            // O Socket.IO 'message_sent' vai atualizar o chat para nós e outros
        } catch (err) {
            console.error('Erro ao enviar mensagem:', err);
        }
    };

    // CORREÇÃO DO BUG: Atualizar tanto estado local quanto lista
    const assumirAtendimento = async () => {
        if (!selectedAtendimento) return;
        try {
            const consultorId = session?.user?.id || '';
            await fetch(`/api/atendimentos/${selectedAtendimento.id}/assumir?consultor_id=${consultorId}`, {
                method: 'POST'
            });

            const updatedAtendimento = { ...selectedAtendimento, status: 'human', consultor_id: consultorId } as Atendimento;

            // Atualiza estado local do selecionado
            setSelectedAtendimento(updatedAtendimento);

            // Atualiza também a lista para refletir mudança (incluindo consultor_id para filtros)
            setAtendimentos(prev => prev.map(at =>
                at.id === selectedAtendimento.id
                    ? updatedAtendimento
                    : at
            ));

        } catch (err) {
            console.error('Erro ao assumir:', err);
        }
    };

    // Devolver atendimento ao bot
    const devolverAoBot = async () => {
        if (!selectedAtendimento) return;
        try {
            await fetch(`/api/atendimentos/${selectedAtendimento.id}/release`, {
                method: 'POST'
            });

            const updatedAtendimento = { ...selectedAtendimento, status: 'bot', consultor_id: undefined } as Atendimento;

            // Atualiza estado local
            setSelectedAtendimento(updatedAtendimento);

            // Atualiza lista
            setAtendimentos(prev => prev.map(at =>
                at.id === selectedAtendimento.id
                    ? updatedAtendimento
                    : at
            ));

        } catch (err) {
            console.error('Erro ao devolver:', err);
        }
    };

    // NOVO: Resolver atendimento
    const resolverAtendimento = async () => {
        if (!selectedAtendimento) return;

        setIsResolving(true);
        try {
            await fetch(`/api/atendimentos/${selectedAtendimento.id}/resolver`, {
                method: 'POST'
            });

            // Atualiza lista
            setAtendimentos(prev => prev.map(at =>
                at.id === selectedAtendimento.id
                    ? { ...at, status: 'resolved' }
                    : at
            ));

            // Desseleciona automaticamente
            setSelectedAtendimento(null);
            setMessages([]);

            // Fecha modal de confirmação e abre modal de sucesso
            setShowConfirmModal(false);
            setShowSuccessModal(true);

        } catch (err) {
            console.error('Erro ao resolver:', err);
        } finally {
            setIsResolving(false);
        }
    };

    // Upload de arquivo (imagem/PDF) - suporta múltiplos arquivos
    const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
        const files = event.target.files;
        if (!files || files.length === 0 || !selectedAtendimento) return;

        const whatsappUrl = whatsappBaseUrl;

        // Processa cada arquivo
        for (let i = 0; i < files.length; i++) {
            const file = files[i];

            // Converte para base64
            const base64 = await new Promise<string>((resolve) => {
                const reader = new FileReader();
                reader.onload = () => {
                    const result = (reader.result as string).split(',')[1];
                    resolve(result);
                };
                reader.readAsDataURL(file);
            });

            const isImage = file.type.startsWith('image/');
            const mediaContent = isImage ? '[IMAGEM ENVIADA]' : `[DOCUMENTO] ${file.name}`;

            try {
                const response = await fetch(`${whatsappUrl}/send-media`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        to: selectedAtendimento.phone,
                        filename: file.name,
                        base64,
                        mimetype: file.type
                    })
                });

                if (response.ok) {
                    // Salva no banco de dados para persistir
                    await fetch(`/api/atendimentos/${selectedAtendimento.id}/media`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
                            content: mediaContent,
                            media_type: isImage ? 'image' : 'document',
                            media_url: null // O arquivo foi enviado diretamente, não temos URL local
                        })
                    });

                    // Adiciona mensagem visual local
                    const newMsg: Message = {
                        id: Math.random().toString(),
                        sender: 'consultant',
                        content: mediaContent,
                        media_type: isImage ? 'image' : 'document',
                        created_at: new Date().toISOString()
                    };
                    setMessages(prev => [...prev, newMsg]);
                }
            } catch (error) {
                console.error('Erro ao enviar arquivo:', error);
            }
        }

        // Limpa o input
        if (fileInputRef.current) {
            fileInputRef.current.value = '';
        }
    };

    // Filtrar atendimentos por fila e status
    const atendimentosFiltrados = atendimentos
        .filter(at => {
            // Se um filtro de status específico foi selecionado, prioriza ele
            // Isso permite ver chats de 'bot' mesmo sem estar em "Todos"
            if (statusFilter) {
                return at.status === statusFilter;
            }

            // Filtro de fila (quando não há statusFilter)
            if (queueFilter === 'meus' || (!isAdmin && queueFilter === 'todos')) {
                return at.consultor_id === currentUserId;
            } else if (queueFilter === 'fila') {
                return at.status === 'waiting' && !at.consultor_id;
            }
            // 'todos' mostra tudo (só admin deveria ver)
            return true;
        })
        .filter(at =>
            !searchQuery ||
            at.phone.includes(searchQuery) ||
            at.razao_social?.toLowerCase().includes(searchQuery.toLowerCase())
        );

    return (
        <>
            <div className="flex h-full overflow-hidden bg-white">
                {/* Lista de Atendimentos */}
                <div className="w-80 flex-shrink-0 border-r border-gray-200 flex flex-col bg-gray-50/50">
                    <div className="p-4 bg-white border-b border-gray-200">
                        <div className="flex items-center justify-between mb-4">
                            <h2 className="text-xl font-bold text-gray-900">Mensagens</h2>
                            <button
                                onClick={fetchAtendimentos}
                                className="p-2 hover:bg-gray-100 rounded-full transition-colors"
                                title="Atualizar lista"
                            >
                                <Filter className="w-5 h-5 text-gray-500" />
                            </button>
                        </div>
                        <div className="relative">
                            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                            <input
                                type="text"
                                placeholder="Buscar conversa..."
                                value={searchQuery}
                                onChange={(e) => setSearchQuery(e.target.value)}
                                className="w-full pl-10 pr-4 py-2 bg-gray-100 border-none rounded-lg text-sm focus:ring-2 focus:ring-emerald-500/20 transition-all"
                            />
                            {searchQuery && (
                                <button
                                    onClick={() => setSearchQuery('')}
                                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                                >
                                    <X className="w-4 h-4" />
                                </button>
                            )}
                        </div>
                    </div>

                    {/* Tabs de Fila */}
                    <div className="px-4 py-2 bg-gradient-to-r from-gray-50 to-white border-b border-gray-100 flex gap-1">
                        {[
                            { key: 'meus', label: 'Meus', icon: User },
                            { key: 'fila', label: 'Fila', icon: Clock },
                            ...(isAdmin ? [{ key: 'todos', label: 'Todos', icon: MessageSquare }] : [])
                        ].map((tab) => (
                            <button
                                key={tab.key}
                                onClick={() => setQueueFilter(tab.key as 'meus' | 'fila' | 'todos')}
                                className={cn(
                                    "flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold transition-all",
                                    queueFilter === tab.key
                                        ? "bg-emerald-500 text-white shadow-sm"
                                        : "bg-white text-gray-600 hover:bg-gray-100 border border-gray-200"
                                )}
                            >
                                <tab.icon className="w-3.5 h-3.5" />
                                {tab.label}
                            </button>
                        ))}
                    </div>

                    {/* Filtros de Status */}
                    <div className="px-4 py-3 bg-white border-b border-gray-100 flex gap-2 overflow-x-auto">
                        {[
                            { key: 'all', label: 'Todos' },
                            { key: 'waiting', label: 'Aguardando' },
                            { key: 'human', label: 'Atendendo' },
                            { key: 'bot', label: 'Bot' },
                            { key: 'resolved', label: 'Resolvidos' }
                        ].map((filter) => (
                            <button
                                key={filter.key}
                                onClick={() => setStatusFilter(filter.key === 'all' ? null : filter.key)}
                                className={cn(
                                    "px-3 py-1.5 rounded-lg text-xs font-semibold transition-all whitespace-nowrap",
                                    (filter.key === 'all' && !statusFilter) || statusFilter === filter.key
                                        ? "bg-emerald-500 text-white shadow-sm"
                                        : "bg-gray-100 text-gray-600 hover:bg-gray-200"
                                )}
                            >
                                {filter.label}
                            </button>
                        ))}
                    </div>

                    <div className="flex-1 overflow-y-auto">
                        {atendimentosFiltrados.map((at) => (
                            <div
                                key={at.id}
                                onClick={() => setSelectedAtendimento(at)}
                                className={cn(
                                    "p-4 flex gap-3 cursor-pointer transition-all duration-200 border-b border-gray-100 relative group",
                                    selectedAtendimento?.id === at.id
                                        ? "bg-white border-l-4 border-l-emerald-500 shadow-md"
                                        : "hover:bg-white/80 hover:shadow-sm",
                                    at.status === 'waiting' && "bg-amber-50/40 hover:bg-amber-50/60"
                                )}
                            >
                                {/* Badge de status flutuante para "waiting" */}
                                {at.status === 'waiting' && (
                                    <div className="absolute top-2 right-2 flex items-center gap-1.5 bg-amber-500 text-white px-2 py-0.5 rounded-full text-[10px] font-bold animate-pulse shadow-lg">
                                        <Clock className="w-3 h-3" />
                                        URGENTE
                                    </div>
                                )}

                                <div className={cn(
                                    "w-12 h-12 rounded-full flex-shrink-0 flex items-center justify-center font-bold text-sm shadow-sm transition-all",
                                    at.status === 'bot' ? "bg-gradient-to-br from-blue-400 to-blue-600 text-white" :
                                        at.status === 'waiting' ? "bg-gradient-to-br from-amber-400 to-amber-600 text-white ring-4 ring-amber-200 ring-offset-2" :
                                            at.status === 'human' ? "bg-gradient-to-br from-emerald-400 to-emerald-600 text-white" :
                                                "bg-gray-200 text-gray-600"
                                )}>
                                    {at.razao_social ? at.razao_social.substring(0, 1) : at.phone.substring(at.phone.length - 2)}
                                </div>

                                <div className="flex-1 min-w-0">
                                    <div className="flex justify-between items-start mb-1">
                                        <h3 className="font-semibold text-gray-900 truncate">
                                            {at.razao_social || at.phone}
                                        </h3>
                                        <span className="text-[10px] text-gray-400 whitespace-nowrap ml-2">
                                            {new Date(at.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                        </span>
                                    </div>

                                    <div className="flex justify-between items-center gap-2">
                                        <div className="flex items-center gap-1.5">
                                            <span className={cn(
                                                "text-[10px] font-bold uppercase px-2 py-0.5 rounded-md",
                                                at.status === 'bot' && "bg-blue-100 text-blue-700",
                                                at.status === 'waiting' && "bg-amber-100 text-amber-700",
                                                at.status === 'human' && "bg-emerald-100 text-emerald-700",
                                                at.status === 'resolved' && "bg-gray-100 text-gray-500"
                                            )}>
                                                {at.status}
                                            </span>

                                            {at.total_atendimentos && at.total_atendimentos > 1 && (
                                                <span className="text-[10px] text-gray-400" title={`${at.total_atendimentos} atendimentos anteriores`}>
                                                    📋 {at.total_atendimentos}
                                                </span>
                                            )}
                                        </div>

                                        {at.unread_count && at.unread_count > 0 ? (
                                            <span className="bg-emerald-500 text-white text-[10px] px-2 py-0.5 rounded-full min-w-[20px] text-center font-bold shadow-md">
                                                {at.unread_count}
                                            </span>
                                        ) : null}
                                    </div>
                                </div>
                            </div>
                        ))}

                        {atendimentosFiltrados.length === 0 && (
                            <div className="p-8 text-center text-gray-400 text-sm">
                                Nenhum atendimento encontrado
                            </div>
                        )}
                    </div>
                </div>

                {/* Janela de Chat */}
                {selectedAtendimento ? (
                    <div className="flex-1 flex flex-col min-w-0 bg-white shadow-2xl relative z-10">
                        {/* Header do Chat */}
                        <div className="p-4 border-b border-gray-200 flex items-center justify-between bg-white/80 backdrop-blur-md sticky top-0 z-10">
                            <div className="flex items-center gap-3">
                                <div className="w-10 h-10 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-700 font-bold">
                                    {selectedAtendimento.razao_social ? selectedAtendimento.razao_social.substring(0, 1) : selectedAtendimento.phone.substring(selectedAtendimento.phone.length - 2)}
                                </div>
                                <div>
                                    <h3 className="font-bold text-gray-900">{selectedAtendimento.razao_social || selectedAtendimento.phone}</h3>
                                    <div className="flex items-center gap-1.5">
                                        <div className={cn(
                                            "w-2 h-2 rounded-full animate-pulse",
                                            selectedAtendimento.status === 'human' ? "bg-emerald-500" : "bg-gray-400"
                                        )} />
                                        <span className="text-xs text-gray-400 font-medium">Status: {selectedAtendimento.status}</span>
                                    </div>
                                </div>
                            </div>

                            <div className="flex items-center gap-3">
                                {selectedAtendimento.status === 'waiting' && (
                                    <button
                                        onClick={assumirAtendimento}
                                        className="px-8 py-3 bg-gradient-to-r from-amber-500 to-amber-600 text-white text-sm font-bold rounded-xl hover:from-amber-600 hover:to-amber-700 transition-all duration-300 shadow-lg shadow-amber-500/30 hover:shadow-xl hover:scale-105 hover:-translate-y-0.5 flex items-center gap-2 animate-pulse cursor-pointer active:scale-95"
                                    >
                                        <Clock className="w-5 h-5" />
                                        Assumir Conversa
                                    </button>
                                )}

                                {selectedAtendimento.status === 'human' && (
                                    <div className="flex items-center gap-3">
                                        <div className="flex items-center gap-2 px-4 py-2.5 bg-emerald-50 border border-emerald-200 rounded-xl">
                                            <div className="w-2.5 h-2.5 bg-emerald-500 rounded-full animate-pulse"></div>
                                            <span className="text-sm font-semibold text-emerald-700">Você está atendendo</span>
                                        </div>
                                        <button
                                            onClick={devolverAoBot}
                                            className="px-6 py-3 bg-gradient-to-r from-blue-500 to-blue-600 text-white text-sm font-bold rounded-xl hover:from-blue-600 hover:to-blue-700 transition-all duration-300 shadow-lg shadow-blue-500/30 hover:shadow-xl hover:scale-105 hover:-translate-y-0.5 flex items-center gap-2 cursor-pointer active:scale-95"
                                        >
                                            <RefreshCw className="w-5 h-5" />
                                            Devolver ao Bot
                                        </button>
                                    </div>
                                )}

                                {selectedAtendimento.status === 'bot' && (
                                    <div className="flex items-center gap-2 px-4 py-2 bg-blue-50 border border-blue-200 rounded-xl">
                                        <div className="w-2 h-2 bg-blue-500 rounded-full animate-pulse"></div>
                                        <span className="text-sm font-medium text-blue-700">Bot em controle</span>
                                    </div>
                                )}

                                <button className="p-2 hover:bg-gray-100 rounded-full transition-colors">
                                    <MoreVertical className="w-5 h-5 text-gray-400" />
                                </button>
                            </div>
                        </div>

                        {/* Área de Mensagens */}
                        <div ref={scrollRef} className="flex-1 overflow-y-auto p-6 space-y-4 bg-gray-50/30">
                            {isLoading ? (
                                <div className="flex items-center justify-center h-full text-gray-400 text-sm">Carregando histórico...</div>
                            ) : (
                                <>
                                    {messages.map((m) => (
                                        <div
                                            key={m.id}
                                            className={cn(
                                                "flex flex-col",
                                                m.sender === 'consultant' ? "items-end" : "items-start"
                                            )}
                                        >
                                            <div className={cn(
                                                "p-2 mb-1 text-[10px] font-bold uppercase tracking-tight",
                                                m.sender === 'consultant' ? "text-emerald-600" :
                                                    m.sender === 'bot' ? "text-blue-600" : "text-gray-400"
                                            )}>
                                                {m.sender}
                                            </div>
                                            <div className={cn(
                                                "max-w-[70%] p-3 rounded-2xl text-sm shadow-sm",
                                                m.sender === 'consultant'
                                                    ? "bg-emerald-600 text-white rounded-tr-none"
                                                    : m.sender === 'bot'
                                                        ? "bg-blue-600 text-white rounded-tl-none opacity-90"
                                                        : "bg-white text-gray-800 border border-gray-100 rounded-tl-none"
                                            )}>
                                                {/* Render media if present */}
                                                {m.media_type === 'image' && m.media_url && (
                                                    <img
                                                        src={resolveMediaUrl(m.media_url)}
                                                        alt="Imagem enviada"
                                                        className="max-w-full rounded-lg mb-2 cursor-pointer hover:opacity-90 transition-opacity"
                                                        onClick={() => window.open(resolveMediaUrl(m.media_url!), '_blank')}
                                                    />
                                                )}
                                                {m.media_type === 'document' && m.media_url && (
                                                    <a
                                                        href={resolveMediaUrl(m.media_url)}
                                                        target="_blank"
                                                        rel="noopener noreferrer"
                                                        className="flex items-center gap-2 p-2 bg-black/10 rounded-lg mb-2 hover:bg-black/20 transition-colors"
                                                    >
                                                        📄 <span className="underline">Baixar documento</span>
                                                    </a>
                                                )}
                                                {m.media_type === 'audio' && m.media_url && (
                                                    <audio
                                                        controls
                                                        src={resolveMediaUrl(m.media_url)}
                                                        className="max-w-full mb-2"
                                                    />
                                                )}
                                                {m.media_type === 'video' && m.media_url && (
                                                    <video
                                                        controls
                                                        src={resolveMediaUrl(m.media_url)}
                                                        className="max-w-full rounded-lg mb-2"
                                                    />
                                                )}
                                                {/* Text content */}
                                                {m.content}
                                                <div className={cn(
                                                    "text-[10px] mt-1 flex items-center justify-end gap-1 opacity-70",
                                                    (m.sender === 'consultant' || m.sender === 'bot') ? "text-white" : "text-gray-400"
                                                )}>
                                                    {new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                                    {m.sender === 'consultant' && <CheckCheck className="w-3 h-3" />}
                                                </div>
                                            </div>
                                        </div>
                                    ))}
                                    {messages.length === 0 && (
                                        <div className="flex flex-col items-center justify-center h-full opacity-30 italic text-gray-400 text-sm">
                                            Nenhuma mensagem encontrada.
                                        </div>
                                    )}
                                </>
                            )}
                        </div>

                        {/* Input Area */}
                        <div className="p-4 bg-white border-t border-gray-100 border-b">
                            <div className="flex items-end gap-3 max-w-4xl mx-auto">
                                {/* Hidden file input */}
                                <input
                                    type="file"
                                    ref={fileInputRef}
                                    onChange={handleFileUpload}
                                    accept="image/*,.pdf,.doc,.docx"
                                    multiple
                                    className="hidden"
                                />

                                {/* Attach button */}
                                <button
                                    onClick={() => fileInputRef.current?.click()}
                                    disabled={selectedAtendimento.status === 'bot'}
                                    className="w-12 h-12 bg-gray-100 text-gray-600 rounded-2xl flex items-center justify-center hover:bg-gray-200 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                                    title="Anexar arquivo"
                                >
                                    <Paperclip className="w-5 h-5" />
                                </button>

                                <div className="flex-1 bg-gray-100 rounded-2xl px-4 py-3 flex items-end">
                                    <textarea
                                        disabled={selectedAtendimento.status === 'bot'}
                                        value={inputText}
                                        onChange={(e) => setInputText(e.target.value)}
                                        onKeyDown={(e) => {
                                            if (e.key === 'Enter' && !e.shiftKey) {
                                                e.preventDefault();
                                                sendMessage();
                                            }
                                        }}
                                        placeholder={selectedAtendimento.status === 'bot' ? "O Bot está no comando..." : "Digite sua mensagem..."}
                                        className="flex-1 bg-transparent border-none focus:ring-0 text-sm resize-none max-h-32 text-gray-800 disabled:opacity-50"
                                        rows={1}
                                    />
                                </div>
                                <button
                                    onClick={sendMessage}
                                    disabled={!inputText.trim() || selectedAtendimento.status === 'bot'}
                                    className="w-12 h-12 bg-emerald-500 text-white rounded-2xl flex items-center justify-center hover:bg-emerald-600 transition-all shadow-xl shadow-emerald-500/20 disabled:bg-gray-200 disabled:shadow-none"
                                >
                                    <Send className="w-5 h-5 ml-1" />
                                </button>
                            </div>
                        </div>
                    </div>
                ) : (
                    <div className="flex-1 flex flex-col items-center justify-center bg-gray-50/50">
                        <div className="w-20 h-20 bg-gray-200 rounded-full flex items-center justify-center mb-4">
                            <MessageSquare className="w-10 h-10 text-gray-400" />
                        </div>
                        <h3 className="text-gray-900 font-bold text-lg">Selecione uma conversa</h3>
                        <p className="text-gray-500 text-sm">Escolha um cliente ao lado para começar o atendimento</p>
                    </div>
                )}
            </div>

            {/* Modal de Confirmação */}
            <Modal
                isOpen={showConfirmModal}
                onClose={() => setShowConfirmModal(false)}
                onConfirm={resolverAtendimento}
                title="Finalizar Atendimento?"
                message="O cliente receberá uma mensagem de encerramento e a conversa será marcada como resolvida."
                type="confirm"
                confirmText="Sim, Finalizar"
                cancelText="Cancelar"
            />

            {/* Modal de Sucesso */}
            <Modal
                isOpen={showSuccessModal}
                onClose={() => setShowSuccessModal(false)}
                title="Atendimento Finalizado!"
                message="O cliente foi notificado com uma mensagem de encerramento."
                type="success"
            />
        </>
    );
}
