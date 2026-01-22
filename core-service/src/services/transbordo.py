"""
Serviço de Transbordo Humano

Detecta quando precisa de humano e transfere o atendimento
"""

from typing import Optional

from src import database as db
from src import redis_client as cache
from src.services.whatsapp import send_message


# Gatilhos que acionam transbordo automático
TRANSBORDO_TRIGGERS = {
    # Situações do CNPJ
    "situacoes": ["inapta", "baixada", "suspensa", "nula"],
    
    # Palavras-chave na mensagem
    "keywords": [
        "dívida ativa",
        "divida ativa", 
        "parcelamento",
        "exclusão",
        "exclusao",
        "desenquadramento",
        "falar com humano",
        "atendente",
        "pessoa real",
    ]
}


async def check_needs_human(situacao: str, dados: dict) -> bool:
    """
    Verifica se o caso precisa de atendimento humano
    """
    situacao_lower = situacao.lower()
    
    # Verifica situação cadastral
    for trigger in TRANSBORDO_TRIGGERS["situacoes"]:
        if trigger in situacao_lower:
            # EXCEÇÃO: Se for INAPTA mas for MEI, permite continuar
            if trigger == "inapta" and dados.get("opcao_pelo_mei") is True:
                continue
                
            return True
    
    return False


async def check_message_needs_human(message: str) -> bool:
    """
    Verifica se a mensagem do cliente indica necessidade de humano
    """
    message_lower = message.lower()
    
    for keyword in TRANSBORDO_TRIGGERS["keywords"]:
        if keyword in message_lower:
            return True
    
    return False


async def transfer_to_human(phone: str, reason: str) -> str:
    """
    Executa transferência para atendimento humano
    """
    
    # 1. Atualiza estado no Redis
    await cache.set_state(phone, "TRANSFERRED", ttl=86400)  # 24h
    
    # 2. Atualiza no banco de dados
    await db.execute("""
        UPDATE atendimentos
        SET status = 'waiting',
            transfer_reason = $1,
            transferred_at = NOW()
        WHERE phone = $2 AND status = 'bot'
    """, reason, phone)
    
    # 3. Envia mensagem para o cliente
    response = (
        "⚠️ *Atenção*\n\n"
        "Identifiquei que seu caso precisa de uma análise mais detalhada "
        "por um de nossos especialistas.\n\n"
        "👨‍💼 Um consultor vai te atender em instantes. "
        "Por favor, aguarde aqui mesmo neste chat."
    )
    
    await send_message(phone, response)
    
    # TODO: Enviar notificação para consultores via WebSocket/Email
    print(f"🔔 TRANSBORDO: {phone} - Motivo: {reason}")
    
    return response
