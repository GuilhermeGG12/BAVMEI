"""
API Routes - Core Service
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

import httpx
from src import database as db
from src import redis_client as cache
from src.config import settings
from src.limiter import limiter
from src.limiter import limiter
from fastapi import Request
from src.api import webhooks

router = APIRouter()


# =========================================
# SCHEMAS
# =========================================

class AtendimentoResponse(BaseModel):
    id: str
    phone: str
    cnpj: Optional[str]
    razao_social: Optional[str]
    status: str
    created_at: str


class SendMessageRequest(BaseModel):
    phone: str
    message: str
    consultor_id: Optional[str] = None


class MediaMessageRequest(BaseModel):
    """Request para salvar mensagem de mídia enviada pelo consultor"""
    content: str  # Descrição do arquivo ex: "[IMAGEM ENVIADA]" ou "[DOCUMENTO] arquivo.pdf"
    media_type: str  # 'image', 'document', etc
    media_url: Optional[str] = None  # URL se tiver


# =========================================
# ENDPOINTS
# =========================================

@router.get("/atendimentos")
async def listar_atendimentos(
    status: Optional[str] = None,
    consultor_id: Optional[str] = None
):
    """Lista atendimentos (para painel admin)"""
    
    # Base da query
    base_select = """
        SELECT id, phone, cnpj, razao_social, status, consultor_id, created_at, unread_count
        FROM atendimentos
    """
    
    conditions = []
    params = []
    param_count = 1
    
    if status:
        conditions.append(f"status = ${param_count}")
        params.append(status)
        param_count += 1
    
    if consultor_id:
        conditions.append(f"consultor_id = ${param_count}")
        params.append(consultor_id)
        param_count += 1
    
    if conditions:
        query = base_select + " WHERE " + " AND ".join(conditions) + " ORDER BY created_at DESC LIMIT 50"
    else:
        query = base_select + " ORDER BY created_at DESC LIMIT 50"
    
    rows = await db.fetch_all(query, *params)
    
    return [dict(row) for row in rows]


@router.get("/atendimentos/grouped")
async def listar_atendimentos_agrupados():
    """
    Lista atendimentos agrupados por telefone.
    Retorna apenas o atendimento mais recente de cada cliente,
    com contador de atendimentos anteriores.
    """
    query = """
        WITH ranked AS (
            SELECT 
                a.*,
                ROW_NUMBER() OVER (PARTITION BY a.phone ORDER BY a.created_at DESC) as rn,
                COUNT(*) OVER (PARTITION BY a.phone) as total_atendimentos
            FROM atendimentos a
        )
        SELECT 
            id, phone, cnpj, razao_social, status, consultor_id, 
            created_at, unread_count, total_atendimentos
        FROM ranked
        WHERE rn = 1
        ORDER BY created_at DESC
        LIMIT 50
    """
    
    rows = await db.fetch_all(query)
    return [dict(row) for row in rows]


@router.get("/clientes/{phone}/atendimentos")
async def listar_atendimentos_cliente(phone: str):
    """
    Lista todos os atendimentos de um cliente específico (por telefone)
    """
    query = """
        SELECT id, phone, cnpj, razao_social, status, consultor_id, created_at
        FROM atendimentos
        WHERE phone = $1
        ORDER BY created_at DESC
    """
    
    rows = await db.fetch_all(query, phone)
    return [dict(row) for row in rows]


@router.get("/clientes/{phone}/mensagens")
async def listar_mensagens_cliente(phone: str, limit: int = 5000):
    """
    Lista todas as mensagens de um cliente (de todos os atendimentos).
    Zera o contador de não lidas, pois o consultor está visualizando o histórico.
    """
    
    # 1. Zera contador de não lidas para este telefone
    await db.execute("UPDATE atendimentos SET unread_count = 0 WHERE phone = $1", phone)
    
    # 2. Busca mensagens
    query = """
        SELECT m.id, m.sender, m.content, m.media_type, m.media_url, m.created_at, a.id as atendimento_id
        FROM mensagens m
        JOIN atendimentos a ON m.atendimento_id = a.id
        WHERE a.phone = $1
        ORDER BY m.created_at DESC
        LIMIT $2
    """
    
    rows = await db.fetch_all(query, phone, limit)
    return [dict(row) for row in rows]


@router.get("/atendimentos/recent")
async def listar_atendimentos_recentes(limit: int = 10):
    """
    Lista atendimentos mais recentes com última mensagem
    """
    query = """
        SELECT 
            a.id, 
            a.phone, 
            a.razao_social, 
            a.status, 
            a.created_at,
            (
                SELECT content 
                FROM mensagens 
                WHERE atendimento_id = a.id 
                ORDER BY created_at DESC 
                LIMIT 1
            ) as ultima_mensagem
        FROM atendimentos a
        ORDER BY a.created_at DESC
        LIMIT $1
    """
    rows = await db.fetch_all(query, limit)
    return [dict(row) for row in rows]


@router.get("/atendimentos/{atendimento_id}")
async def get_atendimento(atendimento_id: str):
    """Retorna detalhes de um atendimento"""
    
    query = """
        SELECT * FROM atendimentos WHERE id = $1
    """
    row = await db.fetch_one(query, atendimento_id)
    
    if not row:
        raise HTTPException(status_code=404, detail="Atendimento não encontrado")
    
    return dict(row)


@router.get("/atendimentos/{atendimento_id}/mensagens")
async def get_mensagens(atendimento_id: str):
    """Retorna mensagens de um atendimento"""
    
    query = """
        SELECT id, sender, content, media_type, media_url, created_at
        FROM mensagens
        WHERE atendimento_id = $1
        ORDER BY created_at ASC
    """
    rows = await db.fetch_all(query, atendimento_id)
    
    # Zera contador de não lidas
    await db.execute("UPDATE atendimentos SET unread_count = 0 WHERE id = $1", atendimento_id)
    
    return [dict(row) for row in rows]


@router.post("/atendimentos/{atendimento_id}/mensagens")
async def enviar_mensagem(atendimento_id: str, request: SendMessageRequest):
    """Consultor envia mensagem para o cliente"""
    
    # 1. Busca detalhes do atendimento (para pegar o phone)
    atendimento = await get_atendimento(atendimento_id)
    phone = atendimento["phone"]
    
    # 2. Salva no banco de dados
    query = """
        INSERT INTO mensagens (atendimento_id, sender, content)
        VALUES ($1, 'consultant', $2)
        RETURNING id
    """
    await db.execute(query, atendimento_id, request.message)
    
    # 3. Encaminha para o WhatsApp Service
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{settings.whatsapp_service_url}/send-from-admin",
                json={
                    "phone": phone,
                    "message": request.message,
                    "consultorId": request.consultor_id
                }
            )
            if resp.status_code != 200:
                print(f"❌ Erro ao enviar para WhatsApp Service: {resp.text}")
                # Não explode aqui para não perder o registro no banco
    except Exception as e:
        print(f"❌ Falha de conexão com WhatsApp Service: {e}")

    return {"success": True}


@router.post("/atendimentos/{atendimento_id}/media")
async def salvar_mensagem_midia(atendimento_id: str, request: MediaMessageRequest):
    """
    Salva registro de mídia enviada pelo consultor no banco de dados.
    Chamado após o upload ser enviado com sucesso para o WhatsApp.
    """
    
    query = """
        INSERT INTO mensagens (atendimento_id, sender, content, media_type, media_url)
        VALUES ($1, 'consultant', $2, $3, $4)
        RETURNING id
    """
    result = await db.fetch_one(
        query, 
        atendimento_id, 
        request.content, 
        request.media_type,
        request.media_url
    )
    
    return {"success": True, "id": str(result["id"]) if result else None}


@router.post("/atendimentos/{atendimento_id}/assumir")
async def assumir_atendimento(atendimento_id: str, consultor_id: Optional[str] = None):
    """Consultor assume um atendimento"""
    
    print(f"🔵 [ASSUMIR] Iniciando - atendimento_id={atendimento_id}, consultor_id={consultor_id}")
    
    # 1. Busca o telefone antes de atualizar
    atendimento = await db.fetch_one(
        "SELECT phone, status FROM atendimentos WHERE id = $1", 
        atendimento_id
    )
    if not atendimento:
        print(f"❌ [ASSUMIR] Atendimento não encontrado: {atendimento_id}")
        raise HTTPException(status_code=404, detail="Atendimento não encontrado")
    
    phone = atendimento["phone"]
    status_anterior = atendimento["status"]
    print(f"🔵 [ASSUMIR] Encontrado - phone={phone}, status_atual={status_anterior}")
    
    # 2. Atualiza status e consultor_id no Banco de Dados
    if consultor_id:
        query = """
            UPDATE atendimentos
            SET status = 'human', consultor_id = $2, transferred_at = NOW()
            WHERE id = $1
        """
        result = await db.execute(query, atendimento_id, consultor_id)
    else:
        query = """
            UPDATE atendimentos
            SET status = 'human', transferred_at = NOW()
            WHERE id = $1
        """
        result = await db.execute(query, atendimento_id)
    print(f"✅ [ASSUMIR] UPDATE executado - result={result}")
    
    # 3. Verifica se a atualização foi bem-sucedida
    verificacao = await db.fetch_one(
        "SELECT status, consultor_id FROM atendimentos WHERE id = $1",
        atendimento_id
    )
    print(f"✅ [ASSUMIR] Verificação pós-UPDATE - status={verificacao['status']}, consultor_id={verificacao['consultor_id']}")
    
    # 4. Atualiza estado no Redis para o WhatsApp Service ignorar o bot
    await cache.set_state(phone, "TRANSFERRED")
    print(f"✅ [ASSUMIR] Redis atualizado - phone={phone}, state=TRANSFERRED")
    
    return {"success": True, "atendimento_id": atendimento_id, "new_status": verificacao['status'], "consultor_id": str(verificacao['consultor_id']) if verificacao['consultor_id'] else None}


@router.post("/atendimentos/{atendimento_id}/resolver")
async def resolver_atendimento(atendimento_id: str):
    """Marca atendimento como resolvido"""
    
    # Busca phone para limpar estado
    row = await db.fetch_one(
        "SELECT phone FROM atendimentos WHERE id = $1", 
        atendimento_id
    )
    
    if not row:
        raise HTTPException(status_code=404, detail="Atendimento não encontrado")
    
    phone = row["phone"]
    
    # Atualiza no banco
    await db.execute("""
        UPDATE atendimentos
        SET status = 'resolved', resolved_at = NOW()
        WHERE id = $1
    """, atendimento_id)
    
    # Limpa estado no Redis
    await cache.clear_session(phone)
    
    # Envia mensagem de encerramento
    from src.services.whatsapp import send_message
    await send_message(
        phone, 
        "✅ Seu atendimento foi concluído! Precisando, é só chamar. Obrigado! 🙏"
    )
    
    return {"success": True}


@router.post("/atendimentos/{atendimento_id}/release")
async def devolver_ao_bot(atendimento_id: str):
    """Devolve atendimento ao bot (sem finalizar)"""
    
    print(f"🔵 [RELEASE] Iniciando - atendimento_id={atendimento_id}")
    
    # Busca telefone
    row = await db.fetch_one(
        "SELECT phone FROM atendimentos WHERE id = $1", 
        atendimento_id
    )
    
    if not row:
        raise HTTPException(status_code=404, detail="Atendimento não encontrado")
    
    phone = row["phone"]
    print(f"🔵 [RELEASE] Encontrado - phone={phone}")
    
    # Volta status para 'bot'
    await db.execute("""
        UPDATE atendimentos
        SET status = 'bot', consultor_id = NULL
        WHERE id = $1
    """, atendimento_id)
    
    # Remove estado TRANSFERRED do Redis (volta para bot)
    await cache.clear_session(phone)
    print(f"✅ [RELEASE] Estado removido do Redis - phone={phone}")
    
    return {"success": True, "atendimento_id": atendimento_id}


# =========================================
# ENDPOINTS DE DESENVOLVIMENTO (FAKE PAYMENT)
# =========================================

@router.get("/dev/payments")
async def listar_pagamentos_pendentes():
    """
    Lista pagamentos pendentes (apenas em PAYMENT_MODE=fake)
    Útil para UI de simulação de pagamentos
    """
    from src.services.payment import get_pending_payments, get_payment_mode, PaymentMode
    
    mode = get_payment_mode()
    
    return {
        "payment_mode": mode.value,
        "payments": await get_pending_payments() if mode == PaymentMode.FAKE else []
    }


@router.post("/dev/simulate-payment")
async def simular_pagamento(phone: Optional[str] = None, payment_id: Optional[str] = None):
    """
    Simula aprovação de pagamento (apenas em PAYMENT_MODE=fake)
    
    Pode passar phone ou payment_id
    """
    from src.services.payment import simulate_payment_approval, get_payment_mode, PaymentMode
    
    mode = get_payment_mode()
    
    if mode != PaymentMode.FAKE:
        raise HTTPException(
            status_code=400, 
            detail=f"Simulação só disponível em PAYMENT_MODE=fake (atual: {mode.value})"
        )
    
    if not phone and not payment_id:
        raise HTTPException(status_code=400, detail="Informe phone ou payment_id")
    
    success = await simulate_payment_approval(phone=phone, payment_id=payment_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Pagamento não encontrado")
    
    return {"success": True, "message": "Pagamento simulado com sucesso"}


@router.delete("/admin/clients/{phone}")
@limiter.limit("5/minute")
async def delete_client_data(phone: str, request: Request):
    """
    LGPD: Direito ao Esquecimento (Art. 18, VI)
    Permite exclusão de todos os dados de um titular.
    Requer: Role Admin.
    """
    # 1. Verificar se cliente existe
    cliente = await db.fetch_one("SELECT id FROM atendimentos WHERE phone = $1 LIMIT 1", phone)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")
    
    # 2. Excluir mensagens (dados sensíveis)
    await db.execute("""
        DELETE FROM mensagens 
        WHERE atendimento_id IN (SELECT id FROM atendimentos WHERE phone = $1)
    """, phone)
    
    # 2.1 Excluir cache de consultas CNPJ (contém email, endereço)
    await db.execute("""
        DELETE FROM consultas_cnpj 
        WHERE cnpj IN (SELECT cnpj FROM atendimentos WHERE phone = $1)
    """, phone)
    
    # 3. Anonimizar atendimento (manter registro estatístico)
    await db.execute("""
        UPDATE atendimentos
        SET 
            phone = 'ANONYMOUS', 
            razao_social = 'DADO EXCLUÍDO (LGPD)',
            cnpj = NULL,
            status = 'resolved'
        WHERE phone = $1
    """, phone)
    
    return {"success": True, "message": "Dados do cliente excluídos conforme LGPD"}


# =========================================
# LGPD REQUESTS MANAGEMENT
# =========================================

@router.get("/admin/lgpd-requests")
async def list_lgpd_requests(
    status: Optional[str] = None,
    page: int = 1,
    limit: int = 20
):
    """
    Lista solicitações LGPD (pendentes e históricas).
    Admin only.
    """
    offset = (page - 1) * limit
    
    # Base query com JOIN para pegar nome do admin que processou
    base_query = """
        SELECT 
            lr.id, lr.phone, lr.request_type, lr.status,
            lr.requested_at, lr.processed_at, lr.rejection_reason,
            u.nome as processed_by_nome
        FROM lgpd_requests lr
        LEFT JOIN usuarios u ON lr.processed_by = u.id
    """
    
    params = []
    param_idx = 1
    
    if status:
        base_query += f" WHERE lr.status = ${param_idx}"
        params.append(status)
        param_idx += 1
    
    base_query += f" ORDER BY lr.requested_at DESC LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    params.extend([limit, offset])
    
    rows = await db.fetch_all(base_query, *params)
    
    # Count total
    count_query = "SELECT COUNT(*) FROM lgpd_requests"
    if status:
        count_query += f" WHERE status = $1"
        total = await db.fetch_one(count_query, status)
    else:
        total = await db.fetch_one(count_query)
    
    result = []
    for r in rows:
        result.append({
            "id": str(r["id"]),
            "phone": r["phone"],
            "request_type": r["request_type"],
            "status": r["status"],
            "requested_at": r["requested_at"].isoformat() if r["requested_at"] else None,
            "processed_at": r["processed_at"].isoformat() if r["processed_at"] else None,
            "processed_by_nome": r["processed_by_nome"],
            "rejection_reason": r["rejection_reason"]
        })
    
    return {
        "requests": result,
        "total": total[0] if total else 0,
        "pending_count": await get_pending_lgpd_count()
    }


async def get_pending_lgpd_count():
    """Retorna contagem de solicitações pendentes"""
    result = await db.fetch_one("SELECT COUNT(*) FROM lgpd_requests WHERE status = 'pending'")
    return result[0] if result else 0


class LGPDApproveRequest(BaseModel):
    admin_id: str


class LGPDRejectRequest(BaseModel):
    admin_id: str
    reason: str


@router.post("/admin/lgpd-requests/{request_id}/approve")
@limiter.limit("5/minute")
async def approve_lgpd_request(request_id: str, body: LGPDApproveRequest, request: Request):
    """
    Aprova solicitação LGPD e executa exclusão de dados.
    Envia confirmação ao cliente via WhatsApp.
    """
    # 1. Buscar solicitação
    lgpd_req = await db.fetch_one(
        "SELECT phone, status FROM lgpd_requests WHERE id = $1",
        request_id
    )
    
    if not lgpd_req:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada")
    
    if lgpd_req["status"] != "pending":
        raise HTTPException(status_code=400, detail="Solicitação já foi processada")
    
    phone = lgpd_req["phone"]
    
    # 2. Executar exclusão/anonimização
    await db.execute("""
        DELETE FROM mensagens 
        WHERE atendimento_id IN (SELECT id FROM atendimentos WHERE phone = $1)
    """, phone)
    
    # 2.1 Excluir cache de consultas CNPJ (contém email, endereço)
    await db.execute("""
        DELETE FROM consultas_cnpj 
        WHERE cnpj IN (SELECT cnpj FROM atendimentos WHERE phone = $1)
    """, phone)
    
    await db.execute("""
        UPDATE atendimentos
        SET 
            phone = 'ANONYMOUS', 
            razao_social = 'DADO EXCLUÍDO (LGPD)',
            cnpj = NULL,
            status = 'resolved'
        WHERE phone = $1
    """, phone)
    
    # 3. Atualizar status da solicitação
    await db.execute("""
        UPDATE lgpd_requests 
        SET status = 'approved', processed_at = NOW(), processed_by = $1::uuid
        WHERE id = $2
    """, body.admin_id, request_id)
    
    # 4. Enviar confirmação ao cliente via WhatsApp
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{settings.whatsapp_service_url}/send",
                json={
                    "phone": phone,
                    "message": "✅ Seus dados foram excluídos do nosso sistema conforme sua solicitação, em conformidade com a LGPD (Lei nº 13.709/2018, Art. 18). Agradecemos seu contato."
                },
                timeout=10
            )
    except Exception as e:
        print(f"Aviso: Não foi possível enviar confirmação WhatsApp: {e}")
    
    return {"success": True, "message": "Dados excluídos e cliente notificado"}


@router.post("/admin/lgpd-requests/{request_id}/reject")
@limiter.limit("5/minute")
async def reject_lgpd_request(request_id: str, body: LGPDRejectRequest, request: Request):
    """
    Rejeita solicitação LGPD com motivo.
    """
    # 1. Buscar solicitação
    lgpd_req = await db.fetch_one(
        "SELECT phone, status FROM lgpd_requests WHERE id = $1",
        request_id
    )
    
    if not lgpd_req:
        raise HTTPException(status_code=404, detail="Solicitação não encontrada")
    
    if lgpd_req["status"] != "pending":
        raise HTTPException(status_code=400, detail="Solicitação já foi processada")
    
    # 2. Atualizar status
    await db.execute("""
        UPDATE lgpd_requests 
        SET status = 'rejected', processed_at = NOW(), processed_by = $1::uuid, rejection_reason = $2
        WHERE id = $3
    """, body.admin_id, body.reason, request_id)
    
    return {"success": True, "message": "Solicitação rejeitada"}


@router.post("/admin/lgpd-requests")
async def create_lgpd_request(phone: str):
    """
    Cria nova solicitação LGPD (chamado pelo bot após confirmação do cliente).
    """
    # Verificar se já existe solicitação pendente para este telefone
    existing = await db.fetch_one(
        "SELECT id FROM lgpd_requests WHERE phone = $1 AND status = 'pending'",
        phone
    )
    
    if existing:
        return {"success": True, "message": "Solicitação já existe", "id": str(existing["id"])}
    
    result = await db.fetch_one("""
        INSERT INTO lgpd_requests (phone, request_type, status)
        VALUES ($1, 'exclusion', 'pending')
        RETURNING id
    """, phone)
    
    return {"success": True, "id": str(result["id"]) if result else None}


@router.get("/admin/audit")
async def get_audit_trail(
    page: int = 1,
    limit: int = 20,
    search: Optional[str] = None,
    status: Optional[str] = None,
    consultor_id: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None
):
    """
    Retorna histórico de atendimentos com informações do consultor.
    Para auditoria administrativa.
    """
    offset = (page - 1) * limit
    
    # Base query com JOIN para pegar dados do consultor
    base_query = """
        SELECT 
            a.id, a.phone, a.cnpj, a.razao_social, a.status,
            a.consultor_id, a.created_at, a.transferred_at, a.resolved_at,
            u.nome as consultor_nome, u.email as consultor_email,
            (SELECT COUNT(*) FROM mensagens m WHERE m.atendimento_id = a.id) as mensagens_count
        FROM atendimentos a
        LEFT JOIN usuarios u ON a.consultor_id = u.id
    """
    
    count_query = "SELECT COUNT(*) FROM atendimentos a LEFT JOIN usuarios u ON a.consultor_id = u.id"
    
    # Build WHERE clauses
    conditions = []
    params = []
    param_idx = 1
    
    if search:
        conditions.append(f"(a.phone ILIKE ${param_idx} OR a.cnpj ILIKE ${param_idx})")
        params.append(f"%{search}%")
        param_idx += 1
    
    if status:
        conditions.append(f"a.status = ${param_idx}")
        params.append(status)
        param_idx += 1
    
    if consultor_id:
        conditions.append(f"a.consultor_id = ${param_idx}::uuid")
        params.append(consultor_id)
        param_idx += 1
    
    if date_from:
        conditions.append(f"a.created_at >= ${param_idx}::date")
        params.append(date_from)
        param_idx += 1
    
    if date_to:
        conditions.append(f"a.created_at <= ${param_idx}::date + interval '1 day'")
        params.append(date_to)
        param_idx += 1
    
    # Apply conditions
    if conditions:
        where_clause = " WHERE " + " AND ".join(conditions)
        base_query += where_clause
        count_query += where_clause
    
    # Order and pagination
    base_query += f" ORDER BY a.created_at DESC LIMIT ${param_idx} OFFSET ${param_idx + 1}"
    params.extend([limit, offset])
    
    # Execute queries
    records = await db.fetch_all(base_query, *params)
    
    # Get total count (without limit/offset params)
    count_params = params[:-2] if len(params) >= 2 else []
    total_result = await db.fetch_one(count_query, *count_params)
    total = total_result[0] if total_result else 0
    
    # Format response
    result = []
    for r in records:
        result.append({
            "id": str(r["id"]),
            "phone": r["phone"],
            "cnpj": r["cnpj"],
            "razao_social": r["razao_social"],
            "status": r["status"],
            "consultor_id": str(r["consultor_id"]) if r["consultor_id"] else None,
            "consultor_nome": r["consultor_nome"],
            "consultor_email": r["consultor_email"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "transferred_at": r["transferred_at"].isoformat() if r["transferred_at"] else None,
            "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
            "mensagens_count": r["mensagens_count"]
        })
    
    return {
        "records": result,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": (total + limit - 1) // limit
    }


@router.get("/dev/payment-mode")
async def get_payment_mode_info():
    """Retorna o modo de pagamento atual"""
    from src.services.payment import get_payment_mode
    
    mode = get_payment_mode()
    
    return {
        "mode": mode.value,
        "description": {
            "fake": "Simulação completa - sem gateway real",
            "sandbox": "Mercado Pago Sandbox",
            "production": "Mercado Pago Produção"
        }.get(mode.value, "Desconhecido")
    }


# =========================================
# ENDPOINTS DE MÉTRICAS (DASHBOARD)
# =========================================

@router.get("/metrics/today")
async def get_today_metrics():
    """
    Retorna métricas gerais do dia para o dashboard
    """
    from datetime import datetime, timezone, timedelta
    
    # Data de hoje (início do dia em UTC)
    hoje = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    semana = hoje - timedelta(days=7)
    mes = hoje - timedelta(days=30)
    
    # Total de atendimentos hoje
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE created_at >= $1
    """, hoje)
    total_hoje = row['total'] if row else 0
    
    # Total esta semana
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE created_at >= $1
    """, semana)
    total_semana = row['total'] if row else 0
    
    # Total este mês
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE created_at >= $1
    """, mes)
    total_mes = row['total'] if row else 0
    
    # Aguardando humano (waiting)
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE status = 'waiting'
    """)
    aguardando = row['total'] if row else 0
    
    # Em atendimento
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE status = 'human'
    """)
    em_atendimento = row['total'] if row else 0
    
    # Resolvidos hoje
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE status = 'resolved' AND resolved_at >= $1
    """, hoje)
    resolvidos_hoje = row['total'] if row else 0
    
    # Novos clientes (primeiros atendimentos únicos do dia)
    row = await db.fetch_one("""
        SELECT COUNT(DISTINCT phone) as total FROM atendimentos 
        WHERE created_at >= $1
    """, hoje)
    novos = row['total'] if row else 0
    
    # Faturamento do dia (soma de pagamentos aprovados)
    row = await db.fetch_one("""
        SELECT COALESCE(SUM(valor_centavos), 0) as total FROM pagamentos 
        WHERE status = 'approved' AND created_at >= $1
    """, hoje)
    faturamento = row['total'] if row else 0
    
    # Faturamento do mês
    row = await db.fetch_one("""
        SELECT COALESCE(SUM(valor_centavos), 0) as total FROM pagamentos 
        WHERE status = 'approved' AND created_at >= $1
    """, mes)
    faturamento_mes = row['total'] if row else 0
    
    # Total de mensagens não lidas (para notificação global)
    # Soma de unread_count apenas de atendimentos que precisam de atenção humana
    row = await db.fetch_one("""
        SELECT SUM(unread_count) as total FROM atendimentos 
        WHERE status IN ('human', 'waiting')
    """)
    total_unread = row['total'] if row and row['total'] else 0

    return {
        "total_hoje": total_hoje or 0,
        "total_semana": total_semana or 0,
        "total_mes": total_mes or 0,
        "aguardando": aguardando or 0,
        "em_atendimento": em_atendimento or 0,
        "resolvidos_hoje": resolvidos_hoje or 0,
        "novos_clientes": novos or 0,
        "faturamento_centavos": faturamento,
        "faturamento_formatado": f"R$ {faturamento / 100:.2f}".replace(".", ","),
        "faturamento_mes_centavos": faturamento_mes,
        "faturamento_mes_formatado": f"R$ {faturamento_mes / 100:.2f}".replace(".", ","),
        "total_unread": total_unread
    }


@router.get("/metrics/consultor/{consultor_id}")
async def get_consultor_metrics(consultor_id: str):
    """
    Retorna métricas de um consultor específico
    """
    from datetime import datetime, timezone, timedelta
    
    hoje = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    semana = hoje - timedelta(days=7)
    mes = hoje - timedelta(days=30)
    
    # Atendimentos do consultor hoje
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE consultor_id = $1 AND created_at >= $2
    """, consultor_id, hoje)
    hoje_count = row['total'] if row else 0
    
    # Atendimentos esta semana
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE consultor_id = $1 AND created_at >= $2
    """, consultor_id, semana)
    semana_count = row['total'] if row else 0
    
    # Atendimentos este mês
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE consultor_id = $1 AND created_at >= $2
    """, consultor_id, mes)
    mes_count = row['total'] if row else 0
    
    # Em atendimento agora
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE consultor_id = $1 AND status = 'human'
    """, consultor_id)
    em_atendimento = row['total'] if row else 0
    
    # Resolvidos hoje
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE consultor_id = $1 AND status = 'resolved' AND resolved_at >= $2
    """, consultor_id, hoje)
    resolvidos_hoje = row['total'] if row else 0
    
    return {
        "consultor_id": consultor_id,
        "atendimentos_hoje": hoje_count or 0,
        "atendimentos_semana": semana_count or 0,
        "atendimentos_mes": mes_count or 0,
        "em_atendimento": em_atendimento or 0,
        "resolvidos_hoje": resolvidos_hoje or 0
    }


@router.get("/metrics/ranking")
async def get_consultores_ranking():
    """
    Retorna ranking de consultores por atendimentos
    """
    from datetime import datetime, timezone, timedelta
    
    mes = datetime.now(timezone.utc) - timedelta(days=30)
    
    rows = await db.fetch_all("""
        SELECT 
            u.id,
            u.nome,
            u.email,
            COUNT(a.id) as total_atendimentos,
            COUNT(CASE WHEN a.status = 'resolved' THEN 1 END) as resolvidos
        FROM usuarios u
        LEFT JOIN atendimentos a ON a.consultor_id = u.id AND a.created_at >= $1
        WHERE u.role = 'consultor' AND u.ativo = true
        GROUP BY u.id, u.nome, u.email
        ORDER BY total_atendimentos DESC
    """, mes)
    
    return [dict(row) for row in rows]


# =========================================
# ENDPOINTS DE AUTENTICAÇÃO (ADMIN)
# =========================================

class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/admin/login")
@limiter.limit("5/minute")
async def admin_login(request: Request, login_data: LoginRequest):
    """
    Valida credenciais do admin contra a tabela usuarios.
    Retorna dados do usuário se válido, ou erro 401.
    """
    import bcrypt
    
    # Busca usuário pelo email
    user = await db.fetch_one("""
        SELECT id, nome, email, senha_hash, role, ativo
        FROM usuarios
        WHERE email = $1
    """, login_data.email)
    
    if not user:
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    
    if not user["ativo"]:
        raise HTTPException(status_code=401, detail="Usuário desativado")
    
    # Verifica senha com bcrypt
    senha_hash = user["senha_hash"]
    
    try:
        password_bytes = login_data.password.encode('utf-8')
        hash_bytes = senha_hash.encode('utf-8')
        if not bcrypt.checkpw(password_bytes, hash_bytes):
            raise HTTPException(status_code=401, detail="Credenciais inválidas")
    except Exception:
        # Hash inválido no banco
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    
    # Retorna dados do usuário (sem a senha)
    return {
        "id": str(user["id"]),
        "nome": user["nome"],
        "email": user["email"],
        "role": user["role"] or "consultor"
    }

# =========================================
# WEBHOOKS ROUTER
# =========================================
router.include_router(webhooks.router, prefix="/webhooks", tags=["Webhooks"])
