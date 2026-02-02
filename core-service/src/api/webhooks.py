"""
Webhook Routes - Recebe eventos externos
"""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from src.services.conversation import process_message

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
async def asaas_webhook(request: Request):
    """
    Recebe webhooks do Asaas (pagamentos e NFS-e)
    
    Eventos de pagamento:
    - PAYMENT_CREATED, PAYMENT_RECEIVED, PAYMENT_CONFIRMED, etc.
    
    Eventos de NFS-e:
    - INVOICE_CREATED, INVOICE_AUTHORIZED, INVOICE_ERROR, etc.
    """
    body = await request.json()
    
    # TODO: Validar token do webhook (Header: asaas-access-token)
    
    event = body.get("event")
    
    print(f"📨 Asaas Webhook: {event}")
    
    # =========================================
    # EVENTOS DE PAGAMENTO
    # =========================================
    
    if event in ["PAYMENT_RECEIVED", "PAYMENT_CONFIRMED"]:
        # Pagamento confirmado
        payment = body.get("payment", {})
        payment_id = payment.get("id")
        customer_id = payment.get("customer")
        
        if payment_id:
            from src.services.payment import handle_asaas_payment_confirmed
            await handle_asaas_payment_confirmed(payment_id, customer_id)
    
    # =========================================
    # EVENTOS DE NFS-e
    # =========================================
    
    elif event and event.startswith("INVOICE_"):
        invoice = body.get("invoice", {})
        
        from src.services.invoice import handle_invoice_webhook
        await handle_invoice_webhook(event, invoice)
    
    return {"success": True}

