'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { Search, Filter, MoreVertical, Send, CheckCheck, MessageSquare, Clock, ShieldCheck } from 'lucide-react';
import { cn } from '@/lib/utils';
import { io, Socket } from 'socket.io-client';

interface Message {
    id: string;
    sender: 'bot' | 'user' | 'consultant';
    content: string;
    created_at: string;
}

interface Atendimento {
    id: string;
    phone: string;
    razao_social?: string;
    status: 'bot' | 'waiting' | 'human' | 'resolved';
    created_at: string;
    unread?: number;
}

export default function ChatPage() {
    const [atendimentos, setAtendimentos] = useState<Atendimento[]>([]);
    const [selectedAtendimento, setSelectedAtendimento] = useState<Atendimento | null>(null);
    const [messages, setMessages] = useState<Message[]>([]);
    const [inputText, setInputText] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const scrollRef = useRef<HTMLDivElement>(null);
    const socketRef = useRef<Socket | null>(null);

    // 1. Conectar Socket.IO
    useEffect(() => {
        // Conecta no WhatsApp Service (porta 3006)
        const socket = io('http://localhost:3006');
        socketRef.current = socket;

        socket.on('new_message', (data: any) => {
            console.log('socket[new_message]:', data);

            // Verifica se a conversa já existe na lista
            setAtendimentos(prev => {
                const exists = prev.some(at => at.phone === data.phone);

                if (!exists) {
                    // Nova conversa: refetch da lista para obter dados completos
                    fetchAtendimentos();
                    return prev;
                }

                // Atualiza conversa existente
                return prev.map(at => {
                    if (at.phone === data.phone) {
                        return { ...at, lastMsg: data.content, unread: (at.unread || 0) + 1 };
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

    // 2. Buscar Atendimentos
    const fetchAtendimentos = async () => {
        try {
            const res = await fetch('/api/atendimentos');
            const data = await res.json();
            setAtendimentos(data);
        } catch (err) {
            console.error('Erro ao buscar atendimentos:', err);
        }
    };

    useEffect(() => {
        fetchAtendimentos();
    }, []);

    // 3. Buscar Mensagens ao selecionar
    useEffect(() => {
        if (!selectedAtendimento) return;

        const fetchMessages = async () => {
            setIsLoading(true);
            try {
                const res = await fetch(`/api/atendimentos/${selectedAtendimento.id}/mensagens`);
                const data = await res.json();
                setMessages(data);
            } catch (err) {
                console.error('Erro ao buscar mensagens:', err);
            } finally {
                setIsLoading(false);
            }
        };

        fetchMessages();
    }, [selectedAtendimento]);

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
                    consultor_id: 'admin-1' // Mock por enquanto
                })
            });
            // O Socket.IO 'message_sent' vai atualizar o chat para nós e outros
        } catch (err) {
            console.error('Erro ao enviar mensagem:', err);
        }
    };

    const assumirAtendimento = async () => {
        if (!selectedAtendimento) return;
        try {
            await fetch(`/api/atendimentos/${selectedAtendimento.id}/assumir?consultor_id=admin-1`, {
                method: 'POST'
            });
            setSelectedAtendimento({ ...selectedAtendimento, status: 'human' });
            fetchAtendimentos();
        } catch (err) {
            console.error('Erro ao assumir:', err);
        }
    };

    return (
        <div className="flex h-full overflow-hidden bg-white">
            {/* Lista de Atendimentos */}
            <div className="w-80 flex-shrink-0 border-r border-gray-200 flex flex-col bg-gray-50/50">
                <div className="p-4 bg-white border-b border-gray-200">
                    <div className="flex items-center justify-between mb-4">
                        <h2 className="text-xl font-bold text-gray-900">Mensagens</h2>
                        <button onClick={fetchAtendimentos} className="p-2 hover:bg-gray-100 rounded-full">
                            <Filter className="w-5 h-5 text-gray-500" />
                        </button>
                    </div>
                    <div className="relative">
                        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                        <input
                            type="text"
                            placeholder="Buscar conversa..."
                            className="w-full pl-10 pr-4 py-2 bg-gray-100 border-none rounded-lg text-sm focus:ring-2 focus:ring-emerald-500/20 transition-all"
                        />
                    </div>
                </div>

                <div className="flex-1 overflow-y-auto">
                    {atendimentos.map((at) => (
                        <div
                            key={at.id}
                            onClick={() => setSelectedAtendimento(at)}
                            className={cn(
                                "p-4 flex gap-3 cursor-pointer hover:bg-white transition-colors border-b border-gray-100",
                                selectedAtendimento?.id === at.id && "bg-white border-l-4 border-l-emerald-500 shadow-sm"
                            )}
                        >
                            <div className={cn(
                                "w-12 h-12 rounded-full flex-shrink-0 flex items-center justify-center font-bold",
                                at.status === 'bot' ? "bg-blue-100 text-blue-700" :
                                    at.status === 'waiting' ? "bg-amber-100 text-amber-700 animate-pulse" :
                                        "bg-emerald-100 text-emerald-700"
                            )}>
                                {at.razao_social ? at.razao_social.substring(0, 1) : at.phone.substring(at.phone.length - 2)}
                            </div>
                            <div className="flex-1 min-w-0">
                                <div className="flex justify-between items-start mb-1">
                                    <h3 className="font-semibold text-gray-900 truncate">
                                        {at.razao_social || at.phone}
                                    </h3>
                                    <span className="text-[10px] text-gray-400 whitespace-nowrap">
                                        {new Date(at.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                    </span>
                                </div>
                                <div className="flex justify-between items-center">
                                    <div className="flex items-center gap-1 min-w-0">
                                        {at.status === 'bot' && <ShieldCheck className="w-3 h-3 text-blue-500" />}
                                        {at.status === 'waiting' && <Clock className="w-3 h-3 text-amber-500" />}
                                        <p className="text-xs text-gray-500 truncate">{at.status.toUpperCase()}</p>
                                    </div>
                                    {at.unread ? (
                                        <span className="bg-emerald-500 text-white text-[10px] px-1.5 py-0.5 rounded-full min-w-[18px] text-center font-bold">
                                            {at.unread}
                                        </span>
                                    ) : null}
                                </div>
                            </div>
                        </div>
                    ))}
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
                        <div className="flex items-center gap-2">
                            {selectedAtendimento.status === 'waiting' && (
                                <button
                                    onClick={assumirAtendimento}
                                    className="px-4 py-2 bg-amber-500 text-white text-xs font-bold rounded-lg hover:bg-amber-600 transition-all shadow-lg shadow-amber-500/20"
                                >
                                    🚀 Assumir Conversa
                                </button>
                            )}
                            <button className="p-2 hover:bg-gray-100 rounded-full">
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
    );
}
