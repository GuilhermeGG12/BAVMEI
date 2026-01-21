import NextAuth from "next-auth"
import Credentials from "next-auth/providers/credentials"

export const { handlers, signIn, signOut, auth } = NextAuth({
    providers: [
        Credentials({
            name: "credentials",
            credentials: {
                email: { label: "Email", type: "email" },
                password: { label: "Password", type: "password" }
            },
            async authorize(credentials) {
                const email = credentials?.email as string
                const password = credentials?.password as string

                if (!email || !password) {
                    return null
                }

                // Chama API do core-service para validar credenciais
                const coreServiceUrl = process.env.CORE_SERVICE_URL || 'http://localhost:8000'

                try {
                    const response = await fetch(`${coreServiceUrl}/api/admin/login`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ email, password }),
                    })

                    if (!response.ok) {
                        return null
                    }

                    const user = await response.json()

                    return {
                        id: user.id,
                        email: user.email,
                        name: user.nome
                    }
                } catch (error) {
                    console.error('Auth error:', error)
                    return null
                }
            }
        })
    ],
    pages: {
        signIn: "/login",
    },
    callbacks: {
        async jwt({ token, user }) {
            if (user) {
                token.id = user.id
            }
            return token
        },
        async session({ session, token }) {
            if (session.user && token.id) {
                session.user.id = token.id as string
            }
            return session
        }
    },
    trustHost: true,
})
