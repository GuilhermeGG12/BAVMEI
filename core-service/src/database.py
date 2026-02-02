"""
Database Connection Manager
"""

import asyncpg
from typing import Optional

from src.config import settings

# Pool de conexões
_pool: Optional[asyncpg.Pool] = None


async def init_db():
    """Inicializa pool de conexões"""
    global _pool
    
    _pool = await asyncpg.create_pool(
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        min_size=2,
        max_size=10
    )
    
    print(f"✅ Conectado ao PostgreSQL: {settings.postgres_host}")
    
    # Auto-migration
    await run_migrations()


async def run_migrations():
    """Executa migrações automáticas"""
    print("🔄 Verificando migrações...")
    async with _pool.acquire() as conn:
        # Adiciona coluna unread_count se não existir
        await conn.execute("""
            ALTER TABLE atendimentos 
            ADD COLUMN IF NOT EXISTS unread_count INTEGER DEFAULT 0;
        """)
        
        # Adiciona coluna updated_at se não existir
        await conn.execute("""
            ALTER TABLE atendimentos 
            ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW();
        """)
    print("✅ Migrações concluídas")


async def close_db():
    """Fecha pool de conexões"""
    global _pool
    
    if _pool:
        await _pool.close()
        _pool = None


async def get_db() -> asyncpg.Connection:
    """Retorna conexão do pool"""
    if not _pool:
        raise RuntimeError("Database pool not initialized")
    
    return await _pool.acquire()


async def execute(query: str, *args):
    """Executa query sem retorno"""
    async with _pool.acquire() as conn:
        return await conn.execute(query, *args)


async def fetch_one(query: str, *args):
    """Executa query e retorna uma linha"""
    async with _pool.acquire() as conn:
        return await conn.fetchrow(query, *args)


async def fetch_all(query: str, *args):
    """Executa query e retorna todas as linhas"""
    async with _pool.acquire() as conn:
        return await conn.fetch(query, *args)
