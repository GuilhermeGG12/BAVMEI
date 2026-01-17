"""
Core Service - Entry Point

Serviço principal do Balcão MEI:
- Máquina de estados da conversa
- Integração com APIs externas
- Automação de portais gov
- LLM para interpretação
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import router as api_router
from src.api.webhooks import router as webhook_router
from src.config import settings
from src.database import init_db, close_db
from src.redis_client import init_redis, close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gerencia ciclo de vida da aplicação"""
    # Startup
    await init_db()
    await init_redis()
    print("🚀 Core Service iniciado")
    
    yield
    
    # Shutdown
    await close_db()
    await close_redis()
    print("👋 Core Service encerrado")


# Cria aplicação FastAPI
app = FastAPI(
    title="Balcão MEI - Core Service",
    description="API principal do sistema de atendimento MEI",
    version="1.0.0",
    lifespan=lifespan
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Em produção, restringir
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rotas
app.include_router(api_router, prefix="/api")
app.include_router(webhook_router, prefix="/api/webhook")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "ok",
        "service": "core-service",
        "version": "1.0.0"
    }
