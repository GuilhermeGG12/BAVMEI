"""
Serviço de Notas Fiscais (NFS-e)

Gerencia emissão e entrega de notas fiscais via Asaas.
"""

import logging
from typing import Optional

from src.config import settings
from src import database as db
from src.services.asaas import asaas
from src.services.whatsapp import send_message

logger = logging.getLogger(__name__)


async def emit_invoice_for_payment(payment_id: str, phone: str) -> Optional[dict]:
    """
    Emite NFS-e para um pagamento confirmado.
    
    Args:
        payment_id: ID do pagamento no Asaas
        phone: Telefone do cliente para notificação
        
    Returns:
        Dados da NFS-e agendada ou None se falhar
    """
    
    if not settings.nfse_enabled:
        logger.info("📝 NFS-e desabilitada (NFSE_ENABLED=false)")
        return None
    
    if not settings.nfse_municipal_service_id:
        logger.error("❌ NFS-e: NFSE_MUNICIPAL_SERVICE_ID não configurado!")
        return None
    
    logger.info(f"🧾 Agendando NFS-e para pagamento {payment_id}")
    
    # Agenda emissão vinculada ao pagamento
    invoice = await asaas.schedule_invoice(payment_id=payment_id)
    
    if not invoice:
        logger.error(f"❌ Falha ao agendar NFS-e para {payment_id}")
        return None
    
    # Salva no banco
    await save_invoice(
        asaas_invoice_id=invoice.get("id"),
        asaas_payment_id=payment_id,
        phone=phone,
        status=invoice.get("status", "SCHEDULED"),
        valor=invoice.get("value")
    )
    
    # Se status já é AUTHORIZED, envia link imediatamente
    if invoice.get("status") == "AUTHORIZED":
        await deliver_invoice(invoice.get("id"), phone)
    
    return invoice


async def save_invoice(
    asaas_invoice_id: str,
    asaas_payment_id: str,
    phone: str,
    status: str,
    valor: float = None
) -> None:
    """Salva nota fiscal no banco de dados"""
    
    try:
        await db.execute("""
            INSERT INTO notas_fiscais (
                asaas_invoice_id, asaas_payment_id, phone, status, valor
            ) VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (asaas_invoice_id) DO UPDATE SET
                status = $4,
                updated_at = CURRENT_TIMESTAMP
        """, asaas_invoice_id, asaas_payment_id, phone, status, valor)
        
        logger.info(f"💾 NFS-e {asaas_invoice_id} salva no banco (status: {status})")
        
    except Exception as e:
        logger.error(f"❌ Erro ao salvar NFS-e: {e}")


async def update_invoice_status(asaas_invoice_id: str, status: str, pdf_url: str = None) -> None:
    """Atualiza status da nota fiscal"""
    
    try:
        if pdf_url:
            await db.execute("""
                UPDATE notas_fiscais 
                SET status = $2, pdf_url = $3, authorized_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                WHERE asaas_invoice_id = $1
            """, asaas_invoice_id, status, pdf_url)
        else:
            await db.execute("""
                UPDATE notas_fiscais 
                SET status = $2, updated_at = CURRENT_TIMESTAMP
                WHERE asaas_invoice_id = $1
            """, asaas_invoice_id, status)
            
    except Exception as e:
        logger.error(f"❌ Erro ao atualizar NFS-e: {e}")


async def get_phone_by_invoice(asaas_invoice_id: str) -> Optional[str]:
    """Busca telefone do cliente pela nota fiscal"""
    
    row = await db.fetch_one("""
        SELECT phone FROM notas_fiscais WHERE asaas_invoice_id = $1
    """, asaas_invoice_id)
    
    return row["phone"] if row else None


async def deliver_invoice(asaas_invoice_id: str, phone: str = None) -> bool:
    """
    Envia link da NFS-e para o cliente via WhatsApp.
    
    Args:
        asaas_invoice_id: ID da NFS-e no Asaas
        phone: Telefone do cliente (se não informado, busca no banco)
        
    Returns:
        True se enviou com sucesso
    """
    
    # Busca telefone se não informado
    if not phone:
        phone = await get_phone_by_invoice(asaas_invoice_id)
        if not phone:
            logger.error(f"❌ Telefone não encontrado para NFS-e {asaas_invoice_id}")
            return False
    
    # Busca dados da NFS-e no Asaas
    invoice = await asaas.get_invoice(asaas_invoice_id)
    
    if not invoice:
        logger.error(f"❌ NFS-e {asaas_invoice_id} não encontrada no Asaas")
        return False
    
    status = invoice.get("status")
    
    if status != "AUTHORIZED":
        logger.warning(f"⚠️ NFS-e {asaas_invoice_id} ainda não autorizada (status: {status})")
        return False
    
    # Extrai link do PDF
    pdf_url = invoice.get("pdfUrl")
    number = invoice.get("number", "")
    
    # Atualiza no banco
    await update_invoice_status(asaas_invoice_id, "AUTHORIZED", pdf_url)
    
    # Monta mensagem
    message = f"""🧾 *Sua Nota Fiscal está pronta!*

📄 Número: {number}
🔗 Baixe aqui: {pdf_url}

Guarde este documento para sua contabilidade.
Obrigado por usar o Meizuum! 💚"""
    
    # Envia via WhatsApp
    await send_message(phone, message)
    
    logger.info(f"✅ NFS-e {number} entregue para {phone}")
    
    return True


async def handle_invoice_webhook(event: str, invoice_data: dict) -> None:
    """
    Processa webhooks de NFS-e do Asaas.
    
    Eventos possíveis:
    - INVOICE_CREATED
    - INVOICE_UPDATED
    - INVOICE_AUTHORIZED
    - INVOICE_CANCELED
    - INVOICE_ERROR
    """
    
    invoice_id = invoice_data.get("id")
    status = invoice_data.get("status")
    
    logger.info(f"📨 Webhook NFS-e: {event} - {invoice_id} (status: {status})")
    
    if event == "INVOICE_AUTHORIZED":
        # NFS-e foi emitida com sucesso - entrega para o cliente
        await deliver_invoice(invoice_id)
        
    elif event == "INVOICE_ERROR":
        # Erro na emissão - registra e notifica admin
        error_msg = invoice_data.get("observations", "Erro desconhecido")
        logger.error(f"❌ Erro na NFS-e {invoice_id}: {error_msg}")
        await update_invoice_status(invoice_id, "ERROR")
        # TODO: Notificar admin
        
    elif event == "INVOICE_CANCELED":
        await update_invoice_status(invoice_id, "CANCELED")
