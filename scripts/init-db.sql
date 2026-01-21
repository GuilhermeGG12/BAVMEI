-- =============================================
-- BALCÃO VIRTUAL MEI - Schema do Banco de Dados
-- =============================================

-- Extensão para UUIDs
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================
-- TABELA: usuarios (consultores)
-- =============================================
CREATE TABLE usuarios (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    nome VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    senha_hash VARCHAR(255) NOT NULL,
    ativo BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================
-- TABELA: atendimentos
-- =============================================
CREATE TABLE atendimentos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    phone VARCHAR(60) NOT NULL, -- Aumentado para suportar IDs longos (ex: @lid)
    cnpj VARCHAR(20),
    razao_social VARCHAR(255),
    
    -- Status do atendimento
    status VARCHAR(20) DEFAULT 'bot' CHECK (status IN ('bot', 'waiting', 'human', 'resolved')),
    transfer_reason VARCHAR(255),
    
    -- Relacionamentos
    consultor_id UUID REFERENCES usuarios(id),
    
    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    transferred_at TIMESTAMP WITH TIME ZONE,
    resolved_at TIMESTAMP WITH TIME ZONE
);

-- Índices para buscas frequentes
CREATE INDEX idx_atendimentos_phone ON atendimentos(phone);
CREATE INDEX idx_atendimentos_status ON atendimentos(status);
CREATE INDEX idx_atendimentos_consultor ON atendimentos(consultor_id);

-- Unique constraint para evitar duplicatas de atendimentos ativos
CREATE UNIQUE INDEX idx_atendimentos_phone_active 
    ON atendimentos(phone) 
    WHERE status NOT IN ('resolved');

-- =============================================
-- TABELA: mensagens
-- =============================================
CREATE TABLE mensagens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    atendimento_id UUID NOT NULL REFERENCES atendimentos(id) ON DELETE CASCADE,
    sender VARCHAR(10) NOT NULL CHECK (sender IN ('cliente', 'bot', 'consultor', 'user', 'consultant')),
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Índice para buscar mensagens por atendimento
CREATE INDEX idx_mensagens_atendimento ON mensagens(atendimento_id);

-- =============================================
-- TABELA: pagamentos
-- =============================================
CREATE TABLE pagamentos (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    atendimento_id UUID NOT NULL REFERENCES atendimentos(id) ON DELETE CASCADE,
    
    -- Dados do pagamento
    external_id VARCHAR(255),  -- ID do Mercado Pago/Asaas
    valor_centavos INTEGER NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'expired')),
    
    -- Pix
    pix_copia_cola TEXT,
    pix_qrcode_base64 TEXT,
    
    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    paid_at TIMESTAMP WITH TIME ZONE
);

-- Índice para buscar por ID externo (webhook)
CREATE INDEX idx_pagamentos_external ON pagamentos(external_id);

-- =============================================
-- TABELA: consultas_cnpj (cache)
-- =============================================
CREATE TABLE consultas_cnpj (
    cnpj VARCHAR(14) PRIMARY KEY,
    dados JSONB NOT NULL,
    consultado_em TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================
-- FUNÇÃO: atualizar updated_at automaticamente
-- =============================================
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger para usuarios
CREATE TRIGGER trigger_usuarios_updated_at
    BEFORE UPDATE ON usuarios
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();

-- =============================================
-- USUÁRIO ADMIN INICIAL (senha: admin123)
-- Hash gerado com bcrypt
-- =============================================
INSERT INTO usuarios (nome, email, senha_hash) VALUES (
    'Administrador',
    'admin@balcaomei.com.br',
    '$2b$12$/zd8ZOMfJLY2StzDBXJMVOg2LJ4VoY6f4vSiCBL5Xu6.wJOJDhdWC'
) ON CONFLICT (email) DO NOTHING;
