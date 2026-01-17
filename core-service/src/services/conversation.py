"""
Serviço de Conversa - Máquina de Estados

Gerencia o fluxo de atendimento:
INITIAL → WAITING_CNPJ → WAITING_PAYMENT → WAITING_CREDENTIALS → PROCESSING → DELIVERED/TRANSFERRED
"""

from enum import Enum
from typing import Optional

from src import database as db
from src import redis_client as cache
from src.services.whatsapp import send_message
from src.services.cnpj import consultar_cnpj
from src.services.transbordo import check_needs_human, transfer_to_human


class State(str, Enum):
    """Estados possíveis da conversa"""
    INITIAL = "INITIAL"
    WAITING_CNPJ = "WAITING_CNPJ"
    WAITING_PAYMENT = "WAITING_PAYMENT"
    WAITING_CREDENTIALS = "WAITING_CREDENTIALS"
    PROCESSING = "PROCESSING"
    DELIVERED = "DELIVERED"
    TRANSFERRED = "TRANSFERRED"


async def process_message(phone: str, message: str) -> Optional[str]:
    """
    Processa mensagem recebida e retorna resposta
    """
    # Busca estado atual
    state = await cache.get_state(phone)
    session = await cache.get_session_data(phone)
    
    print(f"📨 [{phone}] Estado: {state} | Msg: {message[:50]}...")
    
    # Se não tem estado, é uma nova conversa
    if not state:
        await handle_initial(phone, message)
    
    # Busca o atendimento_id (pode ter sido criado agora no handle_initial)
    row = await db.fetch_one(
        "SELECT id FROM atendimentos WHERE phone = $1 ORDER BY created_at DESC LIMIT 1",
        phone
    )
    if row:
        atendimento_id = row["id"]
        # Salva a mensagem recebida do usuário
        await db.execute(
            "INSERT INTO mensagens (atendimento_id, sender, content) VALUES ($1, 'user', $2)",
            atendimento_id, message
        )
    
    if not state:
        return "Atendimento iniciado" # Retorno simples pois handle_initial já respondeu
    
    # Verifica se usuário pediu transbordo humano (Global Interceptor)
    from src.services.transbordo import check_message_needs_human, transfer_to_human
    
    if await check_message_needs_human(message) and state != State.TRANSFERRED:
        return await transfer_to_human(phone, "Solicitado pelo cliente via chat")
    
    # Roteamento por estado
    handlers = {
        State.INITIAL: handle_initial,
        State.WAITING_CNPJ: handle_waiting_cnpj,
        State.WAITING_PAYMENT: handle_waiting_payment,
        State.WAITING_CREDENTIALS: handle_waiting_credentials,
        State.PROCESSING: handle_processing,
    }
    
    handler = handlers.get(state, handle_initial)
    return await handler(phone, message, session)


async def handle_initial(phone: str, message: str, session: dict = None) -> str:
    """Estado inicial - apresenta o bot e pede CNPJ"""
    
    # Cria registro de atendimento
    await db.execute("""
        INSERT INTO atendimentos (phone, status)
        VALUES ($1, 'bot')
        ON CONFLICT DO NOTHING
    """, phone)
    
    # Salva estado
    await cache.set_state(phone, State.WAITING_CNPJ)
    
    response = (
        "👋 *Olá! Sou o assistente do Balcão MEI.*\n\n"
        "Posso verificar a situação do seu CNPJ, gerar guias DAS "
        "e ajudar com pendências fiscais.\n\n"
        "📝 Para começar, digite seu *CNPJ* (só os números):"
    )
    
    await send_message(phone, response)
    return response


async def handle_waiting_cnpj(phone: str, message: str, session: dict) -> str:
    """Aguardando CNPJ - valida e consulta"""
    
    # Extrai números do CNPJ
    cnpj = "".join(filter(str.isdigit, message))
    
    # Valida tamanho
    if len(cnpj) != 14:
        response = (
            "❌ CNPJ inválido. Por favor, digite os *14 números* do CNPJ.\n\n"
            "Exemplo: 12345678000199"
        )
        await send_message(phone, response)
        return response
    
    # Consulta CNPJ na API
    await send_message(phone, "🔍 Consultando CNPJ na Receita Federal...")
    
    dados = await consultar_cnpj(cnpj)
    
    if not dados or dados.get("status") == "ERROR":
        response = (
            "❌ Não consegui encontrar esse CNPJ. "
            "Verifique se digitou corretamente e tente novamente."
        )
        await send_message(phone, response)
        return response
    
    # Salva dados na sessão
    razao_social = dados.get("nome", "Empresa")
    situacao = dados.get("situacao", "ATIVA")
    
    await cache.set_session_data(phone, {
        "cnpj": cnpj,
        "razao_social": razao_social,
        "situacao": situacao
    })
    
    # Atualiza atendimento no banco
    await db.execute("""
        UPDATE atendimentos
        SET cnpj = $1, razao_social = $2
        WHERE phone = $3 AND status = 'bot'
    """, cnpj, razao_social, phone)
    
    # Verifica se precisa de transbordo direto
    if await check_needs_human(situacao, dados):
        return await transfer_to_human(phone, f"Situação: {situacao}")
    
    # Muda para aguardar pagamento
    await cache.set_state(phone, State.WAITING_PAYMENT)
    
    response = (
        f"✅ *CNPJ encontrado!*\n\n"
        f"📋 *Razão Social:* {razao_social}\n"
        f"📊 *Situação:* {situacao}\n\n"
        f"Para fazer uma análise completa do seu MEI e gerar guias pendentes, "
        f"cobramos uma taxa única de *R$ 30,00*.\n\n"
        f"💳 Deseja continuar? Responda *SIM* para gerar o Pix."
    )
    
    await send_message(phone, response)
    return response


async def handle_waiting_payment(phone: str, message: str, session: dict) -> str:
    """Aguardando confirmação para gerar pagamento"""
    
    msg_lower = message.lower().strip()
    
    # Verificar afirmação
    afirmativo = any(word in msg_lower for word in ["sim", "ok", "quero", "pode", "gerar", "pagar"])
    
    if not afirmativo:
        response = (
            "Sem problemas! Quando quiser continuar, é só me chamar novamente. 👋"
        )
        await cache.clear_session(phone)
        await send_message(phone, response)
        return response
    
    # Gera pagamento Pix
    from src.services.payment import create_pix_payment
    
    await send_message(phone, "💳 Gerando Pix...")
    
    pix_data = await create_pix_payment(phone, session.get("cnpj", ""))
    
    if not pix_data:
        response = (
            "❌ Ocorreu um erro ao gerar o pagamento. "
            "Por favor, tente novamente em alguns instantes."
        )
        await send_message(phone, response)
        return response
    
    response = (
        "✅ *Pix gerado com sucesso!*\n\n"
        f"💰 *Valor:* R$ 30,00\n\n"
        f"📋 *Pix Copia e Cola:*\n"
        f"```{pix_data['copia_cola']}```\n\n"
        "⏳ Assim que eu confirmar o pagamento, seguimos com a análise!"
    )
    
    await send_message(phone, response)
    return response


async def handle_waiting_credentials(phone: str, message: str, session: dict) -> str:
    """Aguardando código de acesso do Simples Nacional"""
    
    # TODO: Implementar validação do código
    # Por enquanto, simula processamento
    
    await cache.set_session_data(phone, {**session, "codigo_acesso": message})
    await cache.set_state(phone, State.PROCESSING)
    
    response = (
        "✅ Código recebido!\n\n"
        "🔄 Estou acessando o portal do Simples Nacional...\n"
        "Isso pode levar alguns segundos."
    )
    
    await send_message(phone, response)
    
    # TODO: Iniciar automação assíncrona
    # Por enquanto, simula entrega
    await handle_processing(phone, "", session)
    
    return response


async def handle_processing(phone: str, message: str, session: dict) -> str:
    """Em processamento - aguardando automação"""
    
    # TODO: Implementar automação real com Playwright
    # Por enquanto, simula entrega com sucesso
    
    await cache.set_state(phone, State.DELIVERED)
    
    response = (
        "✅ *Análise concluída!*\n\n"
        "📊 Seu MEI está em dia! Não encontrei pendências.\n\n"
        "Se precisar de ajuda futura, é só me chamar! 👋🏼"
    )
    
    await send_message(phone, response)
    
    # Marca atendimento como resolvido
    await db.execute("""
        UPDATE atendimentos
        SET status = 'resolved', resolved_at = NOW()
        WHERE phone = $1 AND status = 'bot'
    """, phone)
    
    await cache.clear_session(phone)
    
    return response
