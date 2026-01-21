'use client'

import { SessionProvider, useSession } from 'next-auth/react'
import { usePathname } from 'next/navigation'
import { Sidebar } from './Sidebar'

function LayoutContent({ children }: { children: React.ReactNode }) {
    const pathname = usePathname()
    const { status } = useSession()

    // Páginas onde não mostra sidebar
    const noSidebarRoutes = ['/login']
    const showSidebar = !noSidebarRoutes.includes(pathname) && status === 'authenticated'

    if (status === 'loading') {
        return (
            <div className="flex items-center justify-center w-full h-screen">
                <div className="animate-spin rounded-full h-8 w-8 border-2 border-amber-500 border-t-transparent" />
            </div>
        )
    }

    return (
        <>
            {showSidebar && <Sidebar />}
            <main className={showSidebar ? "flex-1 overflow-auto relative w-full h-full" : "w-full h-full"}>
                {children}
            </main>
        </>
    )
}

export default function ClientLayout({ children }: { children: React.ReactNode }) {
    return (
        <SessionProvider>
            <LayoutContent>{children}</LayoutContent>
        </SessionProvider>
    )
}
