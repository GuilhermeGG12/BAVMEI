/**
 * Application configuration
 * URLs are derived from environment or window.location for production compatibility
 */

// Socket.IO URL - uses env var or derives from current location
export function getSocketUrl(): string {
    // Check for environment variable first
    if (typeof process !== 'undefined' && process.env.NEXT_PUBLIC_SOCKET_URL) {
        return process.env.NEXT_PUBLIC_SOCKET_URL;
    }

    // In browser, derive from current location for production
    if (typeof window !== 'undefined') {
        // Development: use localhost
        if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
            return 'http://localhost:3006';
        }

        // Production: use same host (Nginx handles proxying /socket.io)
        return window.location.origin;
    }

    // Fallback for SSR
    return 'http://localhost:3006';
}

// HTTP URL for WhatsApp service (media downloads/uploads)
export function getWhatsAppHttpUrl(): string {
    if (typeof process !== 'undefined' && process.env.NEXT_PUBLIC_WHATSAPP_URL) {
        return process.env.NEXT_PUBLIC_WHATSAPP_URL;
    }

    if (typeof window !== 'undefined') {
        // Development: use localhost
        if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
            return 'http://localhost:3006';
        }

        // Production: use same host (Nginx handles proxying /whatsapp)
        return `${window.location.origin}/whatsapp`;
    }

    return 'http://localhost:3006';
}

export const config = {
    getSocketUrl,
    getWhatsAppHttpUrl,
};
