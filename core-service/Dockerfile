FROM python:3.11-slim

WORKDIR /app

# Instala dependências do sistema
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copia e instala dependências Python
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

# Instala browsers do Playwright
RUN playwright install chromium
RUN playwright install-deps chromium

# Copia código fonte
COPY . .

# Porta da API
EXPOSE 8000

# Comando de início
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
