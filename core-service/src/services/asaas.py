"""
Serviço de Integração com Asaas

Gerencia:
- Criação de clientes
- Cobranças Pix
- Emissão de NFS-e (Nota Fiscal de Serviço Eletrônica)
"""

import logging
from typing import Optional
from datetime import date
import httpx

from src.config import settings

logger = logging.getLogger(__name__)


class AsaasService:
    """Cliente para API do Asaas"""
    
    BASE_URL_SANDBOX = "https://api-sandbox.asaas.com/v3"
    BASE_URL_PRODUCTION = "https://api.asaas.com/v3"
    
    def __init__(self):
        self.api_key = settings.asaas_api_key
        self.environment = settings.asaas_environment
        
        if self.environment == "production":
            self.base_url = self.BASE_URL_PRODUCTION
        else:
            self.base_url = self.BASE_URL_SANDBOX
        
        self.headers = {
            "Content-Type": "application/json",
            "access_token": self.api_key
        }
    
    def _log_request(self, method: str, endpoint: str, data: dict = None):
        logger.info(f"🔗 Asaas [{self.environment}] {method} {endpoint}")
        if data:
            logger.debug(f"   Payload: {data}")
    
    async def _request(
        self,
        method: str,
        endpoint: str,
        data: dict = None,
        params: dict = None
    ) -> Optional[dict]:
        """Executa requisição HTTP para a API do Asaas"""
        url = f"{self.base_url}{endpoint}"
        self._log_request(method, endpoint, data)
        
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.request(
                    method=method,
                    url=url,
                    headers=self.headers,
                    json=data,
                    params=params
                )
                
                if response.status_code >= 400:
                    logger.error(f"❌ Asaas Error: {response.status_code} - {response.text}")
                    return None
                
                return response.json()
                
        except Exception as e:
            logger.error(f"❌ Asaas Request Failed: {e}")
            return None
    
    # =========================================
    # CLIENTES
    # =========================================
    
    async def find_customer_by_cpf_cnpj(self, cpf_cnpj: str) -> Optional[dict]:
        """Busca cliente existente por CPF/CNPJ"""
        result = await self._request("GET", "/customers", params={"cpfCnpj": cpf_cnpj})
        
        if result and result.get("data"):
            return result["data"][0]  # Retorna primeiro encontrado
        return None
    
    async def create_customer(
        self,
        name: str,
        cpf_cnpj: str,
        email: str = None,
        phone: str = None
    ) -> Optional[dict]:
        """Cria cliente no Asaas (ou retorna existente)"""
        
        # Verifica se já existe
        existing = await self.find_customer_by_cpf_cnpj(cpf_cnpj)
        if existing:
            logger.info(f"👤 Cliente já existe: {existing['id']}")
            return existing
        
        # Cria novo
        data = {
            "name": name,
            "cpfCnpj": cpf_cnpj,
        }
        
        if email:
            data["email"] = email
        if phone:
            data["phone"] = phone
            data["mobilePhone"] = phone
        
        result = await self._request("POST", "/customers", data=data)
        
        if result:
            logger.info(f"👤 Cliente criado: {result.get('id')}")
        
        return result
    
    # =========================================
    # COBRANÇAS PIX
    # =========================================
    
    async def create_pix_charge(
        self,
        customer_id: str,
        value: float,
        description: str,
        due_date: str = None
    ) -> Optional[dict]:
        """Cria cobrança Pix"""
        
        if not due_date:
            due_date = date.today().isoformat()
        
        data = {
            "customer": customer_id,
            "billingType": "PIX",
            "value": value,
            "description": description,
            "dueDate": due_date,
        }
        
        result = await self._request("POST", "/payments", data=data)
        
        if result:
            logger.info(f"💳 Cobrança Pix criada: {result.get('id')}")
        
        return result
    
    async def get_pix_qrcode(self, payment_id: str) -> Optional[dict]:
        """Obtém QR Code Pix de uma cobrança"""
        return await self._request("GET", f"/payments/{payment_id}/pixQrCode")
    
    async def get_payment(self, payment_id: str) -> Optional[dict]:
        """Busca dados de um pagamento"""
        return await self._request("GET", f"/payments/{payment_id}")
    
    # =========================================
    # NOTAS FISCAIS (NFS-e)
    # =========================================
    
    async def list_municipal_services(self, description: str = None) -> Optional[list]:
        """Lista serviços municipais disponíveis para emissão de NF"""
        params = {}
        if description:
            params["description"] = description
        
        result = await self._request("GET", "/municipalServices", params=params)
        
        if result:
            return result.get("data", [])
        return None
    
    async def schedule_invoice(
        self,
        payment_id: str = None,
        customer_id: str = None,
        value: float = None,
        service_description: str = None,
        observations: str = None,
        effective_date: str = None,
    ) -> Optional[dict]:
        """
        Agenda/emite NFS-e
        
        Se payment_id for informado, a NF é vinculada à cobrança.
        Caso contrário, precisa de customer_id + value.
        """
        
        if not effective_date:
            effective_date = date.today().isoformat()
        
        if not service_description:
            service_description = settings.nfse_service_description
        
        municipal_service_id = settings.nfse_municipal_service_id
        if not municipal_service_id:
            logger.error("❌ NFS-e: municipalServiceId não configurado!")
            return None
        
        data = {
            "serviceDescription": service_description,
            "observations": observations or "Serviços prestados conforme contrato",
            "effectiveDate": effective_date,
            "municipalServiceId": municipal_service_id,
            "deductions": 0,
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
        
        # Vincula à cobrança existente OU cria standalone
        if payment_id:
            data["payment"] = payment_id
        elif customer_id and value:
            data["customer"] = customer_id
            data["value"] = value
        else:
            logger.error("❌ NFS-e: Precisa de payment_id OU (customer_id + value)")
            return None
        
        result = await self._request("POST", "/invoices", data=data)
        
        if result:
            logger.info(f"🧾 NFS-e agendada: {result.get('id')} - Status: {result.get('status')}")
        
        return result
    
    async def get_invoice(self, invoice_id: str) -> Optional[dict]:
        """Busca dados de uma nota fiscal"""
        return await self._request("GET", f"/invoices/{invoice_id}")
    
    async def cancel_invoice(self, invoice_id: str) -> Optional[dict]:
        """Cancela uma nota fiscal"""
        return await self._request("DELETE", f"/invoices/{invoice_id}")


# Instância global
asaas = AsaasService()
