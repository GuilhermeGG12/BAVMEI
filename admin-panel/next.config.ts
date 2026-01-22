import type { NextConfig } from "next";

const coreServiceUrl = process.env.CORE_SERVICE_URL || 'http://127.0.0.1:8000';

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      {
        // Não faz proxy das rotas de autenticação - são tratadas pelo NextAuth
        source: '/api/auth/:path*',
        destination: '/api/auth/:path*', // Mantém local
      },
      {
        source: '/api/:path*',
        destination: `${coreServiceUrl}/api/:path*` // Proxy para Core Service
      }
    ]
  }
};

export default nextConfig;
