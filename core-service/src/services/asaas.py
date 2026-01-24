import httpx
from typing import Optional, Dict, Any
from src.config import settings
from datetime import datetime

class AsaasService:
    def __init__(self):
        self.api_key = settings.ASAAS_API_KEY.get_secret_value()
        self.base_url = "https://api.asaas.com/v3" if settings.ASAAS_ENVIRONMENT == "production" else "https://sandbox.asaas.com/api/v3"
        self.headers = {
            "access_token": self.api_key,
            "Content-Type": "application/json"
        }

    async def create_customer(self, name: str, cpf: str, phone: str = None, email: str = None) -> Optional[Dict[str, Any]]:
        """
        Cria um cliente no Asaas ou retorna um existente com o mesmo CPF
        """
        async with httpx.AsyncClient() as client:
            # 1. Tenta buscar cliente existente pelo CPF
            try:
                response = await client.get(
                    f"{self.base_url}/customers", 
                    params={"cpfCnpj": cpf}, 
                    headers=self.headers
                )
                if response.status_code == 200:
                    data = response.json()
                    if data.get("data"):
                        return data["data"][0]
            except Exception as e:
                print(f"Erro ao buscar cliente Asaas: {e}")

            # 2. Se não existir, cria novo
            try:
                payload = {
                    "name": name,
                    "cpfCnpj": cpf,
                    "mobilePhone": phone,
                    "email": email
                }
                response = await client.post(
                    f"{self.base_url}/customers", 
                    json=payload, 
                    headers=self.headers
                )
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"Erro ao criar cliente Asaas: {response.text}")
                    return None
            except Exception as e:
                print(f"Erro ao conectar Asaas: {e}")
                return None

    async def create_pix_charge(self, customer_id: str, value: float, description: str, external_ref: str) -> Optional[Dict[str, Any]]:
        """
        Cria uma cobrança Pix imediata
        """
        async with httpx.AsyncClient() as client:
            try:
                # Ajuste de data de vencimento para HOJE
                today = datetime.now().strftime("%Y-%m-%d")

                payload = {
                    "customer": customer_id,
                    "billingType": "PIX",
                    "value": value,
                    "dueDate": today,
                    "description": description,
                    "externalReference": external_ref
                }
                
                response = await client.post(
                    f"{self.base_url}/payments", 
                    json=payload, 
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"Erro ao criar cobrança Asaas: {response.text}")
                    return None
            except Exception as e:
                print(f"Erro ao gerar Pix Asaas: {e}")
                return None

    async def get_pix_qrcode(self, payment_id: str) -> Optional[Dict[str, Any]]:
        """
        Obtém o payload do Pix (Copia e Cola) e URL do QR Code
        """
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    f"{self.base_url}/payments/{payment_id}/pixQrCode", 
                    headers=self.headers
                )
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"Erro ao obter QRCode Asaas: {response.text}")
                    return None
            except Exception as e:
                print(f"Erro request QRCode: {e}")
                return None
