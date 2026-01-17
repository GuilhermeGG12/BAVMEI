import type { Metadata } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';
import { Sidebar } from '@/components/layout/Sidebar';

const inter = Inter({ subsets: ['latin'] });

export const metadata: Metadata = {
  title: 'Balcão MEI - Admin',
  description: 'Painel de Controle para Consultores',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="pt-BR">
      <body className={`${inter.className} flex h-screen bg-[#f3f4f6] overflow-hidden`} suppressHydrationWarning={true}>
        <Sidebar />
        <main className="flex-1 overflow-auto relative w-full h-full">
          {children}
        </main>
      </body>
    </html>
  );
}
