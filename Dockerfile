FROM python:3.10-slim

# Instala as dependências de sistema necessárias para áudio e criptografia de voz
RUN apt-get update && apt-get install -y \
    libsodium-dev \
    ffmpeg \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instala o PyNaCl forçando o uso da biblioteca do sistema operacional (libsodium)
ENV SODIUM_INSTALL=system

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "bot.py"]
