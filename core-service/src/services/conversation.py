"""
Serviço de Conversa - Máquina de Estados (v2)

Fluxo:
- MEI: INITIAL → WAITING_CNPJ → WAITING_PAYMENT → SERVICE_MENU → (DAS ou TRANSBORDO)
- Não MEI: INITIAL → WAITING_CNPJ → OFFER_HUMAN → WAITING_PAYMENT_HUMAN → TRANSFERRED
"""

from enum import Enum
from typing import Optional

from src import database as db
from src import redis_client as cache
from src.services.whatsapp import send_message
from src.services.cnpj import consultar_cnpj, is_mei
from src.services.transbordo import check_needs_human, transfer_to_human


class State(str, Enum):
    """Estados possíveis da conversa"""
    INITIAL = "INITIAL"
    WAITING_CNPJ = "WAITING_CNPJ"
    WAITING_PAYMENT = "WAITING_PAYMENT"          # MEI aguardando pagar
    OFFER_HUMAN = "OFFER_HUMAN"                  # Não-MEI, oferece consultor
    WAITING_PAYMENT_HUMAN = "WAITING_PAYMENT_HUMAN"  # Não-MEI pagando
    SERVICE_MENU = "SERVICE_MENU"                # Menu de serviços (MEI pós-pagamento)
    WAITING_DAS_CODE = "WAITING_DAS_CODE"        # Aguardando código Simples
    GENERATING_DAS = "GENERATING_DAS"            # Playwright gerando DAS
    TRANSFERRED = "TRANSFERRED"                  # Com consultor humano
    RESOLVED = "RESOLVED"                        # Encerrado
    AWAITING_LGPD_CONFIRM = "AWAITING_LGPD_CONFIRM"  # Aguardando confirmação LGPD


# Frases que indicam solicitação LGPD
LGPD_PHRASES = [
    "excluir dados", "excluir meus dados",
    "apagar dados", "apagar meus dados",
    "deletar dados", "deletar meus dados",
    "remover dados", "remover meus dados",
    "direito ao esquecimento",
    "lgpd", "lei de proteção de dados",
    "não quero mais meus dados", "nao quero mais meus dados",
    "sair do sistema", "me tirar do sistema",
    "deletar meu cadastro", "excluir meu cadastro",
    "quero ser esquecido", "me esqueçam", "me esquecam"
]


# Menu de serviços
MENU_SERVICOS = """
📋 *Menu de Serviços*

1️⃣ Emitir DAS (boleto mensal)
2️⃣ Fazer DASN (declaração anual)
3️⃣ Emitir Nota Fiscal
4️⃣ Regularizar CNPJ
5️⃣ Transformar MEI em ME
6️⃣ Outro assunto

0️⃣ Encerrar atendimento

_Digite o número da opção:_
"""

MENU_SERVICOS_SEM_DAS = """
📋 *Posso ajudar com mais alguma coisa?*

2️⃣ Fazer DASN (declaração anual)
3️⃣ Emitir Nota Fiscal
4️⃣ Regularizar CNPJ
5️⃣ Transformar MEI em ME
6️⃣ Outro assunto

0️⃣ Encerrar atendimento

_Digite o número da opção:_
"""


async def process_message(
    phone: str,
    message: str,
    media_type: str | None = None,
    media_url: str | None = None
) -> Optional[str]:
    """
    Processa mensagem recebida e retorna resposta
    """
    # Busca estado atual
    state = await cache.get_state(phone)
    session = await cache.get_session_data(phone) or {}
    
    print(f"📨 [{phone}] Estado: {state} | Msg: {message[:50]}...")
    
    # --- DEEP SCENARIO: PROTEÇÃO ÁUDIO ---
    if media_type in ["audio", "ptt"] and state not in [State.TRANSFERRED, State.RESOLVED]:
        response = "🔇 Desculpe, ainda não consigo ouvir áudios. Poderia escrever sua dúvida?"
        await send_message(phone, response)
        return response
    
    # Se não tem estado, é uma nova conversa
    if not state:
        await handle_initial(phone, message)
    
    # Busca o atendimento_id
    row = await db.fetch_one(
        "SELECT id, status FROM atendimentos WHERE phone = $1 ORDER BY created_at DESC LIMIT 1",
        phone
    )
    if row:
        atendimento_id = row["id"]
        status_atual = row["status"]
        print(f"📝 [DB] Salvando mensagem para {phone} (ID: {atendimento_id}, Status: {status_atual})")
        # Salva mensagem e incrementa contador de não lidas
        await db.execute("""
            WITH msg_insert AS (
                INSERT INTO mensagens (atendimento_id, sender, content, media_type, media_url) 
                VALUES ($1, 'user', $2, $3, $4)
            )
            UPDATE atendimentos 
            SET unread_count = COALESCE(unread_count, 0) + 1, updated_at = NOW()
            WHERE id = $1
        """, atendimento_id, message, media_type, media_url)
    else:
        print(f"❌ [DB] ERRO: Atendimento não encontrado para {phone} ao salvar mensagem!")
    
    if not state:
        return "Atendimento iniciado"
    
    # ========== COMANDOS GLOBAIS ==========
    msg_lower = message.lower().strip()
    
    # LGPD - Detecção de solicitação de exclusão
    if state == State.AWAITING_LGPD_CONFIRM:
        # Aguardando confirmação
        if msg_lower == "confirmar":
            # Registra solicitação no banco
            import httpx
            from src.config import settings
            try:
                async with httpx.AsyncClient() as client:
                    await client.post(
                        f"http://localhost:8000/api/admin/lgpd-requests",
                        params={"phone": phone}
                    )
            except Exception as e:
                print(f"Erro ao registrar LGPD: {e}")
            
            response = (
                "✅ *Solicitação registrada com sucesso!*\n\n"
                "Sua solicitação de exclusão de dados foi recebida conforme a LGPD (Lei nº 13.709/2018).\n\n"
                "Um administrador irá processá-la em até 15 dias úteis.\n"
                "Você receberá uma confirmação quando seus dados forem excluídos.\n\n"
                "Agradecemos seu contato! 🙏"
            )
            await cache.set_state(phone, State.RESOLVED)
            await send_message(phone, response)
            return response
        elif msg_lower in ["cancelar", "não", "nao", "voltar"]:
            response = (
                "❌ Solicitação cancelada.\n\n"
                "Seus dados permanecem em nosso sistema. "
                "Se precisar de algo mais, estou à disposição!"
            )
            # Volta ao estado anterior (menu ou inicial)
            await cache.set_state(phone, State.SERVICE_MENU)
            await send_message(phone, response)
            return response
    
    # Detecta frases LGPD
    if any(phrase in msg_lower for phrase in LGPD_PHRASES):
        response = (
            "🛡️ *Solicitação LGPD - Exclusão de Dados*\n\n"
            "Você está solicitando a exclusão de todos os seus dados do nosso sistema, "
            "conforme o Direito ao Esquecimento (LGPD Art. 18, VI).\n\n"
            "⚠️ *Atenção:* Esta ação é irreversível. Todos os seus dados pessoais, "
            "mensagens e histórico serão permanentemente excluídos.\n\n"
            "Para confirmar, digite *CONFIRMAR*\n"
            "Para cancelar, digite *CANCELAR*"
        )
        await cache.set_state(phone, State.AWAITING_LGPD_CONFIRM)
        await send_message(phone, response)
        return response
    
    # Transbordo humano
    from src.services.transbordo import check_message_needs_human
    if await check_message_needs_human(message) and state != State.TRANSFERRED:
        return await transfer_to_human(phone, "Solicitado pelo cliente via chat")
    
    # Reiniciar conversa (novo CNPJ)
    if msg_lower in ["reiniciar", "novo cnpj", "recomeçar", "voltar ao inicio"]:
        await cache.clear_session(phone)
        response = (
            "🔄 *Conversa reiniciada!*\n\n"
            "📝 Digite seu *CNPJ* para começar:"
        )
        await cache.set_state(phone, State.WAITING_CNPJ)
        await send_message(phone, response)
        return response
    
    # Voltar ao menu (se já pagou)
    if msg_lower in ["voltar", "menu", "opcoes", "opções"] and state not in [State.WAITING_CNPJ, State.WAITING_PAYMENT, State.OFFER_HUMAN]:
        session = await cache.get_session_data(phone) or {}
        eh_mei = session.get("eh_mei", "false") == "true"
        
        if eh_mei:
            await cache.set_state(phone, State.SERVICE_MENU)
            response = "📋 *Voltando ao menu...*\n\n" + MENU_SERVICOS
            await send_message(phone, response)
            return response
    
    # ========== FIM COMANDOS GLOBAIS ==========
    
    # Roteamento por estado
    handlers = {
        State.INITIAL: handle_initial,
        State.WAITING_CNPJ: handle_waiting_cnpj,
        State.WAITING_PAYMENT: handle_waiting_payment,
        State.OFFER_HUMAN: handle_offer_human,
        State.WAITING_PAYMENT_HUMAN: handle_waiting_payment_human,
        State.SERVICE_MENU: handle_service_menu,
        State.WAITING_DAS_CODE: handle_waiting_das_code,
        State.GENERATING_DAS: handle_generating_das,
        State.TRANSFERRED: handle_transferred,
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
    
    await cache.set_state(phone, State.WAITING_CNPJ)
    
    response = (
        "👋 *Olá! Sou o assistente virtual do Balcão de Atendimento Virtual ao MEI.*\n\n"
        "Comigo você resolve tudo do seu MEI sem burocracia:\n"
        "✅ Emitir DAS (Boleto)\n"
        "✅ Declaração Anual\n"
        "✅ Regularizar Pendências\n\n"
        "📝 Para começar, digite seu *CNPJ* (somente números):"
    )
    
    await send_message(phone, response)
    return response


async def handle_waiting_cnpj(phone: str, message: str, session: dict) -> str:
    """Aguardando CNPJ - valida e verifica se é MEI"""
    
    cnpj = "".join(filter(str.isdigit, message))
    
    if len(cnpj) != 14:
        response = (
            "❌ CNPJ inválido. Por favor, digite os *14 números* do CNPJ.\n\n"
            "Exemplo: 12345678000199"
        )
        await send_message(phone, response)
        return response
    
    await send_message(phone, "🔍 Consultando CNPJ na Receita Federal...")
    
    dados = await consultar_cnpj(cnpj)
    
    if not dados or dados.get("status") == "ERROR":
        response = (
            "❌ Não consegui encontrar esse CNPJ. "
            "Verifique se digitou corretamente e tente novamente."
        )
        await send_message(phone, response)
        return response
    
    # Salva dados na sessão (dados completos para NFS-e)
    razao_social = dados.get("nome", "Empresa")
    situacao = dados.get("situacao", "ATIVA")
    eh_mei = dados.get("opcao_pelo_mei", False)
    
    await cache.set_session_data(phone, {
        "cnpj": cnpj,
        "razao_social": razao_social,
        "situacao": situacao,
        "eh_mei": "true" if eh_mei else "false",  # Redis não aceita bool
        # Dados para NFS-e
        "email": dados.get("email") or "",
        "logradouro": dados.get("logradouro") or "",
        "numero": dados.get("numero") or "",
        "complemento": dados.get("complemento") or "",
        "bairro": dados.get("bairro") or "",
        "cep": dados.get("cep") or "",
        "municipio": dados.get("municipio") or "",
        "uf": dados.get("uf") or "",
    })
    
    # Atualiza atendimento no banco
    await db.execute("""
        UPDATE atendimentos
        SET cnpj = $1, razao_social = $2
        WHERE phone = $3 AND status = 'bot'
    """, cnpj, razao_social, phone)
    
    # Verifica se precisa de transbordo direto (situação irregular)
    if await check_needs_human(situacao, dados):
        return await transfer_to_human(phone, f"Situação: {situacao}")
    
    # Bifurcação: MEI ou não?
    if eh_mei:
        # É MEI - segue fluxo normal
        await cache.set_state(phone, State.WAITING_PAYMENT)
        
        from src.config import settings
        valor_reais = settings.atendimento_valor / 100
        
        response = (
            f"✅ *{razao_social}*\n"
            f"📍 {dados.get('municipio', '')}/{dados.get('uf', '')}\n"
            f"📊 Situação: {situacao}\n\n"
            f"✅ Confirmei que você é *optante do Simples Nacional (MEI)*\n\n"
            f"💳 Para continuar, precisamos de um pagamento de *R$ {valor_reais:.2f}*.\n"
            f"Deseja prosseguir? (Sim/Não)"
        )
    else:
        # NÃO é MEI - oferece consultor
        await cache.set_state(phone, State.OFFER_HUMAN)
        
        from src.config import settings
        valor_reais = settings.atendimento_valor / 100
        
        response = (
            f"⚠️ *{razao_social}*\n"
            f"📍 {dados.get('municipio', '')}/{dados.get('uf', '')}\n\n"
            f"Verifiquei que este CNPJ *não é optante do Simples Nacional (MEI)*.\n"
            f"Isso significa que você não é MEI ou está desenquadrado.\n\n"
            f"👨‍💼 Nosso contador pode ajudar com:\n"
            f"• Regularização do CNPJ\n"
            f"• Enquadramento no Simples Nacional\n"
            f"• Orientação fiscal personalizada\n\n"
            f"O atendimento custa *R$ {valor_reais:.2f}*.\n"
            f"Deseja falar com um contador? (Sim/Não)"
        )
    
    await send_message(phone, response)
    return response


async def handle_offer_human(phone: str, message: str, session: dict) -> str:
    """Não-MEI decidindo se quer pagar por consultor"""
    
    msg_lower = message.lower().strip()
    afirmativo = any(word in msg_lower for word in ["sim", "ok", "quero", "pode"])
    
    if not afirmativo:
        response = "Sem problemas! Quando precisar, é só me chamar. 👋"
        await cache.clear_session(phone)
        await send_message(phone, response)
        return response
    
    # Aceita - vai para pagamento (depois transbordo)
    await cache.set_state(phone, State.WAITING_PAYMENT_HUMAN)
    
    from src.services.asaas import AsaasService
    from src.config import settings
    asaas = AsaasService()
    
    await send_message(phone, "💳 Gerando Pix com Asaas...")
    
    # 1. Cria/Busca Cliente com dados completos para NFS-e
    cnpj = session.get("cnpj", "")
    customer = await asaas.create_customer(
        name=session.get("razao_social", "Cliente"),
        cpf=cnpj,
        phone=phone,
        email=session.get("email") or None,
        address=session.get("logradouro") or None,
        address_number=session.get("numero") or None,
        complement=session.get("complemento") or None,
        province=session.get("bairro") or None,
        postal_code=session.get("cep") or None,
    )
    
    if not customer:
        response = "❌ Erro ao criar cadastro. Tente novamente."
        await send_message(phone, response)
        return response
        
    # 2. Gera Cobrança Pix
    charge = await asaas.create_pix_charge(
        customer_id=customer["id"],
        value=float(settings.atendimento_valor) / 100, # Centavos para Reais
        description="Consultoria MEI",
        external_ref=phone
    )
    
    if not charge:
        response = "❌ Erro ao gerar cobrança. Tente novamente."
        await send_message(phone, response)
        return response
        
    # 3. Obtém Payload Pix
    pix_qr = await asaas.get_pix_qrcode(charge["id"])
    
    if not pix_qr:
        response = "❌ Erro ao obter QR Code. Tente novamente."
        await send_message(phone, response)
        return response
    
    response_intro = (
        "✅ *Pix gerado com sucesso!*\n\n"
        f"💰 *Valor:* R$ {charge['value']:.2f}\n\n"
        "📋 *Copie o código abaixo e cole no seu banco:* 👇"
    )
    await send_message(phone, response_intro)
    
    # Mensagem separada só com o código
    await send_message(phone, pix_qr['payload'])
    
    # Salva no banco para métricas
    try:
        # Busca ID do atendimento
        row = await db.fetch_one(
            "SELECT id FROM atendimentos WHERE phone = $1 AND status = 'bot' ORDER BY created_at DESC LIMIT 1",
            phone
        )
        if row:
            atendimento_id = row["id"]
            # Insere pagamento pendente
            await db.execute("""
                INSERT INTO pagamentos (atendimento_id, external_id, valor_centavos, pix_copia_cola, status)
                VALUES ($1, $2, $3, $4, 'pending')
            """, atendimento_id, charge["id"], int(charge["value"] * 100), pix_qr['payload'])
            print(f"✅ Pagamento Asaas salvo no banco: {charge['id']}")
            # Pagamento será confirmado via webhook do Asaas quando o cliente pagar
            
    except Exception as e:
        print(f"❌ Erro ao salvar pagamento no banco: {e}")

    await send_message(phone, "⏳ Após o pagamento, um contador entrará em contato!")
    return response_intro


async def handle_waiting_payment_human(phone: str, message: str, session: dict) -> str:
    """Não-MEI pagou, agora transbordo"""
    # Este estado é ativado pelo webhook de pagamento
    # Por enquanto, apenas responde que está aguardando
    response = "⏳ Estou aguardando a confirmação do pagamento..."
    await send_message(phone, response)
    return response


async def handle_waiting_payment(phone: str, message: str, session: dict) -> str:
    """MEI confirmando pagamento"""
    
    msg_lower = message.lower().strip()
    
    # --- DEEP SCENARIO: HESITAÇÃO / PROVA SOCIAL ---
    hesitacao_keywords = ["seguro", "golpe", "caro", "dinheiro", "confiável", "confiavel", "medo", "fraude"]
    if any(word in msg_lower for word in hesitacao_keywords):
        response = (
            "Pode ficar tranquilo! 🛡️\n\n"
            "Somos o *Balcão de Atendimento Virtual ao MEI* da Meizuum, especializados em regularizar MEIs.\n"
            "O valor é simbólico apenas para cobrir custos do sistema e garantir que você tenha suporte real.\n\n"
            "Podemos prosseguir? Digite *SIM*."
        )
        await send_message(phone, response)
        return response
    
    afirmativo = any(word in msg_lower for word in ["sim", "ok", "quero", "pode", "gerar", "pagar"])
    
    if not afirmativo:
        response = "Sem problemas! Quando quiser continuar, é só me chamar. 👋"
        await cache.clear_session(phone)
        await send_message(phone, response)
        return response
    
    from src.services.asaas import AsaasService
    from src.config import settings
    asaas = AsaasService()
    
    await send_message(phone, "💳 Gerando Pix com Asaas...")
    
    # 1. Cria/Busca Cliente com dados completos para NFS-e
    cnpj = session.get("cnpj", "")
    customer = await asaas.create_customer(
        name=session.get("razao_social", "Cliente MEI"),
        cpf=cnpj,
        phone=phone,
        email=session.get("email") or None,
        address=session.get("logradouro") or None,
        address_number=session.get("numero") or None,
        complement=session.get("complemento") or None,
        province=session.get("bairro") or None,
        postal_code=session.get("cep") or None,
    )
    
    if not customer:
        response = "❌ Erro ao criar cadastro no Asaas. Tente novamente."
        await send_message(phone, response)
        return response
        
    # 2. Gera Cobrança Pix
    charge = await asaas.create_pix_charge(
        customer_id=customer["id"],
        value=float(settings.atendimento_valor) / 100, # Centavos para Reais
        description="Atendimento MEI",
        external_ref=phone
    )
    
    if not charge:
        response = "❌ Erro ao gerar cobrança. Tente novamente."
        await send_message(phone, response)
        return response
    
    # 3. Obtém Payload Pix
    pix_qr = await asaas.get_pix_qrcode(charge["id"])
    
    if not pix_qr:
        response = "❌ Erro ao obter QR Code. Tente novamente."
        await send_message(phone, response)
        return response
    
    response_intro = (
        "✅ *Pix gerado com sucesso!*\n\n"
        f"💰 *Valor:* R$ {charge['value']:.2f}\n\n"
        "📋 *Copie o código abaixo e cole no seu banco:* 👇"
    )
    await send_message(phone, response_intro)

    # Mensagem separada só com o código
    await send_message(phone, pix_qr['payload'])
    
    # Salva no banco para métricas
    try:
        # Busca ID do atendimento
        row = await db.fetch_one(
            "SELECT id FROM atendimentos WHERE phone = $1 AND status = 'bot' ORDER BY created_at DESC LIMIT 1",
            phone
        )
        if row:
            atendimento_id = row["id"]
            # Insere pagamento pendente
            await db.execute("""
                INSERT INTO pagamentos (atendimento_id, external_id, valor_centavos, pix_copia_cola, status)
                VALUES ($1, $2, $3, $4, 'pending')
            """, atendimento_id, charge["id"], int(charge["value"] * 100), pix_qr['payload'])
            print(f"✅ Pagamento Asaas salvo no banco: {charge['id']}")
            # Pagamento será confirmado via webhook do Asaas quando o cliente pagar

    except Exception as e:
        print(f"❌ Erro ao salvar pagamento no banco: {e}")

    await send_message(phone, "⏳ Assim que eu confirmar o pagamento, te mostro o menu de serviços!")
    return response_intro


async def handle_service_menu(phone: str, message: str, session: dict) -> str:
    """Menu de serviços pós-pagamento (MEI)"""
    
    msg = message.strip()
    
    # Mapeamento de linguagem natural para opções
    msg_lower = msg.lower()
    if "das" in msg_lower or "boleto" in msg_lower:
        msg = "1"
    elif "nota" in msg_lower or "fiscal" in msg_lower:
        msg = "3"
    
    # Opção 0 - Encerrar
    if msg == "0":
        response = "Obrigado por usar o Balcão MEI! Até a próxima 👋"
        await cache.clear_session(phone)
        await db.execute("""
            UPDATE atendimentos SET status = 'resolved', resolved_at = NOW()
            WHERE phone = $1 AND status = 'bot'
        """, phone)
        await send_message(phone, response)
        return response
    
    # Opções 1-6 - Todas vão para transbordo (DAS automático pendente por CAPTCHA)
    if msg in ["1", "2", "3", "4", "5", "6"]:
        servicos = {
            "1": "Emissão de DAS",
            "2": "DASN (declaração anual)",
            "3": "Nota Fiscal",
            "4": "Regularização CNPJ",
            "5": "Transformação MEI → ME",
            "6": "Outro assunto"
        }
        motivo = servicos.get(msg, "Serviço solicitado")
        # Reseta contador de erros ao escolher opção válida
        await cache.set_session_data(phone, {**session, "error_count": 0})
        return await transfer_to_human(phone, motivo)
    
    # --- DEEP SCENARIO: LOOP INFINITO ---
    # Incrementa contador de erros
    error_count = int(session.get("error_count", 0)) + 1
    await cache.set_session_data(phone, {**session, "error_count": error_count})
    
    if error_count >= 3:
        return await transfer_to_human(phone, "Transbordo automático (Loop - 3 erros consecutivos)")
    
    # Opção inválida
    response = "❌ Opção inválida. Digite apenas o número (ex: 1).\n" + MENU_SERVICOS
    await send_message(phone, response)
    return response


async def handle_waiting_das_code(phone: str, message: str, session: dict) -> str:
    """Aguardando código de acesso para gerar DAS"""
    
    msg = message.strip().upper()
    
    # Pediu ajuda
    if msg == "AJUDA":
        response = (
            "📋 *Como gerar seu Código de Acesso:*\n\n"
            "1. Acesse: https://www8.receita.fazenda.gov.br/simplesnacional/\n"
            "2. Clique em 'MEI Serviços'\n"
            "3. Clique em 'Código de Acesso'\n"
            "4. Informe CNPJ, CPF e data de nascimento\n"
            "5. Responda a pergunta de segurança\n\n"
            "Depois, digite o código aqui:"
        )
        await send_message(phone, response)
        return response
    
    # Valida código (8 caracteres alfanuméricos)
    if len(msg) < 8:
        response = "❌ O código deve ter pelo menos 8 caracteres. Tente novamente:"
        await send_message(phone, response)
        return response
    
    # Salva código e inicia geração
    await cache.set_session_data(phone, {**session, "codigo_acesso": msg})
    await cache.set_state(phone, State.GENERATING_DAS)
    
    response = (
        "✅ Código recebido!\n\n"
        "🔄 Acessando o portal do Simples Nacional...\n"
        "Isso pode levar alguns segundos."
    )
    
    await send_message(phone, response)
    
    # TODO: Chamar Playwright service para gerar DAS
    # Por enquanto, simula sucesso
    await simulate_das_generated(phone, session)
    
    return response


async def simulate_das_generated(phone: str, session: dict) -> None:
    """Simula geração do DAS (temporário até Playwright funcionar)"""
    import asyncio
    await asyncio.sleep(2)  # Simula delay
    
    response = (
        "✅ *DAS gerado com sucesso!*\n\n"
        "📄 Seu boleto foi gerado para o período atual.\n"
        "(Implementação do PDF em andamento)\n\n"
        + MENU_SERVICOS_SEM_DAS
    )
    
    # Volta pro menu sem opção DAS
    await cache.set_session_data(phone, {**session, "das_emitido": True})
    await cache.set_state(phone, State.SERVICE_MENU)
    
    await send_message(phone, response)


async def handle_generating_das(phone: str, message: str, session: dict) -> str:
    """Aguardando Playwright gerar DAS"""
    response = "⏳ Ainda estou gerando seu boleto, aguarde um momento..."
    await send_message(phone, response)
    return response


async def handle_transferred(phone: str, message: str, session: dict) -> str:
    """Usuário transferido para consultor humano"""
    # Não responde nada automaticamente, para deixar a conversa fluir com o humano.
    # A mensagem já foi salva no banco pelo process_message.
    return None
