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
    role VARCHAR(20) DEFAULT 'consultor' CHECK (role IN ('admin', 'consultor')),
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
    resolved_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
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
    media_type VARCHAR(20),  -- 'image', 'video', 'audio', 'document', NULL for text
    media_url TEXT,          -- URL relativa do arquivo salvo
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
-- TABELA: lgpd_requests (solicitações de exclusão de dados)
-- =============================================
CREATE TABLE lgpd_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    phone VARCHAR(60) NOT NULL,
    request_type VARCHAR(20) DEFAULT 'exclusion' CHECK (request_type IN ('exclusion', 'export')),
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    requested_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    processed_at TIMESTAMP WITH TIME ZONE,
    processed_by UUID REFERENCES usuarios(id),
    rejection_reason TEXT
);

-- Índice para buscar por status
CREATE INDEX idx_lgpd_requests_status ON lgpd_requests(status);
CREATE INDEX idx_lgpd_requests_phone ON lgpd_requests(phone);

-- =============================================
-- TABELA: consultas_cnpj (cache)
-- =============================================
CREATE TABLE consultas_cnpj (
    cnpj VARCHAR(14) PRIMARY KEY,
    dados JSONB NOT NULL,
    consultado_em TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- =============================================
-- TABELA: notas_fiscais (NFS-e via Asaas)
-- =============================================
CREATE TABLE notas_fiscais (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    asaas_invoice_id VARCHAR(50) UNIQUE NOT NULL,
    asaas_payment_id VARCHAR(50),
    phone VARCHAR(60) NOT NULL,
    
    -- Status da NFS-e
    status VARCHAR(30) DEFAULT 'SCHEDULED' CHECK (status IN (
        'SCHEDULED', 'SYNCHRONIZED', 'AUTHORIZED', 
        'PROCESSING_CANCELLATION', 'CANCELED', 
        'CANCELLATION_DENIED', 'ERROR'
    )),
    
    -- Dados da nota
    valor DECIMAL(10,2),
    numero_nf VARCHAR(50),
    pdf_url TEXT,
    
    -- Timestamps
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    authorized_at TIMESTAMP WITH TIME ZONE
);

-- Índices
CREATE INDEX idx_notas_fiscais_phone ON notas_fiscais(phone);
CREATE INDEX idx_notas_fiscais_status ON notas_fiscais(status);
CREATE INDEX idx_notas_fiscais_payment ON notas_fiscais(asaas_payment_id);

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
INSERT INTO usuarios (nome, email, senha_hash, role) VALUES (
    'Administrador',
    'admin@balcaomei.com.br',
    '$2b$12$/zd8ZOMfJLY2StzDBXJMVOg2LJ4VoY6f4vSiCBL5Xu6.wJOJDhdWC',
    'admin'
) ON CONFLICT (email) DO UPDATE SET role = 'admin';
