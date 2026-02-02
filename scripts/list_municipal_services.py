#!/usr/bin/env python3
"""
Script para listar serviços municipais disponíveis no Asaas.

Use para descobrir o municipalServiceId do seu município.

Uso:
    python scripts/list_municipal_services.py
    python scripts/list_municipal_services.py --search "consultoria"
"""

import asyncio
import argparse
import os
import sys

# Adiciona o path do core-service
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core-service"))

import httpx


async def list_services(api_key: str, environment: str, search: str = None):
    """Lista serviços municipais disponíveis"""
    
    if environment == "production":
        base_url = "https://api.asaas.com/v3"
    else:
        base_url = "https://api-sandbox.asaas.com/v3"
    
    headers = {
        "Content-Type": "application/json",
        "access_token": api_key
    }
    
    params = {}
    if search:
        params["description"] = search
    
    print(f"\n🔍 Buscando serviços municipais no Asaas ({environment})...")
    if search:
        print(f"   Filtro: '{search}'")
    print("-" * 60)
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{base_url}/municipalServices",
                headers=headers,
                params=params
            )
            
            if response.status_code >= 400:
                print(f"❌ Erro: {response.status_code}")
                print(response.text)
                return
            
            data = response.json()
            services = data.get("data", [])
            
            if not services:
                print("⚠️  Nenhum serviço encontrado.")
                print("   Verifique se seus dados fiscais estão configurados no Asaas.")
                return
            
            print(f"📋 Encontrados {len(services)} serviço(s):\n")
            
            for svc in services:
                print(f"  ID: {svc.get('id')}")
                print(f"  Descrição: {svc.get('description')}")
                print(f"  Código Municipal: {svc.get('municipalCode', 'N/A')}")
                print()
            
            print("-" * 60)
            print("💡 Para usar, adicione ao .env:")
            print(f"   NFSE_MUNICIPAL_SERVICE_ID={services[0].get('id')}")
            
    except Exception as e:
        print(f"❌ Erro: {e}")


def main():
    parser = argparse.ArgumentParser(description="Lista serviços municipais do Asaas")
    parser.add_argument("--search", "-s", help="Filtrar por descrição")
    parser.add_argument("--env", default="sandbox", choices=["sandbox", "production"])
    parser.add_argument("--api-key", help="API Key do Asaas (ou use ASAAS_API_KEY)")
    
    args = parser.parse_args()
    
    api_key = args.api_key or os.environ.get("ASAAS_API_KEY")
    
    if not api_key:
        print("❌ Erro: ASAAS_API_KEY não configurada")
        print("   Use --api-key ou defina a variável de ambiente")
        sys.exit(1)
    
    asyncio.run(list_services(api_key, args.env, args.search))


if __name__ == "__main__":
    main()
