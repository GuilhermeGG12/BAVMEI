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
    
    # Mercado Pago (legado)
    mercadopago_access_token: SecretStr = SecretStr("")
    mercadopago_webhook_secret: SecretStr = SecretStr("")
    payment_mode: str = "production"  # fake, sandbox, production

    # Asaas (UPPERCASE para compatibilidade com asaas.py)
    ASAAS_API_KEY: SecretStr = SecretStr("")
    ASAAS_ENVIRONMENT: str = "production"  # sandbox, production
    ASAAS_WEBHOOK_TOKEN: str = ""  # Para validar webhooks
    
    # NFS-e (Nota Fiscal de Serviço)
    nfse_enabled: bool = True  # Liga/desliga emissão automática
    nfse_service_description: str = "Serviços de consultoria e assessoria empresarial"
    nfse_municipal_service_id: str = ""  # Obter via GET /v3/municipalServices
    nfse_municipal_service_name: str = "Assessoria ou consultoria de qualquer natureza, não contida em outros itens desta lista"  # Nome do serviço municipal
    nfse_iss_rate: float = 2.0  # Taxa ISS em % (varia por município)
    
    # ReceitaWS (consulta CNPJ)
    receitaws_token: str = ""  # Token API comercial (opcional, sem token usa API pública)
    
    # Valor do atendimento em centavos
    atendimento_valor: int = 510  # R$ 5,10
    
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
