FROM python:3.10-slim

# Instala as bibliotecas de sistema necessárias para o PyNaCl (libsodium) e o player de áudio (ffmpeg)
RUN apt-get update && apt-get install -y \
    libsodium-dev \
    ffmpeg \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copia e instala as dependências do Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia o restante do código do bot para dentro do container
COPY . .

# Comando para iniciar o bot
CMD ["python", "bot.py"]
