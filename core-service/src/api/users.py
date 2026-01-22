"""
API Routes - Users Management
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr
from typing import Optional
import bcrypt

from src import database as db

router = APIRouter(prefix="/users", tags=["users"])


# =========================================
# SCHEMAS
# =========================================

class UserCreate(BaseModel):
    nome: str
    email: EmailStr
    password: str
    role: str = "consultor"


class UserUpdate(BaseModel):
    nome: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    role: Optional[str] = None
    ativo: Optional[bool] = None


class UserResponse(BaseModel):
    id: str
    nome: str
    email: str
    role: str
    ativo: bool


# =========================================
# ENDPOINTS
# =========================================

@router.get("")
async def list_users():
    """Lista todos os usuários"""
    rows = await db.fetch_all("""
        SELECT id, nome, email, role, ativo, created_at
        FROM usuarios
        ORDER BY nome
    """)
    return [dict(row) for row in rows]


@router.get("/{user_id}")
async def get_user(user_id: str):
    """Retorna um usuário específico"""
    row = await db.fetch_one("""
        SELECT id, nome, email, role, ativo, created_at
        FROM usuarios
        WHERE id = $1
    """, user_id)
    
    if not row:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    return dict(row)


@router.post("")
async def create_user(user: UserCreate):
    """Cria novo usuário"""
    # Verificar se email já existe
    existing = await db.fetch_one(
        "SELECT id FROM usuarios WHERE email = $1",
        user.email
    )
    if existing:
        raise HTTPException(status_code=400, detail="Email já cadastrado")
    
    # Hash da senha
    password_hash = bcrypt.hashpw(
        user.password.encode('utf-8'),
        bcrypt.gensalt()
    ).decode('utf-8')
    
    # Inserir usuário
    row = await db.fetch_one("""
        INSERT INTO usuarios (nome, email, senha_hash, role)
        VALUES ($1, $2, $3, $4)
        RETURNING id, nome, email, role, ativo
    """, user.nome, user.email, password_hash, user.role)
    
    return dict(row)


@router.put("/{user_id}")
async def update_user(user_id: str, user: UserUpdate):
    """Atualiza usuário existente"""
    # Verificar se existe
    existing = await db.fetch_one(
        "SELECT id FROM usuarios WHERE id = $1",
        user_id
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    # Construir query dinâmica
    updates = []
    values = []
    param_count = 1
    
    if user.nome is not None:
        updates.append(f"nome = ${param_count}")
        values.append(user.nome)
        param_count += 1
    
    if user.email is not None:
        updates.append(f"email = ${param_count}")
        values.append(user.email)
        param_count += 1
    
    if user.password is not None:
        password_hash = bcrypt.hashpw(
            user.password.encode('utf-8'),
            bcrypt.gensalt()
        ).decode('utf-8')
        updates.append(f"senha_hash = ${param_count}")
        values.append(password_hash)
        param_count += 1
    
    if user.role is not None:
        updates.append(f"role = ${param_count}")
        values.append(user.role)
        param_count += 1
    
    if user.ativo is not None:
        updates.append(f"ativo = ${param_count}")
        values.append(user.ativo)
        param_count += 1
    
    if not updates:
        raise HTTPException(status_code=400, detail="Nenhum campo para atualizar")
    
    values.append(user_id)
    query = f"""
        UPDATE usuarios
        SET {', '.join(updates)}
        WHERE id = ${param_count}
        RETURNING id, nome, email, role, ativo
    """
    
    row = await db.fetch_one(query, *values)
    return dict(row)


@router.delete("/{user_id}")
async def delete_user(user_id: str):
    """Desativa usuário (soft delete)"""
    row = await db.fetch_one("""
        UPDATE usuarios
        SET ativo = false
        WHERE id = $1
        RETURNING id
    """, user_id)
    
    if not row:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    
    return {"success": True, "message": "Usuário desativado"}
