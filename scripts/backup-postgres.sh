#!/bin/bash
# =========================================
# Backup Automático do PostgreSQL
# =========================================
# Uso: ./backup-postgres.sh
# Agendar via cron: 0 3 * * * /path/to/backup-postgres.sh

set -e

# Configurações
BACKUP_DIR="${BACKUP_DIR:-/backups/postgres}"
POSTGRES_HOST="${POSTGRES_HOST:-postgres}"
POSTGRES_PORT="${POSTGRES_PORT:-5432}"
POSTGRES_DB="${POSTGRES_DB:-balcao_mei}"
POSTGRES_USER="${POSTGRES_USER:-balcao}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

# Timestamp
DATE=$(date +%Y%m%d_%H%M%S)
FILENAME="balcao_mei_${DATE}.sql.gz"

# Criar diretório se não existir
mkdir -p "$BACKUP_DIR"

echo "📦 Iniciando backup do PostgreSQL..."
echo "   Host: $POSTGRES_HOST"
echo "   Database: $POSTGRES_DB"
echo "   Destino: $BACKUP_DIR/$FILENAME"

# Exportar senha para pg_dump (necessário para execução não-interativa/cron)
export PGPASSWORD="${POSTGRES_PASSWORD}"

# Executar backup
pg_dump \
    -h "$POSTGRES_HOST" \
    -p "$POSTGRES_PORT" \
    -U "$POSTGRES_USER" \
    "$POSTGRES_DB" | gzip > "$BACKUP_DIR/$FILENAME"

# Limpar variável de senha por segurança
unset PGPASSWORD

# Verificar tamanho
SIZE=$(ls -lh "$BACKUP_DIR/$FILENAME" | awk '{print $5}')
echo "✅ Backup concluído: $FILENAME ($SIZE)"

# Limpar backups antigos
echo "🗑️ Removendo backups com mais de $RETENTION_DAYS dias..."
find "$BACKUP_DIR" -name "balcao_mei_*.sql.gz" -mtime +$RETENTION_DAYS -delete

# Listar backups restantes
echo "📁 Backups disponíveis:"
ls -lh "$BACKUP_DIR"/balcao_mei_*.sql.gz 2>/dev/null || echo "   Nenhum backup encontrado"

echo "✨ Processo de backup finalizado!"
