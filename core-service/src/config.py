"""
Configurações do Core Service
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Configurações carregadas de variáveis de ambiente"""
    
    # Ambiente
    python_env: str = "development"
    
    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "balcao_mei"
    postgres_user: str = "balcao"
    postgres_password: str = ""
    
    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""  # Deixar vazio em dev, preencher em produção
    
    # WhatsApp Service
    whatsapp_service_url: str = "http://localhost:3006"
    
    # OpenAI
    openai_api_key: str = ""
    
    # Mercado Pago
    mercadopago_access_token: str = ""
    mercadopago_webhook_secret: str = ""
    payment_mode: str = "fake"  # fake, sandbox, production
    
    # Valor do atendimento em centavos
    atendimento_valor: int = 3000  # R$ 30,00
    
    @property
    def database_url(self) -> str:
        """URL de conexão PostgreSQL"""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
    
    @property
    def async_database_url(self) -> str:
        """URL de conexão PostgreSQL (async)"""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
    
    model_config = {
        "env_file": ".env",
        "extra": "ignore"
    }


# Instância global
settings = Settings()
