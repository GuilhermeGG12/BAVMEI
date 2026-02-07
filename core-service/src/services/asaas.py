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

    async def create_customer(
        self, 
        name: str, 
        cpf: str, 
        phone: str = None, 
        email: str = None,
        # Dados de endereço (para NFS-e)
        address: str = None,
        address_number: str = None,
        complement: str = None,
        province: str = None,  # bairro
        postal_code: str = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Cria um cliente no Asaas ou retorna um existente com o mesmo CPF.
        Inclui dados de endereço para emissão correta de NFS-e.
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
                        existing = data["data"][0]
                        # Se cliente existe mas faltam dados, atualiza
                        if email or address:
                            await self._update_customer_if_needed(
                                existing["id"], email, address, address_number, 
                                complement, province, postal_code
                            )
                        return existing
            except Exception as e:
                print(f"Erro ao buscar cliente Asaas: {e}")

            # 2. Se não existir, cria novo com dados completos
            try:
                payload = {
                    "name": name,
                    "cpfCnpj": cpf,
                    "mobilePhone": phone,
                }
                
                # Adiciona campos opcionais se fornecidos
                if email:
                    payload["email"] = email
                if address:
                    payload["address"] = address
                if address_number:
                    payload["addressNumber"] = address_number
                if complement:
                    payload["complement"] = complement
                if province:
                    payload["province"] = province
                if postal_code:
                    payload["postalCode"] = postal_code.replace("-", "")
                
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

    async def _update_customer_if_needed(
        self, 
        customer_id: str, 
        email: str = None,
        address: str = None,
        address_number: str = None,
        complement: str = None,
        province: str = None,
        postal_code: str = None,
    ) -> None:
        """Atualiza dados do cliente existente se necessário para NFS-e"""
        async with httpx.AsyncClient() as client:
            try:
                payload = {}
                if email:
                    payload["email"] = email
                if address:
                    payload["address"] = address
                if address_number:
                    payload["addressNumber"] = address_number
                if complement:
                    payload["complement"] = complement
                if province:
                    payload["province"] = province
                if postal_code:
                    payload["postalCode"] = postal_code.replace("-", "")
                
                if payload:
                    response = await client.put(
                        f"{self.base_url}/customers/{customer_id}",
                        json=payload,
                        headers=self.headers
                    )
                    if response.status_code == 200:
                        print(f"✅ Cliente {customer_id} atualizado com dados de NFS-e")
                    else:
                        print(f"⚠️ Falha ao atualizar cliente {customer_id}: {response.status_code} - {response.text}")
            except Exception as e:
                print(f"⚠️ Erro ao atualizar cliente: {e}")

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

    async def schedule_invoice(self, payment_id: str = None, customer_id: str = None, 
                               value: float = None) -> Optional[Dict[str, Any]]:
        """
        Agenda emissão de NFS-e vinculada a um pagamento
        """
        async with httpx.AsyncClient() as client:
            try:
                today = datetime.now().strftime("%Y-%m-%d")
                
                payload = {
                    "serviceDescription": settings.nfse_service_description,
                    "municipalServiceId": settings.nfse_municipal_service_id,
                    "municipalServiceName": settings.nfse_municipal_service_name,
                    "effectiveDate": today,
                    "taxes": {
                        "retainIss": False,
                        "iss": settings.nfse_iss_rate,
                        "cofins": 0,
                        "csll": 0,
                        "inss": 0,
                        "ir": 0,
                        "pis": 0
                    }
                }
                
                if payment_id:
                    payload["payment"] = payment_id
                elif customer_id and value:
                    payload["customer"] = customer_id
                    payload["value"] = value
                else:
                    print("❌ NFS-e: Precisa de payment_id OU (customer_id + value)")
                    return None
                
                print(f"🧾 Enviando NFS-e para Asaas: {payload}")
                
                response = await client.post(
                    f"{self.base_url}/invoices", 
                    json=payload, 
                    headers=self.headers
                )
                
                if response.status_code == 200:
                    result = response.json()
                    print(f"✅ NFS-e agendada: {result.get('id')} - Status: {result.get('status')}")
                    return result
                else:
                    print(f"❌ Erro ao agendar NFS-e: {response.status_code} - {response.text}")
                    return None
            except Exception as e:
                print(f"❌ Erro ao conectar Asaas para NFS-e: {e}")
                return None

    async def get_invoice(self, invoice_id: str) -> Optional[Dict[str, Any]]:
        """
        Busca dados de uma NFS-e pelo ID
        """
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(
                    f"{self.base_url}/invoices/{invoice_id}", 
                    headers=self.headers
                )
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"Erro ao buscar NFS-e: {response.text}")
                    return None
            except Exception as e:
                print(f"Erro request NFS-e: {e}")
                return None


# Instância global do serviço Asaas
asaas = AsaasService()
