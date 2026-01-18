"""
Serviço de Consulta CNPJ

Consulta dados de CNPJ na BrasilAPI (gratuita)
"""

import httpx
from typing import Optional

from src import database as db


async def consultar_cnpj(cnpj: str) -> Optional[dict]:
    """
    Consulta CNPJ na BrasilAPI
    
    Retorna dados como:
    - nome (razão social)
    - fantasia (nome fantasia)
    - situacao (ATIVA, INAPTA, etc.)
    - tipo (MEI, ME, etc.)
    - uf, municipio
    """
    
    # Verifica cache no banco
    cached = await db.fetch_one(
        "SELECT dados FROM consultas_cnpj WHERE cnpj = $1",
        cnpj
    )
    
    if cached:
        print(f"📦 CNPJ {cnpj} encontrado no cache")
        import json
        return json.loads(cached["dados"]) if isinstance(cached["dados"], str) else cached["dados"]
    
    # Consulta API
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}"
            )
            
            if response.status_code == 200:
                dados = response.json()
                
                # Formata resposta com campos de optante
                result = {
                    "cnpj": dados.get("cnpj"),
                    "nome": dados.get("razao_social"),
                    "fantasia": dados.get("nome_fantasia"),
                    "situacao": dados.get("descricao_situacao_cadastral", "ATIVA"),
                    "tipo": dados.get("descricao_porte"),
                    "uf": dados.get("uf"),
                    "municipio": dados.get("municipio"),
                    "data_inicio": dados.get("data_inicio_atividade"),
                    "cnae_principal": dados.get("cnae_fiscal_descricao"),
                    # Campos de optante MEI/Simples
                    "opcao_pelo_mei": dados.get("opcao_pelo_mei", False),
                    "opcao_pelo_simples": dados.get("opcao_pelo_simples", False),
                    "data_opcao_mei": dados.get("data_opcao_pelo_mei"),
                    "data_exclusao_mei": dados.get("data_exclusao_do_mei"),
                }
                
                import json
                
                # Salva no cache
                await db.execute("""
                    INSERT INTO consultas_cnpj (cnpj, dados)
                    VALUES ($1, $2::jsonb)
                    ON CONFLICT (cnpj) DO UPDATE SET dados = $2::jsonb, consultado_em = NOW()
                """, cnpj, json.dumps(result))
                
                # Log mais informativo
                mei_status = "✅ MEI" if result["opcao_pelo_mei"] else "❌ Não MEI"
                print(f"✅ CNPJ {cnpj} consultado: {result['nome']} | {mei_status}")
                return result
            
            elif response.status_code == 404:
                print(f"❌ CNPJ {cnpj} não encontrado")
                return {"status": "ERROR", "message": "CNPJ não encontrado"}
            
            else:
                print(f"❌ Erro na API: {response.status_code}")
                return None
                
    except Exception as e:
        print(f"❌ Erro ao consultar CNPJ: {e}")
        return None


async def is_mei(dados: dict) -> bool:
    """Verifica se o CNPJ é MEI ativo"""
    return dados.get("opcao_pelo_mei", False) == True


async def is_optante_simples(dados: dict) -> bool:
    """Verifica se o CNPJ é optante do Simples Nacional"""
    return dados.get("opcao_pelo_simples", False) == True
