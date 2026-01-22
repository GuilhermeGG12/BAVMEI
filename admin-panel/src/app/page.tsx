'use client';

import { useState, useEffect, useRef } from 'react';
import { useSession } from 'next-auth/react';
import { Card } from "@/components/ui/Card";
import {
  Users,
  DollarSign,
  MessageSquare,
  Clock,
  Loader2,
  ExternalLink,
  TrendingUp,
  CheckCircle,
  UserCheck,
  Trophy
} from "lucide-react";
import Link from 'next/link';
import { io, Socket } from 'socket.io-client';
import { cn } from '@/lib/utils';

interface Metrics {
  total_hoje: number;
  total_semana: number;
  total_mes: number;
  aguardando: number;
  em_atendimento: number;
  resolvidos_hoje: number;
  novos_clientes: number;
  faturamento_formatado: string;
  faturamento_mes_formatado: string;
}

interface ConsultorMetrics {
  atendimentos_hoje: number;
  atendimentos_semana: number;
  atendimentos_mes: number;
  em_atendimento: number;
  resolvidos_hoje: number;
}

interface ConsultorRanking {
  id: string;
  nome: string;
  email: string;
  total_atendimentos: number;
  resolvidos: number;
}

interface AtendimentoRecente {
  id: string;
  phone: string;
  razao_social?: string;
  status: string;
  created_at: string;
  ultima_mensagem?: string;
}

export default function Home() {
  const { data: session } = useSession();
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [myMetrics, setMyMetrics] = useState<ConsultorMetrics | null>(null);
  const [ranking, setRanking] = useState<ConsultorRanking[]>([]);
  const [recentes, setRecentes] = useState<AtendimentoRecente[]>([]);
  const [loading, setLoading] = useState(true);
  const [novosAtendimentos, setNovosAtendimentos] = useState<Set<string>>(new Set());
  const socketRef = useRef<Socket | null>(null);

  const isAdmin = session?.user?.role === 'admin';
  const currentUserId = session?.user?.id;

  const fetchData = async () => {
    try {
      const [metricsRes, recentesRes] = await Promise.all([
        fetch('/api/metrics/today'),
        fetch('/api/atendimentos/recent?limit=5')
      ]);

      const metricsData = await metricsRes.json();
      const recentesData = await recentesRes.json();

      setMetrics(metricsData);
      setRecentes(recentesData);

      // Buscar métricas pessoais se for consultor
      if (currentUserId) {
        const myRes = await fetch(`/api/metrics/consultor/${currentUserId}`);
        const myData = await myRes.json();
        setMyMetrics(myData);
      }

      // Buscar ranking se for admin
      if (isAdmin) {
        const rankingRes = await fetch('/api/metrics/ranking');
        const rankingData = await rankingRes.json();
        setRanking(rankingData);
      }
    } catch (err) {
      console.error('Erro ao buscar dados:', err);
    } finally {
      setLoading(false);
    }
  };

  const playNotificationSound = () => {
    try {
      const audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
      const oscillator = audioContext.createOscillator();
      const gainNode = audioContext.createGain();

      oscillator.connect(gainNode);
      gainNode.connect(audioContext.destination);

      oscillator.frequency.value = 800;
      oscillator.type = 'sine';

      gainNode.gain.setValueAtTime(0.3, audioContext.currentTime);
      gainNode.gain.exponentialRampToValueAtTime(0.01, audioContext.currentTime + 0.3);

      oscillator.start(audioContext.currentTime);
      oscillator.stop(audioContext.currentTime + 0.3);
    } catch (err) {
      console.log('Não foi possível tocar som:', err);
    }
  };

  useEffect(() => {
    if (session) {
      fetchData();
    }

    let titleTimeoutId: NodeJS.Timeout | null = null;

    const socketUrl = typeof window !== 'undefined'
      ? (window.location.hostname === 'localhost' ? 'http://localhost:3006' : `${window.location.protocol}//${window.location.hostname}:3006`)
      : 'http://localhost:3006';

    const socket = io(socketUrl);
    socketRef.current = socket;

    socket.on('new_message', (data: any) => {
      fetchData();

      if (data.sender === 'cliente' || data.is_new_conversation) {
        playNotificationSound();

        if (data.atendimento_id) {
          setNovosAtendimentos(prev => new Set(prev).add(data.atendimento_id));
        }

        document.title = `🔔 Novo atendimento - Balcão MEI`;

        if (titleTimeoutId) {
          clearTimeout(titleTimeoutId);
        }

        titleTimeoutId = setTimeout(() => {
          document.title = 'Dashboard - Balcão MEI';
        }, 5000);
      }
    });

    const interval = setInterval(fetchData, 30000);

    return () => {
      socket.disconnect();
      clearInterval(interval);
      if (titleTimeoutId) {
        clearTimeout(titleTimeoutId);
      }
    };
  }, [session, currentUserId, isAdmin]);

  const clearNotification = (atendimentoId: string) => {
    setNovosAtendimentos(prev => {
      const newSet = new Set(prev);
      newSet.delete(atendimentoId);
      return newSet;
    });
  };

  const statusBadge = (status: string) => {
    const colors = {
      'bot': 'bg-blue-100 text-blue-800',
      'waiting': 'bg-amber-100 text-amber-800',
      'human': 'bg-emerald-100 text-emerald-800',
      'resolved': 'bg-gray-100 text-gray-600'
    };
    return colors[status as keyof typeof colors] || 'bg-gray-100 text-gray-600';
  };

  const statusLabel = (status: string) => {
    const labels = {
      'bot': 'Bot',
      'waiting': 'Aguardando',
      'human': 'Em atendimento',
      'resolved': 'Resolvido'
    };
    return labels[status as keyof typeof labels] || status;
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <Loader2 className="w-8 h-8 text-emerald-500 animate-spin" />
      </div>
    );
  }

  return (
    <div className="p-8 space-y-8">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-gray-500">
            {isAdmin ? 'Visão geral do sistema' : `Olá, ${session?.user?.name}`}
          </p>
        </div>
        <div className="text-sm text-gray-400">
          {new Date().toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })}
        </div>
      </div>

      {/* Métricas Gerais (Admin) ou Pessoais (Consultor) */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        {isAdmin ? (
          <>
            <Card
              title="Atendimentos Hoje"
              value={metrics?.total_hoje.toString() || "0"}
              icon={MessageSquare}
              color="text-blue-600 bg-blue-50"
            />
            <Card
              title="Aguardando"
              value={metrics?.aguardando.toString() || "0"}
              icon={Clock}
              color="text-amber-600 bg-amber-50"
            />
            <Card
              title="Resolvidos Hoje"
              value={metrics?.resolvidos_hoje.toString() || "0"}
              icon={CheckCircle}
              color="text-emerald-600 bg-emerald-50"
            />
            <Card
              title="Faturamento Mês"
              value={metrics?.faturamento_mes_formatado || "R$ 0,00"}
              icon={DollarSign}
              color="text-purple-600 bg-purple-50"
            />
          </>
        ) : (
          <>
            <Card
              title="Meus Atendimentos Hoje"
              value={myMetrics?.atendimentos_hoje.toString() || "0"}
              icon={UserCheck}
              color="text-blue-600 bg-blue-50"
            />
            <Card
              title="Em Atendimento"
              value={myMetrics?.em_atendimento.toString() || "0"}
              icon={MessageSquare}
              color="text-amber-600 bg-amber-50"
            />
            <Card
              title="Resolvidos Hoje"
              value={myMetrics?.resolvidos_hoje.toString() || "0"}
              icon={CheckCircle}
              color="text-emerald-600 bg-emerald-50"
            />
            <Card
              title="Este Mês"
              value={myMetrics?.atendimentos_mes.toString() || "0"}
              icon={TrendingUp}
              color="text-purple-600 bg-purple-50"
            />
          </>
        )}
      </div>

      {/* Ranking de Consultores (Admin only) */}
      {isAdmin && ranking.length > 0 && (
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
          <div className="p-6 border-b border-gray-100 flex items-center gap-2">
            <Trophy className="w-5 h-5 text-amber-500" />
            <h2 className="text-lg font-semibold text-gray-900">Ranking de Consultores (30 dias)</h2>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-gray-50 text-gray-500 font-medium">
                <tr>
                  <th className="px-6 py-4">#</th>
                  <th className="px-6 py-4">Consultor</th>
                  <th className="px-6 py-4">Atendimentos</th>
                  <th className="px-6 py-4">Resolvidos</th>
                  <th className="px-6 py-4">Taxa</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {ranking.map((consultor, index) => (
                  <tr key={consultor.id} className="hover:bg-gray-50/50">
                    <td className="px-6 py-4">
                      <span className={cn(
                        "w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold",
                        index === 0 ? "bg-amber-100 text-amber-700" :
                          index === 1 ? "bg-gray-200 text-gray-700" :
                            index === 2 ? "bg-orange-100 text-orange-700" :
                              "bg-gray-100 text-gray-500"
                      )}>
                        {index + 1}
                      </span>
                    </td>
                    <td className="px-6 py-4 font-medium text-gray-900">{consultor.nome}</td>
                    <td className="px-6 py-4">{consultor.total_atendimentos}</td>
                    <td className="px-6 py-4">{consultor.resolvidos}</td>
                    <td className="px-6 py-4">
                      <span className="text-emerald-600 font-medium">
                        {consultor.total_atendimentos > 0
                          ? Math.round((consultor.resolvidos / consultor.total_atendimentos) * 100)
                          : 0}%
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Atendimentos Recentes */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        <div className="p-6 border-b border-gray-100">
          <h2 className="text-lg font-semibold text-gray-900">Atendimentos Recentes</h2>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-gray-50 text-gray-500 font-medium">
              <tr>
                <th className="px-6 py-4">Cliente</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Última Msg</th>
                <th className="px-6 py-4">Ação</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {recentes.length > 0 ? (
                recentes.map((at) => {
                  const hasNewActivity = novosAtendimentos.has(at.id);

                  return (
                    <tr
                      key={at.id}
                      className={cn(
                        "hover:bg-gray-50/50 transition-all",
                        hasNewActivity && "bg-amber-50/30 animate-pulse"
                      )}
                    >
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-600 font-bold text-xs relative">
                            {at.razao_social ? at.razao_social.substring(0, 1) : at.phone.substring(at.phone.length - 2)}
                            {hasNewActivity && (
                              <>
                                <span className="absolute -top-1 -right-1 w-3 h-3 bg-red-500 rounded-full border-2 border-white animate-ping"></span>
                                <span className="absolute -top-1 -right-1 w-3 h-3 bg-red-500 rounded-full border-2 border-white"></span>
                              </>
                            )}
                          </div>
                          <div className="flex-1">
                            <div className="flex items-center gap-2">
                              <div className="font-medium text-gray-900">{at.razao_social || 'Cliente'}</div>
                              {hasNewActivity && (
                                <span className="bg-red-500 text-white text-[10px] px-2 py-0.5 rounded-full font-bold animate-pulse">
                                  NOVO
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-gray-400">{at.phone}</div>
                          </div>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${statusBadge(at.status)}`}>
                          {statusLabel(at.status)}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-gray-500 max-w-xs truncate">
                        {at.ultima_mensagem || 'Sem mensagens'}
                      </td>
                      <td className="px-6 py-4">
                        <Link
                          href={`/chat?atendimento_id=${at.id}`}
                          onClick={() => clearNotification(at.id)}
                          className="text-emerald-600 hover:text-emerald-700 font-medium flex items-center gap-1"
                        >
                          Ver Conversa
                          <ExternalLink className="w-3 h-3" />
                        </Link>
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan={4} className="px-6 py-8 text-center text-gray-400 text-sm">
                    Nenhum atendimento recente encontrado
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
