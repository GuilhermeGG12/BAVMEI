FROM node:20-alpine

WORKDIR /app

# Instala dependências do sistema
RUN apk add --no-cache python3 make g++

# Copia package.json e instala dependências
COPY package*.json ./
RUN npm install

# Copia código fonte
COPY . .

# Cria diretório para sessões
RUN mkdir -p sessions

# Porta da API
EXPOSE 3001

# Comando de início
CMD ["npm", "start"]
