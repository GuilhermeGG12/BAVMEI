import { auth } from "@/auth"
import { NextResponse } from "next/server"

export default auth((req) => {
    const { nextUrl } = req
    const isLoggedIn = !!req.auth

    // Rotas públicas
    const publicRoutes = ["/login"]
    const isPublicRoute = publicRoutes.includes(nextUrl.pathname)

    // Arquivos estáticos e API routes
    const isStaticFile = nextUrl.pathname.startsWith("/_next") ||
        nextUrl.pathname.startsWith("/api") ||
        nextUrl.pathname.includes(".")

    if (isStaticFile) {
        return NextResponse.next()
    }

    // Se não está logado e não é rota pública, redireciona para login
    if (!isLoggedIn && !isPublicRoute) {
        return NextResponse.redirect(new URL("/login", nextUrl))
    }

    // Role Validation: Bloquear consultores de acessar /usuarios
    const isAdminOnlyRoute = nextUrl.pathname.startsWith('/usuarios')
    if (isLoggedIn && isAdminOnlyRoute) {
        const role = req.auth?.user?.role
        if (role !== 'admin') {
            return NextResponse.redirect(new URL("/", nextUrl))
        }
    }

    // Se está logado e está na página de login, redireciona para home
    if (isLoggedIn && isPublicRoute) {
        return NextResponse.redirect(new URL("/", nextUrl))
    }

    return NextResponse.next()
})

export const config = {
    matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
}
