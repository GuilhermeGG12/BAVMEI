"""
Webhook Routes - Recebe eventos externos
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from src.services.conversation import process_message, State, MENU_SERVICOS
from src import database as db
from src import redis_client as cache
from src.services.whatsapp import send_message
from src.config import settings

router = APIRouter()


# =========================================
# SCHEMAS
# =========================================

class WhatsAppMessage(BaseModel):
    phone: str
    message: str
    mediaType: str | None = None
    mediaUrl: str | None = None
    timestamp: int | None = None


class PaymentWebhook(BaseModel):
    action: str
    data: dict


# =========================================
# WEBHOOKS
# =========================================

@router.post("/whatsapp")
async def whatsapp_webhook(msg: WhatsAppMessage):
    """
    Recebe mensagens do WhatsApp Service
    """
    try:
        response = await process_message(
            msg.phone,
            msg.message,
            media_type=msg.mediaType,
            media_url=msg.mediaUrl
        )
        print(f"📨 [WEBHOOK] Mensagem processada para {msg.phone}. Resposta: {response[:50] if response else 'None'}")
        return {"success": True, "response": response}
    
    except Exception as e:
        print(f"❌ Erro no webhook WhatsApp: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/payment")
async def payment_webhook(request: Request):
    """
    Recebe notificações de pagamento (Mercado Pago - legado)
    """
    body = await request.json()
    
    # TODO: Validar assinatura do webhook
    
    action = body.get("action")
    
    if action == "payment.created":
        # Pagamento criado (ainda pendente)
        pass
    
    elif action == "payment.updated":
        # Pagamento atualizado - verificar se foi aprovado
        payment_id = body.get("data", {}).get("id")
        
        if payment_id:
            from src.services.payment import handle_payment_update
            await handle_payment_update(payment_id)
    
    return {"success": True}


@router.post("/asaas")
async def handle_asaas_webhook(request: Request):
    """
    Recebe notificações de eventos do Asaas (pagamentos e NFS-e).
    """
    
    # Validação do token do webhook
    access_token = request.headers.get("asaas-access-token")
    expected_token = settings.ASAAS_WEBHOOK_TOKEN
    
    if expected_token and access_token != expected_token:
        print(f"❌ Webhook Asaas recusado: Token inválido")
        raise HTTPException(status_code=401, detail="Invalid access token")

    try:
        payload = await request.json()
    except:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    event = payload.get("event")
    payment = payload.get("payment", {})
    
    print(f"📨 Asaas Webhook: {event}")
    
    # =========================================
    # EVENTOS DE NFS-e
    # =========================================
    
    if event and event.startswith("INVOICE_"):
        invoice = payload.get("invoice", {})
        from src.services.invoice import handle_invoice_webhook
        await handle_invoice_webhook(event, invoice)
        return {"status": "invoice_processed", "event": event}
    
    # =========================================
    # EVENTOS DE PAGAMENTO
    # =========================================
    
    # Ignora eventos que não sejam de recebimento
    if event != "PAYMENT_RECEIVED":
        return {"status": "ignored", "event": event}

    external_ref = payment.get("externalReference")
    if not external_ref:
        return {"status": "ignored", "reason": "no_external_ref"}

    phone = external_ref  # Usamos o telefone como referência externa
    value = payment.get("value")

    print(f"💰 Pagamento confirmado para {phone} - Valor: {value}")

    # 1. Atualizar sessão do usuário
    session = await cache.get_session_data(phone) or {}
    
    # Se já estava pago, ignora
    if session.get("pago", "false") == "true":
        return {"status": "already_processed"}

    # Marca como pago
    await cache.set_session_data(phone, {
        **session, 
        "pago": "true",
        "transacao_id": payment.get("id")
    })

    # 2. Verifica estado atual para decidir transição
    state = await cache.get_state(phone)
    
    response_msg = ""
    
    if state == State.WAITING_PAYMENT_HUMAN:
        # Era fluxo de consultor humano
        from src.services.conversation import transfer_to_human
        await transfer_to_human(phone, "Pagamento confirmado (Consultoria Especializada)")
        response_msg = (
            "✅ *Pagamento confirmado!* 💰\n\n"
            "Obrigado! Um de nossos consultores visualizará seu caso e entrará em contato em breve."
        )
    else:
        # Fluxo padrão (provavelmente MEI)
        await cache.set_state(phone, State.SERVICE_MENU)
        response_msg = (
            "✅ *Pagamento confirmado!* 💰\n\n"
            "Agora você tem acesso aos nossos serviços:\n"
            + MENU_SERVICOS
        )
        
    # Envia confirmação + menu
    await send_message(phone, response_msg)
    
    # Mensagem separada sobre NFS-e
    nfse_msg = "🧾 Sua Nota Fiscal de Serviço (NFS-e) será enviada em alguns instantes."
    await send_message(phone, nfse_msg)
    
    # 4. Registra evento financeiro no banco (para dashboard)
    payment_id = payment.get("id")
    if payment_id:
        try:
            await db.execute("""
                UPDATE pagamentos 
                SET status = 'approved', paid_at = NOW()
                WHERE external_id = $1
            """, payment_id)
            print(f"✅ Pagamento {payment_id} marcado como aprovado no banco.")
            
            # 5. Emite NFS-e automaticamente (se habilitado)
            if settings.nfse_enabled:
                from src.services.invoice import emit_invoice_for_payment
                await emit_invoice_for_payment(payment_id, phone)
                
        except Exception as e:
            print(f"❌ Erro ao atualizar pagamento no banco: {e}")
    
    return {"status": "received", "processed": True}
