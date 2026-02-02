"""
Configurações do Core Service
"""

from pydantic import SecretStr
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
    postgres_password: SecretStr = SecretStr("")
    
    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: SecretStr = SecretStr("")
    
    # WhatsApp Service
    whatsapp_service_url: str = "http://localhost:3006"
    
    # OpenAI
    openai_api_key: SecretStr = SecretStr("")
    
    # Mercado Pago
    mercadopago_access_token: SecretStr = SecretStr("")
    mercadopago_webhook_secret: SecretStr = SecretStr("")
    payment_mode: str = "fake"  # fake, sandbox, production

    # Asaas
    ASAAS_API_KEY: SecretStr = SecretStr("")
    ASAAS_WEBHOOK_ACCESS_TOKEN: SecretStr = SecretStr("")
    ASAAS_ENVIRONMENT: str = "sandbox"  # sandbox, production
    
    # Asaas
    asaas_api_key: str = ""
    asaas_environment: str = "sandbox"  # sandbox ou production
    asaas_webhook_token: str = ""  # Para validar webhooks
    
    # NFS-e (Nota Fiscal de Serviço)
    nfse_enabled: bool = False  # Liga/desliga emissão automática
    nfse_service_description: str = "Consultoria MEI - Regularização e Emissão de Documentos"
    nfse_municipal_service_id: str = ""  # Obter via GET /v3/municipalServices
    nfse_iss_rate: float = 2.0  # Taxa ISS em % (varia por município)
    
    # Valor do atendimento em centavos
    atendimento_valor: int = 3000  # R$ 30,00
    
    @property
    def database_url(self) -> str:
        """URL de conexão PostgreSQL"""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password.get_secret_value()}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
    
    @property
    def async_database_url(self) -> str:
        """URL de conexão PostgreSQL (async)"""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password.get_secret_value()}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
    
    model_config = {
        "env_file": ".env",
        "extra": "ignore"
    }


# Instância global
settings = Settings()
