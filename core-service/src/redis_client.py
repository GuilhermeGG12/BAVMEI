"""
Redis Client Manager
"""

import redis.asyncio as redis
from typing import Optional

from src.config import settings

# Cliente Redis
_redis: Optional[redis.Redis] = None


async def init_redis():
    """Inicializa conexão Redis"""
    global _redis
    
    # Suporte a senha opcional para produção
    redis_password = getattr(settings, 'redis_password', None)
    password_str = redis_password.get_secret_value() if redis_password else None

    _redis = redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=password_str if password_str else None,
        decode_responses=True
    )
    
    # Testa conexão
    await _redis.ping()
    
    print(f"✅ Conectado ao Redis: {settings.redis_host}")


async def close_redis():
    """Fecha conexão Redis"""
    global _redis
    
    if _redis:
        await _redis.close()
        _redis = None


def get_redis() -> redis.Redis:
    """Retorna cliente Redis"""
    if not _redis:
        raise RuntimeError("Redis not initialized")
    return _redis


# =========================================
# Helpers para Estado da Conversa
# =========================================

async def get_state(phone: str) -> Optional[str]:
    """Retorna estado atual da conversa"""
    return await _redis.get(f"state:{phone}")


async def set_state(phone: str, state: str, ttl: int = 1800):
    """Define estado da conversa (TTL padrão: 30 min)"""
    await _redis.set(f"state:{phone}", state, ex=ttl)


async def get_session_data(phone: str) -> dict:
    """Retorna dados da sessão"""
    data = await _redis.hgetall(f"session:{phone}")
    return data or {}


async def set_session_data(phone: str, data: dict, ttl: int = 1800):
    """Salva dados na sessão"""
    key = f"session:{phone}"
    
    if data:
        await _redis.hset(key, mapping=data)
        await _redis.expire(key, ttl)


async def clear_session(phone: str):
    """Limpa sessão do usuário"""
    await _redis.delete(f"state:{phone}")
    await _redis.delete(f"session:{phone}")
