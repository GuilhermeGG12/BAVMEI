"""
Serviço de Integração WhatsApp

Envia mensagens via WhatsApp Service
"""

import httpx
from typing import Optional

from src.config import settings
from src import database as db


async def send_message(phone: str, text: str) -> bool:
    """
    Envia mensagem de texto via WhatsApp Service
    """
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"{settings.whatsapp_service_url}/send",
                json={"to": phone, "text": text}
            )
            
            if response.status_code == 200:
                # Salva mensagem do bot no banco de dados
                row = await db.fetch_one(
                    "SELECT id FROM atendimentos WHERE phone = $1 ORDER BY created_at DESC LIMIT 1",
                    phone
                )
                if row:
                    await db.execute(
                        "INSERT INTO mensagens (atendimento_id, sender, content) VALUES ($1, 'bot', $2)",
                        row["id"], text
                    )
                return True
            
            print(f"❌ Erro ao enviar mensagem: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Erro ao enviar mensagem: {e}")
        return False


async def send_document(
    phone: str, 
    base64_content: str, 
    filename: str,
    mimetype: str = "application/pdf"
) -> bool:
    """
    Envia documento/PDF via WhatsApp Service
    """
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{settings.whatsapp_service_url}/send-media",
                json={
                    "to": phone,
                    "filename": filename,
                    "base64": base64_content,
                    "mimetype": mimetype
                }
            )
            
            if response.status_code == 200:
                # Salva registro do documento no banco
                row = await db.fetch_one(
                    "SELECT id FROM atendimentos WHERE phone = $1 ORDER BY created_at DESC LIMIT 1",
                    phone
                )
                if row:
                    await db.execute(
                        "INSERT INTO mensagens (atendimento_id, sender, content) VALUES ($1, 'bot', $2)",
                        row["id"], f"📄 Documento enviado: {filename}"
                    )
                return True
            
            print(f"❌ Erro ao enviar documento: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ Erro ao enviar documento: {e}")
        return False
