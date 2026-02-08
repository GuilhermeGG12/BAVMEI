'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import { useEffect, useState, useRef } from 'react';
import { io, Socket } from 'socket.io-client';
import { signOut, useSession } from 'next-auth/react';
import {
    LayoutDashboard,
    MessageSquare,
    Users,
    Settings,
    LogOut,
    ScanQrCode,
    User,
    History,
    Shield
} from 'lucide-react';
import { config } from '@/lib/config';

// Menu principal
const mainMenuItems = [
    { href: '/', icon: LayoutDashboard, label: 'Dashboard' },
    { href: '/whatsapp', icon: ScanQrCode, label: 'WhatsApp', adminOnly: true },
    { href: '/chat', icon: MessageSquare, label: 'Atendimentos', hasNotification: true },
    { href: '/usuarios', icon: Users, label: 'Usuários', adminOnly: true },
    { href: '/historico', icon: History, label: 'Histórico', adminOnly: true },
];

// Menu secundário (separado no final)
const bottomMenuItems = [
    { href: '/lgpd', icon: Shield, label: 'LGPD', adminOnly: true },
    { href: '/config', icon: Settings, label: 'Configurações' },
];

export function Sidebar() {
    const pathname = usePathname();
    const { data: session } = useSession();
    const [aguardando, setAguardando] = useState(0);
    const socketRef = useRef<Socket | null>(null);

    const isAdmin = session?.user?.role === 'admin';

    useEffect(() => {
        // Buscar contador inicial e quando mudar de página
        const fetchMetrics = () => {
            fetch('/api/metrics/today')
                .then(res => res.json())
                .then(data => setAguardando(data.total_unread))
                .catch(err => console.error('Erro ao buscar métricas:', err));
        };

        fetchMetrics();

        // Socket.IO para atualizar contador em tempo real
        const socketUrl = config.getSocketUrl();

        const socket = io(socketUrl);
        socketRef.current = socket;

        socket.on('new_message', fetchMetrics);

        return () => {
            socket.disconnect();
        };
    }, [pathname]); // Re-busca quando mudar de página

    const handleLogout = async () => {
        await signOut({ callbackUrl: '/login' });
    };

    // Filtra menu items baseado no role
    const visibleMainItems = mainMenuItems.filter(item =>
        !item.adminOnly || isAdmin
    );

    const visibleBottomItems = bottomMenuItems.filter(item =>
        !item.adminOnly || isAdmin
    );

    const renderMenuItem = (item: typeof mainMenuItems[0]) => {
        const isActive = pathname === item.href;
        // Esconde badge se já está na página de atendimentos (redundante)
        const showBadge = item.hasNotification && aguardando > 0 && pathname !== '/chat';

        return (
            <Link
                key={item.href}
                href={item.href}
                className={cn(
                    "flex items-center gap-3 px-4 py-3 rounded-lg transition-all text-sm font-medium relative",
                    isActive
                        ? "bg-emerald-500/10 text-emerald-500 border border-emerald-500/20"
                        : "hover:bg-white/5 hover:text-white"
                )}
            >
                <item.icon className="w-5 h-5" />
                {item.label}
                {showBadge && (
                    <span className="ml-auto bg-amber-500 text-white text-xs font-bold px-2 py-0.5 rounded-full animate-pulse">
                        {aguardando}
                    </span>
                )}
            </Link>
        );
    };

    return (
        <aside className="w-64 bg-[#1a1a1a] text-gray-300 flex flex-col h-screen border-r border-[#333]">
            <div className="p-6 border-b border-[#333]">
                <h1 className="text-xl font-bold text-white flex items-center gap-2">
                    <ScanQrCode className="w-6 h-6 text-emerald-500" />
                    Balcão MEI
                </h1>
                <p className="text-xs text-gray-500 mt-1">Painel do Consultor</p>
            </div>

            {/* Menu Principal */}
            <nav className="flex-1 p-4 space-y-2">
                {visibleMainItems.map(renderMenuItem)}
            </nav>

            {/* Menu Secundário (LGPD, Config) - Separado */}
            <div className="p-4 border-t border-[#333] space-y-2">
                {visibleBottomItems.map(renderMenuItem)}
            </div>

            {/* User Info + Logout */}
            <div className="p-4 border-t border-[#333] space-y-3">
                {/* User Info */}
                {session?.user && (
                    <div className="flex items-center gap-3 px-4 py-2 text-sm text-gray-400">
                        <User className="w-4 h-4" />
                        <span className="truncate">{session.user.email}</span>
                    </div>
                )}

                {/* Logout Button */}
                <button
                    onClick={handleLogout}
                    className="flex items-center gap-3 px-4 py-3 w-full text-left text-sm text-red-400 hover:bg-red-500/10 hover:text-red-300 rounded-lg transition-all"
                >
                    <LogOut className="w-5 h-5" />
                    Sair
                </button>
            </div>
        </aside>
    );
}
