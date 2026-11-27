FROM python:3.10-slim

# Instala as dependências do sistema necessárias para áudio e voz
RUN apt-get update && apt-get install -y \
    ffmpeg \FROM python:3.10-slim

# Instala as dependências do sistema necessárias para áudio, voz e compilação de pacotes
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libsodium-dev \
    gcc \
    g++ \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "bot.py"]
    libsodium-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "bot.py"]
