"""
Serviço de Pagamento

Integração com Mercado Pago para geração de Pix
"""

from typing import Optional
import httpx

from src.config import settings
from src import database as db
from src import redis_client as cache
from src.services.whatsapp import send_message


async def create_pix_payment(phone: str, cnpj: str) -> Optional[dict]:
    """
    Cria cobrança Pix no Mercado Pago
    
    Retorna:
    - copia_cola: código Pix copia e cola
    - qrcode_base64: imagem do QR code
    - payment_id: ID do pagamento
    """
    
    # Se não tem token, simula pagamento (dev mode)
    if not settings.mercadopago_access_token:
        print("⚠️ Modo DEV: Simulando pagamento")
        return await _simulate_payment(phone, cnpj)
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.mercadopago.com/v1/payments",
                headers={
                    "Authorization": f"Bearer {settings.mercadopago_access_token}",
                    "Content-Type": "application/json",
                    "X-Idempotency-Key": f"{phone}-{cnpj}"
                },
                json={
                    "transaction_amount": settings.atendimento_valor / 100,  # Em reais
                    "description": f"Atendimento MEI - CNPJ {cnpj}",
                    "payment_method_id": "pix",
                    "payer": {
                        "email": f"{phone}@placeholder.com"  # Obrigatório
                    }
                }
            )
            
            if response.status_code in [200, 201]:
                data = response.json()
                
                pix_info = data.get("point_of_interaction", {}).get("transaction_data", {})
                
                result = {
                    "payment_id": str(data.get("id")),
                    "copia_cola": pix_info.get("qr_code"),
                    "qrcode_base64": pix_info.get("qr_code_base64"),
                }
                
                # Salva no banco
                await _save_payment(phone, cnpj, result)
                
                return result
            
            print(f"❌ Erro Mercado Pago: {response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Erro ao criar pagamento: {e}")
        return None


async def _simulate_payment(phone: str, cnpj: str) -> dict:
    """Simula pagamento para ambiente de desenvolvimento"""
    
    import uuid
    payment_id = str(uuid.uuid4())[:8]
    
    result = {
        "payment_id": payment_id,
        "copia_cola": f"00020126580014BR.GOV.BCB.PIX0136{payment_id}-simulado5204000053039865802BR5925BALCAO_MEI6009SAO_PAULO62070503***6304",
        "qrcode_base64": None,
    }
    
    await _save_payment(phone, cnpj, result)
    
    # Simula confirmação automática após 5 segundos (para testes)
    import asyncio
    asyncio.create_task(_auto_approve_dev(phone, payment_id))
    
    return result


async def _auto_approve_dev(phone: str, payment_id: str):
    """Auto-aprova pagamento em dev após delay"""
    import asyncio
    await asyncio.sleep(5)
    
    print(f"💰 [DEV] Auto-aprovando pagamento {payment_id}")
    await handle_payment_approved(phone)


async def _save_payment(phone: str, cnpj: str, pix_data: dict):
    """Salva pagamento no banco"""
    
    # Busca atendimento
    atendimento = await db.fetch_one(
        "SELECT id FROM atendimentos WHERE phone = $1 AND status = 'bot' ORDER BY created_at DESC LIMIT 1",
        phone
    )
    
    if atendimento:
        await db.execute("""
            INSERT INTO pagamentos (atendimento_id, external_id, valor_centavos, pix_copia_cola)
            VALUES ($1, $2, $3, $4)
        """, atendimento["id"], pix_data["payment_id"], settings.atendimento_valor, pix_data["copia_cola"])


async def handle_payment_update(payment_id: str):
    """
    Processa atualização de pagamento (webhook)
    """
    # TODO: Buscar status real no Mercado Pago
    # Por enquanto, assume aprovado
    
    # Busca pagamento no banco
    payment = await db.fetch_one(
        "SELECT p.*, a.phone FROM pagamentos p JOIN atendimentos a ON a.id = p.atendimento_id WHERE p.external_id = $1",
        payment_id
    )
    
    if payment:
        await handle_payment_approved(payment["phone"])


async def handle_payment_approved(phone: str):
    """
    Processa pagamento aprovado - libera fluxo
    """
    
    # Atualiza pagamento
    await db.execute("""
        UPDATE pagamentos 
        SET status = 'approved', paid_at = NOW()
        WHERE external_id IN (
            SELECT p.external_id FROM pagamentos p
            JOIN atendimentos a ON a.id = p.atendimento_id
            WHERE a.phone = $1 AND p.status = 'pending'
        )
    """, phone)
    
    # Muda estado para aguardar credenciais
    from src.services.conversation import State
    await cache.set_state(phone, State.WAITING_CREDENTIALS)
    
    # Notifica cliente
    response = (
        "✅ *Pagamento confirmado!*\n\n"
        "🔐 Agora preciso do seu *Código de Acesso* do Simples Nacional "
        "para acessar o portal e verificar suas pendências.\n\n"
        "📝 Digite o código abaixo (8 caracteres):\n\n"
        "_Se você não tem o código, acesse:_\n"
        "https://www8.receita.fazenda.gov.br/SimplesNacional/"
    )
    
    await send_message(phone, response)
