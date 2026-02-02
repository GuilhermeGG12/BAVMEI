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
    Recebe notificações de eventos do Asaas.
    Focamos em PAYMENT_RECEIVED para confirmar pagamento.
    """
    
    # Validação simples de token (se enviado pelo Asaas no header)
    access_token = request.headers.get("asaas-access-token")
    
    # Em produção, exigimos o token correto se ele estiver configurado como a API KEY
    # (Recomendado: Usar uma variável específica para ASAAS_WEBHOOK_TOKEN)
    if settings.ASAAS_ENVIRONMENT == "production":
        expected_token = settings.ASAAS_WEBHOOK_ACCESS_TOKEN.get_secret_value()
        if not access_token or access_token != expected_token:
            print(f"❌ Webhook Asaas recusado: Token inválido")
            raise HTTPException(status_code=401, detail="Invalid access token")

    try:
        payload = await request.json()
    except:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    event = payload.get("event")
    payment = payload.get("payment", {})
    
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

    # Marca como pago e define que é MEI (pois só MEI paga R$ 30,00 neste fluxo por enquanto, 
    # ou humano. Se for humano, o estado muda diferente)
    await cache.set_session_data(phone, {
        **session, 
        "pago": "true",
        "transacao_id": payment.get("id")
    })

    # 2. Verifica estado atual para decidir transição
    state = await cache.get_state(phone)
    
    response_msg = ""
    
    # Caso 1: MEI pagando Consultoria Automática/Humana
    # Se era WAITING_PAYMENT_HUMAN -> Transfere para humano
    # Se era WAITING_PAYMENT (Bot) -> Mostra menu ou transfere se não for automático
    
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
        # Por enquanto, liberamos o MENU_SERVICOS
        await cache.set_state(phone, State.SERVICE_MENU)
        response_msg = (
            "✅ *Pagamento confirmado!* 💰\n\n"
            "Agora você tem acesso aos nossos serviços.\n"
            + MENU_SERVICOS
        )

    # 3. Notifica usuário no WhatsApp
    await send_message(phone, response_msg)
    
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
        except Exception as e:
            print(f"❌ Erro ao atualizar pagamento no banco: {e}")
    
    return {"status": "received", "processed": True}
