"""
Serviço de Pagamento

Integração com Mercado Pago para geração de Pix
Suporta modo fake para desenvolvimento/testes
"""

import logging
from typing import Optional
from enum import Enum
import httpx

from src.config import settings
from src import database as db
from src import redis_client as cache
from src.services.whatsapp import send_message

logger = logging.getLogger(__name__)


class PaymentMode(Enum):
    """Modos de operação do serviço de pagamento"""
    FAKE = "fake"           # Simulação completa (sem gateway real)
    SANDBOX = "sandbox"     # Mercado Pago sandbox
    PRODUCTION = "production"  # Mercado Pago produção


def get_payment_mode() -> PaymentMode:
    """Determina o modo de pagamento baseado nas configurações"""
    mode = getattr(settings, 'payment_mode', None)
    
    if mode:
        try:
            return PaymentMode(mode.lower())
        except ValueError:
            pass
    
    # Fallback: se não tem token, usa fake
    if not settings.mercadopago_access_token or not settings.mercadopago_access_token.get_secret_value():
        return PaymentMode.FAKE
    
    return PaymentMode.SANDBOX


# QR Code fake em base64 (imagem PNG simples de placeholder)
FAKE_QR_CODE_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAIQAAACECAYAAABRRIOnAAAABGdBTUEAALGPC/xhBQAAACBjSFJNAAB6"
    "JgAAgIQAAPoAAACA6AAAdTAAAOpgAAA6mAAAF3CculE8AAAABmJLR0QA/wD/AP+gvaeTAAAAB3RJTUUH"
    "6gERDwcV7dL4IQAAB0lJREFUeNrtnduS2zAMQ5P//+h0Z2YnsSWRIEn5ZR/atGNdDiRY8uPxeDweHh7v"
    "+Hj8+u/H4/F4PD9+vf/348f/PV+ft/7+p+e9/39+3f+el/bx9XHtub8db/1d/J0/X9b63Ou/e71+/f31"
    "3FuPO/b+tu86zvV89vF9/3nWxwTAHwGIv97/+8MP+MePj/8A+u/30/P6+8/Pe33e+vtfn9f+/vV11v+v"
)


async def create_pix_payment(phone: str, cnpj: str) -> Optional[dict]:
    """
    Cria cobrança Pix
    
    Retorna:
    - copia_cola: código Pix copia e cola
    - qrcode_base64: imagem do QR code
    - payment_id: ID do pagamento
    """
    
    mode = get_payment_mode()
    
    if mode == PaymentMode.FAKE:
        logger.warning("⚠️ PAYMENT_MODE=fake - Usando pagamento simulado")
        return await _create_fake_payment(phone, cnpj)
    
    # Mercado Pago (sandbox ou production)
    return await _create_mercadopago_payment(phone, cnpj, mode)


async def _create_fake_payment(phone: str, cnpj: str) -> dict:
    """Cria pagamento fake para desenvolvimento/testes"""
    
    import uuid
    payment_id = f"FAKE_{uuid.uuid4().hex[:8].upper()}"
    
    logger.info(f"💳 [FAKE] Criando pagamento {payment_id} para {phone}")
    
    result = {
        "payment_id": payment_id,
        "copia_cola": f"00020126580014BR.GOV.BCB.PIX0136{payment_id}5204000053039865802BR5925BALCAO_MEI6009SAO_PAULO62070503***6304FAKE",
        "qrcode_base64": f"data:image/png;base64,{FAKE_QR_CODE_BASE64}",
        "mode": "fake",
        "auto_approve_seconds": 0,  # 0 = não auto-aprova, precisa chamar endpoint
    }
    
    await _save_payment(phone, cnpj, result)
    
    return result


async def _create_mercadopago_payment(phone: str, cnpj: str, mode: PaymentMode) -> Optional[dict]:
    """Cria pagamento real no Mercado Pago"""
    
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.mercadopago.com/v1/payments",
                headers={
                    "Authorization": f"Bearer {settings.mercadopago_access_token.get_secret_value()}",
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
                    "mode": mode.value,
                }
                
                await _save_payment(phone, cnpj, result)
                
                return result
            
            logger.error(f"❌ Erro Mercado Pago: {response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        logger.error(f"❌ Erro ao criar pagamento: {e}")
        return None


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


# =============================================================================
# SIMULAÇÃO DE PAGAMENTO (para testes)
# =============================================================================

async def simulate_payment_approval(phone: str = None, payment_id: str = None) -> bool:
    """
    Simula aprovação de pagamento (para testes/dev)
    
    Pode ser chamado por phone ou payment_id
    Retorna True se encontrou e aprovou, False caso contrário
    """
    mode = get_payment_mode()
    
    if mode != PaymentMode.FAKE:
        logger.warning(f"⚠️ simulate_payment_approval chamado em modo {mode.value} - ignorando")
        return False
    
    if phone:
        logger.info(f"💰 [FAKE] Simulando aprovação para phone={phone}")
        await handle_payment_approved(phone)
        return True
    
    if payment_id:
        payment = await db.fetch_one(
            """SELECT p.*, a.phone 
               FROM pagamentos p 
               JOIN atendimentos a ON a.id = p.atendimento_id 
               WHERE p.external_id = $1""",
            payment_id
        )
        
        if payment:
            logger.info(f"💰 [FAKE] Simulando aprovação para payment_id={payment_id}")
            await handle_payment_approved(payment["phone"])
            return True
    
    return False


async def get_pending_payments() -> list:
    """Lista pagamentos pendentes (para UI de simulação)"""
    
    payments = await db.fetch_all("""
        SELECT p.external_id, p.valor_centavos, p.created_at, a.phone, a.razao_social
        FROM pagamentos p
        JOIN atendimentos a ON a.id = p.atendimento_id
        WHERE p.status = 'pending'
        ORDER BY p.created_at DESC
        LIMIT 50
    """)
    
    return [dict(p) for p in payments] if payments else []


# =============================================================================
# HANDLERS DE WEBHOOK
# =============================================================================

async def handle_payment_update(payment_id: str):
    """
    Processa atualização de pagamento (webhook)
    """
    mode = get_payment_mode()
    
    if mode == PaymentMode.FAKE:
        logger.warning(f"⚠️ Webhook recebido em modo FAKE - ignorando (use simulate_payment_approval)")
        return
    
    # TODO: Buscar status real no Mercado Pago
    # Por enquanto, assume aprovado
    
    payment = await db.fetch_one(
        "SELECT p.*, a.phone FROM pagamentos p JOIN atendimentos a ON a.id = p.atendimento_id WHERE p.external_id = $1",
        payment_id
    )
    
    if payment:
        await handle_payment_approved(payment["phone"])


async def handle_payment_approved(phone: str):
    """
    Processa pagamento aprovado - roteia para fluxo correto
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
    
    # Busca sessão para saber se é MEI
    session = await cache.get_session_data(phone) or {}
    eh_mei = session.get("eh_mei", "false") == "true"  # Redis armazena como string
    
    from src.services.conversation import State, MENU_SERVICOS
    
    # NFS-e será emitida automaticamente via Asaas e entregue por webhook quando pronta
    
    if eh_mei:
        # MEI → Menu de Serviços
        await cache.set_state(phone, State.SERVICE_MENU)
        
        # Mensagem 1: Confirmação + Menu
        response = (
            "✅ *Pagamento Confirmado!* 💰\n\n"
            "Agora você tem acesso aos nossos serviços:\n\n"
            + MENU_SERVICOS
        )
    else:
        # Não-MEI → Transbordo para consultor
        await cache.set_state(phone, State.TRANSFERRED)
        
        # Atualiza status do atendimento para 'waiting'
        await db.execute("""
            UPDATE atendimentos SET status = 'waiting'
            WHERE phone = $1 AND status = 'bot'
        """, phone)
        
        # Mensagem 1: Confirmação + Transbordo
        response = (
            "✅ *Pagamento Confirmado!* 💰\n\n"
            "👨‍💼 Prontinho! Já avisei o consultor e ele vai te chamar agora mesmo."
        )
    
    await send_message(phone, response)
    
    # Mensagem 2: Aviso da NFS-e (separada)
    nfse_msg = "🧾 Sua Nota Fiscal de Serviço (NFS-e) será enviada em alguns instantes."
    await send_message(phone, nfse_msg)


async def handle_asaas_payment_confirmed(payment_id: str, customer_id: str = None):
    """
    Processa pagamento confirmado via webhook do Asaas.
    
    1. Busca dados do pagamento
    2. Atualiza status no banco
    3. Emite NFS-e (se habilitado)
    4. Notifica usuário via WhatsApp
    """
    
    logger.info(f"💰 Pagamento Asaas confirmado: {payment_id}")
    
    # Busca telefone do cliente pelo payment_id
    # Primeiro tenta no banco local
    row = await db.fetch_one("""
        SELECT a.phone, a.id as atendimento_id
        FROM atendimentos a
        JOIN pagamentos p ON a.id = p.atendimento_id
        WHERE p.external_id = $1
    """, payment_id)
    
    if not row:
        logger.warning(f"⚠️ Pagamento {payment_id} não encontrado no banco local")
        return
    
    phone = row["phone"]
    
    # Atualiza status do pagamento para 'approved' (conforme schema do banco)
    await db.execute("""
        UPDATE pagamentos SET status = 'approved', paid_at = CURRENT_TIMESTAMP
        WHERE external_id = $1
    """, payment_id)
    
    # Emite NFS-e automaticamente
    from src.services.invoice import emit_invoice_for_payment
    await emit_invoice_for_payment(payment_id, phone)
    
    # Processa como aprovado (notifica usuário, libera menu, etc)
    await handle_payment_approved(phone)


