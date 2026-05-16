FROM python:3.12-slim

WORKDIR /app

# Dependencias del sistema (gcc para psycopg2, libpq para PostgreSQL)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Dependencias Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código fuente
COPY main.py       .
COPY db_manager.py .

# Configuración
COPY config/ ./config/

# Datos sucios (Excel de entrada)
COPY Gestion_Biblioteca_Datos_Sucios_Para_Limpiar.xlsx .

# Tests (opcional: comenta esta línea si no quieres correr tests en el contenedor)
COPY tests/ ./tests/

CMD ["python", "main.py"]
