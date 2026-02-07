"""
Serviço de Consulta CNPJ

Consulta dados de CNPJ usando ReceitaWS (principal) com fallback para BrasilAPI
"""

import httpx
import json
from typing import Optional

from src import database as db


def _normalize_bool(value) -> bool:
    """
    Normaliza valor para boolean.
    ReceitaWS pode retornar True/False, "Sim"/"Não", ou None.
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ("sim", "true", "s", "1", "yes")
    return bool(value)


async def consultar_cnpj(cnpj: str) -> Optional[dict]:
    """
    Consulta CNPJ usando ReceitaWS com fallback para BrasilAPI
    
    Retorna dados como:
    - nome (razão social)
    - fantasia (nome fantasia)
    - situacao (ATIVA, INAPTA, etc.)
    - uf, municipio
    - email, telefone (para NFS-e)
    - endereço completo
    """
    
    # Verifica cache no banco
    cached = await db.fetch_one(
        "SELECT dados FROM consultas_cnpj WHERE cnpj = $1",
        cnpj
    )
    
    if cached:
        print(f"📦 CNPJ {cnpj} encontrado no cache")
        return json.loads(cached["dados"]) if isinstance(cached["dados"], str) else cached["dados"]
    
    # Tenta ReceitaWS primeiro (tem mais dados: email, telefone, endereço)
    result = await _consultar_receitaws(cnpj)
    
    # Fallback para BrasilAPI se ReceitaWS não tiver o CNPJ em cache
    if result is None:
        print(f"⚠️ ReceitaWS não tem CNPJ {cnpj} em cache, tentando BrasilAPI...")
        result = await _consultar_brasilapi(cnpj)
    
    if result and result.get("status") != "ERROR":
        # Salva no cache
        await db.execute("""
            INSERT INTO consultas_cnpj (cnpj, dados)
            VALUES ($1, $2::jsonb)
            ON CONFLICT (cnpj) DO UPDATE SET dados = $2::jsonb, consultado_em = NOW()
        """, cnpj, json.dumps(result))
        
        # Log mais informativo
        mei_status = "✅ MEI" if result.get("opcao_pelo_mei") else "❌ Não MEI"
        print(f"✅ CNPJ {cnpj} consultado: {result['nome']} | {mei_status}")
        return result
    
    return result


async def _consultar_receitaws(cnpj: str) -> Optional[dict]:
    """Consulta ReceitaWS (com token = tempo real, sem token = só cache)"""
    from src.config import settings
    
    try:
        headers = {}
        if settings.receitaws_token:
            headers["Authorization"] = f"Bearer {settings.receitaws_token}"
        
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"https://receitaws.com.br/v1/cnpj/{cnpj}",
                headers=headers
            )
            
            if response.status_code == 200:
                dados = response.json()
                
                # ReceitaWS retorna status: "ERROR" se não encontrou
                if dados.get("status") == "ERROR":
                    print(f"⚠️ ReceitaWS: {dados.get('message', 'CNPJ não encontrado')}")
                    return None
                
                # Extrai CNAE principal
                atividade = dados.get("atividade_principal", [{}])
                cnae_principal = atividade[0].get("text") if atividade else None
                
                # Mapeia para formato interno com todos os campos
                return {
                    "cnpj": dados.get("cnpj"),
                    "nome": dados.get("nome"),
                    "fantasia": dados.get("fantasia"),
                    "situacao": dados.get("situacao"),
                    "tipo": dados.get("tipo"),
                    "porte": dados.get("porte"),
                    "uf": dados.get("uf"),
                    "municipio": dados.get("municipio"),
                    "data_inicio": dados.get("abertura"),
                    "cnae_principal": cnae_principal,
                    
                    # Endereço completo (para NFS-e)
                    "logradouro": dados.get("logradouro"),
                    "numero": dados.get("numero"),
                    "complemento": dados.get("complemento"),
                    "bairro": dados.get("bairro"),
                    "cep": dados.get("cep"),
                    
                    # Contato (para NFS-e)
                    "email": dados.get("email"),
                    "telefone": dados.get("telefone"),
                    
                    # MEI/Simples - normaliza para boolean (ReceitaWS pode retornar "Sim"/"Não")
                    "opcao_pelo_mei": _normalize_bool(dados.get("simei", {}).get("optante")),
                    "opcao_pelo_simples": _normalize_bool(dados.get("simples", {}).get("optante")),
                    "data_opcao_mei": dados.get("simei", {}).get("data_opcao"),
                    "data_exclusao_mei": dados.get("simei", {}).get("data_exclusao"),
                    
                    # Fonte dos dados
                    "fonte": "receitaws"
                }
            
            elif response.status_code == 429:
                print(f"⚠️ ReceitaWS: Rate limit atingido")
                return None
            
            else:
                print(f"⚠️ ReceitaWS: Erro {response.status_code}")
                return None
                
    except Exception as e:
        print(f"⚠️ Erro ao consultar ReceitaWS: {e}")
        return None


async def _consultar_brasilapi(cnpj: str) -> Optional[dict]:
    """Consulta BrasilAPI (fallback gratuito)"""
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}"
            )
            
            if response.status_code == 200:
                dados = response.json()
                
                return {
                    "cnpj": dados.get("cnpj"),
                    "nome": dados.get("razao_social"),
                    "fantasia": dados.get("nome_fantasia"),
                    "situacao": dados.get("descricao_situacao_cadastral", "ATIVA"),
                    "tipo": dados.get("descricao_porte"),
                    "uf": dados.get("uf"),
                    "municipio": dados.get("municipio"),
                    "data_inicio": dados.get("data_inicio_atividade"),
                    "cnae_principal": dados.get("cnae_fiscal_descricao"),
                    
                    # Endereço (campos diferentes)
                    "logradouro": dados.get("logradouro"),
                    "numero": dados.get("numero"),
                    "complemento": dados.get("complemento"),
                    "bairro": dados.get("bairro"),
                    "cep": dados.get("cep"),
                    
                    # Contato (BrasilAPI não tem email/telefone)
                    "email": None,
                    "telefone": None,
                    
                    # MEI/Simples
                    "opcao_pelo_mei": dados.get("opcao_pelo_mei", False),
                    "opcao_pelo_simples": dados.get("opcao_pelo_simples", False),
                    "data_opcao_mei": dados.get("data_opcao_pelo_mei"),
                    "data_exclusao_mei": dados.get("data_exclusao_do_mei"),
                    
                    # Fonte dos dados
                    "fonte": "brasilapi"
                }
            
            elif response.status_code == 404:
                print(f"❌ CNPJ {cnpj} não encontrado")
                return {"status": "ERROR", "message": "CNPJ não encontrado"}
            
            else:
                print(f"❌ BrasilAPI: Erro {response.status_code}")
                return None
                
    except Exception as e:
        print(f"❌ Erro ao consultar BrasilAPI: {e}")
        return None


async def is_mei(dados: dict) -> bool:
    """Verifica se o CNPJ é MEI ativo"""
    return dados.get("opcao_pelo_mei", False) == True


async def is_optante_simples(dados: dict) -> bool:
    """Verifica se o CNPJ é optante do Simples Nacional"""
    return dados.get("opcao_pelo_simples", False) == True
