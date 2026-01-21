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


# =========================================
# ENDPOINTS
# =========================================

@router.get("/atendimentos")
async def listar_atendimentos(status: Optional[str] = None):
    """Lista atendimentos (para painel admin)"""
    
    if status:
        query = """
            SELECT id, phone, cnpj, razao_social, status, created_at
            FROM atendimentos
            WHERE status = $1
            ORDER BY created_at DESC
            LIMIT 50
        """
        rows = await db.fetch_all(query, status)
    else:
        query = """
            SELECT id, phone, cnpj, razao_social, status, created_at
            FROM atendimentos
            ORDER BY created_at DESC
            LIMIT 50
        """
        rows = await db.fetch_all(query)
    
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
        SELECT id, sender, content, created_at
        FROM mensagens
        WHERE atendimento_id = $1
        ORDER BY created_at ASC
    """
    rows = await db.fetch_all(query, atendimento_id)
    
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
    
    # 2. Atualiza status no Banco de Dados
    # NOTA: consultor_id fica NULL por enquanto até implementar autenticação
    query = """
        UPDATE atendimentos
        SET status = 'human', transferred_at = NOW()
        WHERE id = $1
    """
    result = await db.execute(query, atendimento_id)
    print(f"✅ [ASSUMIR] UPDATE executado - result={result}")
    
    # 3. Verifica se a atualização foi bem-sucedida
    verificacao = await db.fetch_one(
        "SELECT status FROM atendimentos WHERE id = $1",
        atendimento_id
    )
    print(f"✅ [ASSUMIR] Verificação pós-UPDATE - status={verificacao['status']}")
    
    # 4. Atualiza estado no Redis para o WhatsApp Service ignorar o bot
    await cache.set_state(phone, "TRANSFERRED")
    print(f"✅ [ASSUMIR] Redis atualizado - phone={phone}, state=TRANSFERRED")
    
    return {"success": True, "atendimento_id": atendimento_id, "new_status": verificacao['status']}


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
    Retorna métricas do dia para o dashboard
    """
    from datetime import datetime, timezone
    
    # Data de hoje (início do dia em UTC)
    hoje = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Total de atendimentos hoje
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE created_at >= $1
    """, hoje)
    total_hoje = row['total'] if row else 0
    
    # Aguardando humano (waiting)
    row = await db.fetch_one("""
        SELECT COUNT(*) as total FROM atendimentos 
        WHERE status = 'waiting'
    """)
    aguardando = row['total'] if row else 0
    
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
    
    return {
        "total_hoje": total_hoje or 0,
        "aguardando": aguardando or 0,
        "novos_clientes": novos or 0,
        "faturamento_centavos": faturamento,
        "faturamento_formatado": f"R$ {faturamento / 100:.2f}".replace(".", ",")
    }


# =========================================
# ENDPOINTS DE AUTENTICAÇÃO (ADMIN)
# =========================================

class LoginRequest(BaseModel):
    email: str
    password: str


@router.post("/admin/login")
async def admin_login(request: LoginRequest):
    """
    Valida credenciais do admin contra a tabela usuarios.
    Retorna dados do usuário se válido, ou erro 401.
    """
    import bcrypt
    
    # Busca usuário pelo email
    user = await db.fetch_one("""
        SELECT id, nome, email, senha_hash, ativo
        FROM usuarios
        WHERE email = $1
    """, request.email)
    
    if not user:
        raise HTTPException(status_code=401, detail="Credenciais inválidas")
    
    if not user["ativo"]:
        raise HTTPException(status_code=401, detail="Usuário desativado")
    
    # Verifica senha com bcrypt
    senha_hash = user["senha_hash"]
    
    try:
        password_bytes = request.password.encode('utf-8')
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
        "email": user["email"]
    }

