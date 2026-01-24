/**
 * Application configuration
 * URLs are derived from environment or window.location for production compatibility
 */

// Socket.IO URL
export function getSocketUrl(): string {
    // In browser, ALWAYS derive from current location to avoid hardcoded port issues
    if (typeof window !== 'undefined') {
        // Development: use localhost
        if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
            return 'http://localhost:3006';
        }

        // Production: use same host (Nginx handles proxying /socket.io)
        return window.location.origin;
    }

    // Server-side (SSR) or Build time
    if (typeof process !== 'undefined' && process.env.NEXT_PUBLIC_SOCKET_URL) {
        return process.env.NEXT_PUBLIC_SOCKET_URL;
    }

    return 'http://localhost:3006';
}

// HTTP URL for WhatsApp service (media downloads/uploads)
export function getWhatsAppHttpUrl(): string {
    // In browser, ALWAYS derive from current location
    if (typeof window !== 'undefined') {
        // Development: use localhost
        if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
            return 'http://localhost:3006';
        }

        // Production: use same host (Nginx handles proxying /whatsapp)
        return `${window.location.origin}/whatsapp`;
    }

    // Server-side (SSR) or Build time
    if (typeof process !== 'undefined' && process.env.NEXT_PUBLIC_WHATSAPP_URL) {
        return process.env.NEXT_PUBLIC_WHATSAPP_URL;
    }

    return 'http://localhost:3006';
}

export const config = {
    getSocketUrl,
    getWhatsAppHttpUrl,
};
