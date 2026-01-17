import { Card } from "@/components/ui/Card";
import { Users, DollarSign, MessageSquare, Clock } from "lucide-react";

export default function Home() {
  return (
    <div className="p-8 space-y-8">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-gray-500">Bem-vindo ao Balcão Virtual MEI</p>
        </div>
        <div className="text-sm text-gray-400">
          {new Date().toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <Card
          title="Atendimentos Hoje"
          value="12"
          icon={MessageSquare}
          color="text-blue-600 bg-blue-50"
        />
        <Card
          title="Aguardando Humano"
          value="3"
          icon={Clock}
          color="text-amber-600 bg-amber-50"
        />
        <Card
          title="Novos Clientes"
          value="5"
          icon={Users}
          color="text-emerald-600 bg-emerald-50"
        />
        <Card
          title="Faturamento (Dia)"
          value="R$ 150,00"
          icon={DollarSign}
          color="text-purple-600 bg-purple-50"
        />
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
        <div className="p-6 border-b border-gray-100">
          <h2 className="text-lg font-semibold text-gray-900">Atendimentos Recentes</h2>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-gray-50 text-gray-500 font-medium">
              <tr>
                <th className="px-6 py-4">Cliente</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Última Msg</th>
                <th className="px-6 py-4">Ação</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {[1, 2, 3].map((i) => (
                <tr key={i} className="hover:bg-gray-50/50">
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-600 font-bold text-xs">
                        JS
                      </div>
                      <div>
                        <div className="font-medium text-gray-900">João Silva</div>
                        <div className="text-xs text-gray-400">11 99999-9999</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
                      Bot
                    </span>
                  </td>
                  <td className="px-6 py-4 text-gray-500">
                    Gostaria de saber sobre DAS...
                  </td>
                  <td className="px-6 py-4">
                    <button className="text-emerald-600 hover:text-emerald-700 font-medium">
                      Ver Conversa
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
