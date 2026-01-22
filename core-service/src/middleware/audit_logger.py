"""
Audit Logger - Middleware para log de ações administrativas
"""

import logging
import json
from datetime import datetime
from typing import Optional
from functools import wraps

# Configurar logger
audit_logger = logging.getLogger("audit")
audit_logger.setLevel(logging.INFO)

# Handler para arquivo
file_handler = logging.FileHandler("/app/logs/audit.log")
file_handler.setFormatter(logging.Formatter('%(message)s'))
audit_logger.addHandler(file_handler)

# Handler para console (fallback se log file não existir)
console_handler = logging.StreamHandler()
console_handler.setFormatter(logging.Formatter('%(message)s'))
audit_logger.addHandler(console_handler)


def log_audit_action(
    action: str,
    resource: str,
    resource_id: Optional[str] = None,
    user_id: Optional[str] = None,
    user_email: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[dict] = None,
    success: bool = True
):
    """
    Registra uma ação administrativa no log de auditoria.
    
    Args:
        action: Tipo de ação (LOGIN, LOGOUT, CREATE, UPDATE, DELETE, APPROVE, REJECT)
        resource: Recurso afetado (user, client, lgpd_request, etc.)
        resource_id: ID do recurso afetado
        user_id: ID do usuário que executou a ação
        user_email: Email do usuário
        ip_address: IP de origem
        details: Detalhes adicionais
        success: Se a ação foi bem sucedida
    """
    log_entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "action": action,
        "resource": resource,
        "resource_id": resource_id,
        "user_id": user_id,
        "user_email": user_email,
        "ip_address": ip_address,
        "success": success,
        "details": details or {}
    }
    
    audit_logger.info(json.dumps(log_entry))
    
    # Print colorido para dev
    if success:
        print(f"📝 [AUDIT] {action} {resource} by {user_email or user_id or 'system'}")
    else:
        print(f"⚠️ [AUDIT FAIL] {action} {resource} by {user_email or user_id or 'system'}")


# Ações pré-definidas
class AuditAction:
    LOGIN = "LOGIN"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    VIEW = "VIEW"
    EXPORT = "EXPORT"


# Recursos pré-definidos
class AuditResource:
    USER = "user"
    CLIENT = "client"
    ATENDIMENTO = "atendimento"
    LGPD_REQUEST = "lgpd_request"
    CONFIG = "config"
    SESSION = "session"
