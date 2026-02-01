#!/usr/bin/env python3
"""
Smoke Tests - Balcão MEI / Meizuum
Valida que todos os serviços estão funcionando corretamente.

Uso:
    python scripts/smoke_tests.py                          # Local (default)
    python scripts/smoke_tests.py --base-url https://api.meizuum.com.br
    python scripts/smoke_tests.py --env production
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from typing import Optional
import httpx

# ============================================
# CONFIGURAÇÃO
# ============================================

ENVIRONMENTS = {
    "local": {
        "core": "http://localhost:8000",
        "whatsapp": "http://localhost:3006",
        "admin": "http://localhost:3000",
    },
    "production": {
        # TODO: Configurar com seu domínio real
        "core": "https://SEU-DOMINIO.com",  # Ex: https://api.seudominio.com
        "whatsapp": "https://SEU-DOMINIO.com/whatsapp",
        "admin": "https://SEU-DOMINIO.com",
    },
}

# ============================================
# TEST RESULTS
# ============================================

@dataclass
class TestResult:
    name: str
    passed: bool
    message: str
    details: Optional[str] = None


class TestRunner:
    def __init__(self, env: str = "local", base_url: Optional[str] = None):
        if base_url:
            self.core_url = base_url
            # Fix: Don't assume port-based routing for non-local URLs
            # For production, WhatsApp is typically at /whatsapp path or separate subdomain
            if "localhost" in base_url or "127.0.0.1" in base_url:
                self.whatsapp_url = base_url.replace(":8000", ":3006")
            else:
                # For production, assume /whatsapp path (can be overridden via env)
                self.whatsapp_url = base_url.rstrip("/") + "/whatsapp"
        else:
            urls = ENVIRONMENTS.get(env, ENVIRONMENTS["local"])
            self.core_url = urls["core"]
            self.whatsapp_url = urls["whatsapp"]
        
        self.results: list[TestResult] = []
        self.client = httpx.AsyncClient(timeout=10.0)

    async def close(self):
        await self.client.aclose()

    def add_result(self, name: str, passed: bool, message: str, details: str = None):
        self.results.append(TestResult(name, passed, message, details))
        icon = "✅" if passed else "❌"
        print(f"{icon} {name}: {message}")
        if details and not passed:
            print(f"   ↳ {details}")

    # ============================================
    # HEALTH CHECKS
    # ============================================

    async def test_core_health(self):
        """Testa health check do Core Service"""
        try:
            resp = await self.client.get(f"{self.core_url}/health")
            if resp.status_code == 200:
                data = resp.json()
                self.add_result(
                    "Core Health",
                    True,
                    f"OK - DB: {data.get('database', 'unknown')}, Redis: {data.get('redis', 'unknown')}"
                )
            else:
                self.add_result("Core Health", False, f"Status {resp.status_code}")
        except Exception as e:
            self.add_result("Core Health", False, "Não conseguiu conectar", str(e))

    async def test_whatsapp_health(self):
        """Testa health check do WhatsApp Service (opcional)"""
        try:
            resp = await self.client.get(f"{self.whatsapp_url}/health")
            if resp.status_code == 200:
                self.add_result("WhatsApp Health", True, "OK")
            else:
                # Warning: não falha o CI se WhatsApp não estiver rodando
                self.add_result("WhatsApp Health (opcional)", True, f"⚠️  Não disponível (Status {resp.status_code})")
        except Exception as e:
            # Warning: não falha o CI se WhatsApp não estiver rodando
            self.add_result("WhatsApp Health (opcional)", True, "⚠️  Não disponível (serviço não iniciado)")

    # ============================================
    # API ENDPOINTS
    # ============================================

    async def test_list_atendimentos(self):
        """Testa listagem de atendimentos"""
        try:
            resp = await self.client.get(f"{self.core_url}/api/atendimentos")
            if resp.status_code == 200:
                data = resp.json()
                count = len(data) if isinstance(data, list) else "?"
                self.add_result("GET /atendimentos", True, f"OK - {count} registros")
            else:
                self.add_result("GET /atendimentos", False, f"Status {resp.status_code}", resp.text[:200])
        except Exception as e:
            self.add_result("GET /atendimentos", False, "Erro", str(e))

    async def test_metrics(self):
        """Testa endpoint de métricas"""
        try:
            resp = await self.client.get(f"{self.core_url}/api/metrics/today")
            if resp.status_code == 200:
                data = resp.json()
                self.add_result(
                    "GET /metrics/today",
                    True,
                    f"OK - {data.get('total_atendimentos', 0)} atendimentos hoje"
                )
            else:
                self.add_result("GET /metrics/today", False, f"Status {resp.status_code}")
        except Exception as e:
            self.add_result("GET /metrics/today", False, "Erro", str(e))

    async def test_payment_mode(self):
        """Testa endpoint de modo de pagamento"""
        try:
            resp = await self.client.get(f"{self.core_url}/api/dev/payment-mode")
            if resp.status_code == 200:
                data = resp.json()
                self.add_result("GET /payment-mode", True, f"OK - Modo: {data.get('mode', 'unknown')}")
            else:
                self.add_result("GET /payment-mode", False, f"Status {resp.status_code}")
        except Exception as e:
            self.add_result("GET /payment-mode", False, "Erro", str(e))

    # ============================================
    # CONVERSATION FLOW TESTS (Dry Run)
    # ============================================

    async def test_conversation_flow_simulation(self):
        """
        Simula um fluxo de conversa SEM enviar mensagem real.
        Valida que o webhook está respondendo e a lógica funciona.
        """
        try:
            # Simula mensagem de entrada (webhook interno)
            test_phone = "5500000000000"  # Número fake
            
            # 1. Testa se o webhook aceita a estrutura correta
            resp = await self.client.post(
                f"{self.core_url}/api/webhook/whatsapp",
                json={
                    "phone": test_phone,
                    "message": "SMOKE_TEST_PING",
                    "timestamp": 1234567890  # Unix timestamp (int)
                }
            )
            
            if resp.status_code in [200, 201]:
                self.add_result("Webhook WhatsApp", True, "Aceita requisições")
            else:
                self.add_result("Webhook WhatsApp", False, f"Status {resp.status_code}", resp.text[:200])
                
        except Exception as e:
            self.add_result("Webhook WhatsApp", False, "Erro", str(e))

    # ============================================
    # RUN ALL
    # ============================================

    async def run_all(self):
        print(f"\n🔬 Executando Smoke Tests...")
        print(f"📍 Core URL: {self.core_url}")
        print(f"📍 WhatsApp URL: {self.whatsapp_url}")
        print("-" * 50)
        
        # Health Checks
        await self.test_core_health()
        await self.test_whatsapp_health()
        
        # API Endpoints
        await self.test_list_atendimentos()
        await self.test_metrics()
        await self.test_payment_mode()
        
        # Flow Simulation
        await self.test_conversation_flow_simulation()
        
        await self.close()
        
        # Summary
        print("-" * 50)
        passed = sum(1 for r in self.results if r.passed)
        total = len(self.results)
        
        if passed == total:
            print(f"✅ TODOS OS TESTES PASSARAM ({passed}/{total})")
            return 0
        else:
            print(f"❌ ALGUNS TESTES FALHARAM ({passed}/{total})")
            return 1


# ============================================
# MAIN
# ============================================

def main():
    parser = argparse.ArgumentParser(description="Smoke Tests - Balcão MEI")
    parser.add_argument("--env", choices=["local", "production"], default="local")
    parser.add_argument("--base-url", help="URL base do Core Service (sobrescreve --env)")
    
    args = parser.parse_args()
    
    runner = TestRunner(env=args.env, base_url=args.base_url)
    exit_code = asyncio.run(runner.run_all())
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
