import type { NextConfig } from "next";

const coreServiceUrl = process.env.CORE_SERVICE_URL || 'http://127.0.0.1:8000';

// Security headers para proteção OWASP
const securityHeaders = [
  {
    key: 'X-Frame-Options',
    value: 'SAMEORIGIN'
  },
  {
    key: 'X-Content-Type-Options',
    value: 'nosniff'
  },
  {
    key: 'X-XSS-Protection',
    value: '1; mode=block'
  },
  {
    key: 'Referrer-Policy',
    value: 'strict-origin-when-cross-origin'
  },
  {
    key: 'Permissions-Policy',
    value: 'camera=(), microphone=(), geolocation=()'
  },
  // HSTS - só ativar em produção com HTTPS
  ...(process.env.NODE_ENV === 'production' ? [{
    key: 'Strict-Transport-Security',
    value: 'max-age=31536000; includeSubDomains'
  }] : []),
  // CSP básico - ajustar conforme necessário
  {
    key: 'Content-Security-Policy',
    value: [
      "default-src 'self'",
      "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
      "style-src 'self' 'unsafe-inline'",
      "img-src 'self' data: blob: http://localhost:* https:",
      "font-src 'self' data:",
      // Em produção, Socket.IO usa wss:// no mesmo domínio via Nginx proxy
      // Em dev, usa http://localhost:3006 e ws://localhost:3006
      "connect-src 'self' http://localhost:* ws://localhost:* https: wss:",
      "frame-ancestors 'self'"
    ].join('; ')
  }
];

const nextConfig: NextConfig = {
  output: "standalone",
  async headers() {
    return [
      {
        // Aplica headers em todas as rotas
        source: '/(.*)',
        headers: securityHeaders,
      },
    ];
  },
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

