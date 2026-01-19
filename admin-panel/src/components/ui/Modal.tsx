'use client';

import { useEffect, useRef } from 'react';
import { X, CheckCircle, AlertTriangle } from 'lucide-react';
import { cn } from '@/lib/utils';

interface ModalProps {
    isOpen: boolean;
    onClose: () => void;
    onConfirm?: () => void;
    title: string;
    message: string;
    type?: 'confirm' | 'success' | 'warning';
    confirmText?: string;
    cancelText?: string;
}

export function Modal({
    isOpen,
    onClose,
    onConfirm,
    title,
    message,
    type = 'confirm',
    confirmText = 'Confirmar',
    cancelText = 'Cancelar'
}: ModalProps) {
    const modalRef = useRef<HTMLDivElement>(null);

    // Close on escape key
    useEffect(() => {
        const handleEscape = (e: KeyboardEvent) => {
            if (e.key === 'Escape') onClose();
        };

        if (isOpen) {
            document.addEventListener('keydown', handleEscape);
            document.body.style.overflow = 'hidden';
        }

        return () => {
            document.removeEventListener('keydown', handleEscape);
            document.body.style.overflow = 'unset';
        };
    }, [isOpen, onClose]);

    if (!isOpen) return null;

    const iconConfig = {
        confirm: { icon: AlertTriangle, color: 'text-amber-500', bg: 'bg-amber-50' },
        success: { icon: CheckCircle, color: 'text-emerald-500', bg: 'bg-emerald-50' },
        warning: { icon: AlertTriangle, color: 'text-red-500', bg: 'bg-red-50' }
    };

    const { icon: Icon, color, bg } = iconConfig[type];

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center">
            {/* Backdrop */}
            <div
                className="absolute inset-0 bg-black/50 backdrop-blur-sm animate-in fade-in duration-200"
                onClick={onClose}
            />

            {/* Modal */}
            <div
                ref={modalRef}
                className="relative bg-white rounded-2xl shadow-2xl w-full max-w-md mx-4 animate-in zoom-in-95 duration-200"
            >
                {/* Close button */}
                <button
                    onClick={onClose}
                    className="absolute top-4 right-4 p-1 rounded-full hover:bg-gray-100 transition-colors"
                >
                    <X className="w-5 h-5 text-gray-400" />
                </button>

                <div className="p-6">
                    {/* Icon */}
                    <div className={cn("w-12 h-12 rounded-full flex items-center justify-center mx-auto mb-4", bg)}>
                        <Icon className={cn("w-6 h-6", color)} />
                    </div>

                    {/* Title */}
                    <h3 className="text-xl font-bold text-gray-900 text-center mb-2">
                        {title}
                    </h3>

                    {/* Message */}
                    <p className="text-gray-600 text-center mb-6 whitespace-pre-line">
                        {message}
                    </p>

                    {/* Buttons */}
                    <div className="flex gap-3">
                        {type === 'confirm' && (
                            <button
                                onClick={onClose}
                                className="flex-1 px-4 py-3 rounded-xl border border-gray-200 text-gray-700 font-semibold hover:bg-gray-50 transition-all cursor-pointer"
                            >
                                {cancelText}
                            </button>
                        )}
                        <button
                            onClick={() => {
                                if (onConfirm) onConfirm();
                                onClose();
                            }}
                            className={cn(
                                "flex-1 px-4 py-3 rounded-xl font-semibold transition-all cursor-pointer",
                                type === 'confirm' && "bg-emerald-500 text-white hover:bg-emerald-600",
                                type === 'success' && "bg-emerald-500 text-white hover:bg-emerald-600",
                                type === 'warning' && "bg-red-500 text-white hover:bg-red-600"
                            )}
                        >
                            {type === 'success' ? 'Entendi' : confirmText}
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
}
